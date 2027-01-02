#include "monitor.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <limits>

#include "esp_attr.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "monitor_learned_set.hpp"
#include "setup_validation.hpp"

namespace monitor {
namespace {

// Raw ring at 10 kHz in counts: 2^18 samples, 26 s, 1.5 MB in PSRAM.
constexpr uint64_t RAW_RING = 1U << 18;
// Samples the producer may write between two published positions (one block) plus margin.
constexpr uint64_t RAW_MARGIN = 256;
constexpr size_t EVENT_QUEUE = 16;
constexpr size_t RANGES = 4;
static_assert(impact_sample_rate == processing::output_rate_hz);

struct Range {
    uint32_t id;  // 0 = unused
    uint64_t first;
    uint64_t end;  // valid when !active
    bool active;
};

// ---- Settings, shared ------------------------------------------------------------------
portMUX_TYPE settings_lock = portMUX_INITIALIZER_UNLOCKED;
Settings requested = default_settings();
bool settings_pending = true;
// Counts every wish to forget the band. node_store erases the saved band when it moves.
std::atomic<uint32_t> reset_count{0};
std::atomic<bool> rhythm_accept_requested{false};
SavedBand pending_restore;
std::atomic<bool> restore_requested{false};

// ---- Capture task state -----------------------------------------------------------------
Settings active;
// Only the capture task adds samples; the band task copies the job's view in small chunks.
EXT_RAM_BSS_ATTR std::array<learned_set::History, channels> learned_history;
static_assert(ring_windows == learned_set::hour_windows * learned_set::max_blocks);
uint32_t learned;        // windows with at least one learned value
uint32_t since_request;  // learned windows since the last request
std::array<Channel, channels> baseline;
bool baseline_valid;  // a band has been applied since the last reset
uint32_t band_basis;  // learned windows the applied band was computed from
uint32_t band_size;   // smallest learned set of the applied band
uint32_t late_bands;
uint32_t band_us;         // computing time of the last band taken
uint32_t longest_band;    // longest one since boot, in us
uint32_t resets_applied;  // value of reset_count at the last window
bool band_dirty;          // a band or the settings changed while the thresholds were held
bool runs_stale;          // a setting changed since the learned runs were last measured
bool runs_switched;       // one of those changes switched the monitoring
bool restored;            // the band in use came from node_store and no new band has replaced it

// Channels whose longest learned run is still to be searched in the whole hour, see
// rescan_runs(). One channel per block, all of them long before the next window.
struct RunSearch {
    std::array<bool, channels> open;
    std::array<bool, channels> keep;      // the longer of the old and the new value stays
    std::array<uint32_t, channels> seen;  // the hour ends at this position of the history
    size_t left;                          // open channels
};
RunSearch run_search;
bool window_in_block;  // the current block completed a window, which is work enough for it

// ---- Band recomputation, shared with the band task ----------------------------------------
struct BandJob {
    uint32_t generation;  // changes with every baseline reset, stale results are dropped
    uint32_t apply_at;    // window count at which the result applies
    uint32_t basis;       // learned windows at the request
    float quantile;
    bool cluster;  // rule B: also the impact cluster statistics and the runs above the body line
    float k;       // settings of the body line at the request
    float impact_z;
    std::array<float, features> floor;
    std::array<uint32_t, channels> seen;
    std::array<uint32_t, channels> count;  // newest values to use from that position
};

struct BandResult {
    BandJob job;
    std::array<learned_set::Stats, channels> stats;
    std::array<learned_set::RunScan, channels> runs;  // with job.cluster
    uint32_t size;
    uint32_t us;  // time the band task took, with interruptions by other tasks
    bool complete;
};

portMUX_TYPE band_lock = portMUX_INITIALIZER_UNLOCKED;
TaskHandle_t band_task;
BandJob band_job;  // written by the capture task while no job is open
BandResult band_result;
bool band_job_open;     // requested, result not yet taken
bool band_result_done;  // the band task finished band_job
bool band_job_pending;  // the band task has not taken the request
uint32_t generation;
BandResult taken_band;  // capture task: its copy of the result, too large for the stack
EXT_RAM_BSS_ATTR std::array<learned_set::Block, learned_set::max_blocks> band_blocks;
std::array<float, learned_set::hour_windows> band_values;  // sorted, so not in PSRAM
constinit learned_set::Snapshot band_scratch{band_values, band_blocks};

Phase phase = Phase::learning;
uint32_t next_id = 1;
uint32_t event_count;
uint32_t event_id;
uint8_t event_channel;
uint8_t event_flags;
uint8_t event_rhythm_reasons;
float event_largest;  // largest value of the event channel, smallest for a drop
uint64_t event_trigger;
uint32_t quiet_windows;
bool loud_chunk;  // a 100 ms chunk of the current window exceeded an end threshold

std::array<float, axes> mean_ref;
bool mean_valid;
std::array<float, axes> chunk_min;
std::array<float, axes> chunk_max;
uint32_t chunk_fill;
ImpactDetector impact_detector;
ImpactRhythm rhythm;
bool extra_capture_started;

EXT_RAM_BSS_ATTR std::array<int16_t, axes * RAW_RING> raw_ring;

// ---- Shared with the data port task ------------------------------------------------------
portMUX_TYPE raw_lock = portMUX_INITIALIZER_UNLOCKED;
uint64_t raw_written;  // samples written into raw_ring in this session
std::array<Range, RANGES> ranges;
uint64_t last_raw_end;
uint32_t session_first_id = 1;

portMUX_TYPE status_lock = portMUX_INITIALIZER_UNLOCKED;
Status shared_status;
Event last_start;  // kind is 0 until the first event
uint32_t windows_seen;
uint64_t window_first_index;
uint64_t window_done_us;
std::atomic<uint32_t> published_windows{0};

std::array<Event, EVENT_QUEUE> queue;
std::atomic<uint32_t> head{0};
std::atomic<uint32_t> tail{0};
uint32_t dropped_frames;

// ---- Data port task state ----------------------------------------------------------------
uint32_t send_id;
uint64_t send_pos;

constexpr size_t channel_of(size_t axis, size_t feature)
{
    return axis * features + feature;
}

float feature_value(const processing::AxisStats &stats, size_t feature)
{
    switch (feature) {
        case 0:
            return stats.rms;
        case 1:
            return stats.peak;
        default:
            return stats.kurtosis;
    }
}

// Checked with band_lock held before copying each chunk. If the task was delayed for so
// long that the writer might have reused a slot, discard the job instead of mixing windows.
bool snapshot_available(uint32_t seen, const learned_set::History &history, const BandJob &job)
{
    return generation == job.generation && history.seen - seen <= learned_set::snapshot_margin;
}

bool copy_snapshot(size_t channel, const BandJob &job)
{
    const auto &history = learned_history[channel];
    const uint32_t seen = job.seen[channel];
    band_scratch.prepare(seen, job.count[channel]);
    for (uint32_t offset = 0; offset < band_scratch.raw_count; offset += learned_set::copy_chunk) {
        const auto count =
            std::min<uint32_t>(band_scratch.raw_count - offset, learned_set::copy_chunk);
        portENTER_CRITICAL(&band_lock);
        const bool available = snapshot_available(seen, history, job);
        if (available) {
            history.copy_raw(seen, offset, band_scratch.raw.data() + offset, count);
        }
        portEXIT_CRITICAL(&band_lock);
        if (!available) {
            return false;
        }
    }
    for (uint32_t i = 0; i < band_scratch.block_count; ++i) {
        portENTER_CRITICAL(&band_lock);
        const bool available = snapshot_available(seen, history, job);
        if (available) {
            band_scratch.blocks[i] = history.block(band_scratch.next_block - 1 - i);
        }
        portEXIT_CRITICAL(&band_lock);
        if (!available) {
            return false;
        }
    }
    return true;
}

// Trigger and body lines of one channel from its learned statistics.
template <typename Learned>
impact::Lines lines_of(const Learned &stats, size_t channel, float k, float floor, float impact_z)
{
    const float margin = k * stats.spread;
    return impact::fit(stats.center, stats.spread, std::max(stats.hi + margin, floor),
                       std::max(stats.hi + 0.5f * margin, off_floor_ratio * floor), k, floor,
                       impact_z, channel % features, stats.cluster);
}

// Counts the runs above the body line this band will have, so that rescan_runs() in the capture
// task has only the newest values left to read.
bool prepare_runs(size_t channel, const BandJob &job, const learned_set::Stats &stats,
                  learned_set::RunScan &scan)
{
    const auto &history = learned_history[channel];
    const uint32_t seen = job.seen[channel];
    const auto lines = lines_of(stats, channel, job.k, job.floor[channel % features], job.impact_z);
    scan = learned_set::History::begin_scan(seen, lines.body_on);
    while (scan.end < seen) {
        const uint32_t to = std::min<uint32_t>(scan.end + learned_set::copy_chunk, seen);
        portENTER_CRITICAL(&band_lock);
        const bool available = snapshot_available(seen, history, job);
        if (available) {
            history.extend(scan, to);
        }
        portEXIT_CRITICAL(&band_lock);
        if (!available) {
            return false;
        }
    }
    return true;
}

// Core 0, low priority. Copy the job's view and compute from that private snapshot.
void band_task_main(void *)
{
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        portENTER_CRITICAL(&band_lock);
        const bool pending = band_job_pending;
        const BandJob job = band_job;
        band_job_pending = false;
        portEXIT_CRITICAL(&band_lock);
        if (!pending) {
            continue;
        }
        const int64_t start_us = esp_timer_get_time();
        BandResult result{job, {}, {}, ring_windows, 0, true};
        for (size_t channel = 0; channel < channels; ++channel) {
            if (!copy_snapshot(channel, job)) {
                result.complete = false;
                break;
            }
            result.stats[channel] = band_scratch.stats(job.quantile, job.cluster);
            if (job.cluster &&
                !prepare_runs(channel, job, result.stats[channel], result.runs[channel])) {
                result.complete = false;
                break;
            }
            result.size = std::min(result.size, job.count[channel]);
        }
        result.us = static_cast<uint32_t>(esp_timer_get_time() - start_us);
        portENTER_CRITICAL(&band_lock);
        if (generation == job.generation) {
            band_result = result;
            band_result_done = true;
        }
        portEXIT_CRITICAL(&band_lock);
    }
}

void publish_status()
{
    Status copy{};
    copy.phase = phase;
    copy.holding = phase == Phase::event;
    copy.restored = restored;
    copy.band_basis = band_basis;
    copy.resets = resets_applied;
    copy.learned_windows = learned;
    copy.set_size = band_size;
    copy.late_bands = late_bands;
    copy.band_us = band_us;
    copy.longest_band_us = longest_band;
    copy.events = event_count;
    copy.active_id = phase == Phase::event ? event_id : 0;
    copy.dropped_frames = dropped_frames;
    copy.channel = baseline;
    copy.rhythm = rhythm.status();
    copy.window_count = windows_seen;
    copy.window_first = window_first_index;
    copy.window_done_us = window_done_us;
    copy.settings = active;
    portENTER_CRITICAL(&status_lock);
    shared_status = copy;
    portEXIT_CRITICAL(&status_lock);
}

void emit(const Event &event)
{
    const uint32_t write = head.load(std::memory_order_relaxed);
    if (write - tail.load(std::memory_order_acquire) == EVENT_QUEUE) {
        ++dropped_frames;
        return;
    }
    queue[write % EVENT_QUEUE] = event;
    head.store(write + 1, std::memory_order_release);
}

uint32_t horizon()
{
    const uint32_t windows = active.fixed ? active.learn_s : active.horizon_s;
    return std::clamp<uint32_t>(windows, 1, ring_windows);
}

void update_thresholds()
{
    constexpr float none = -std::numeric_limits<float>::infinity();
    for (size_t channel = 0; channel < channels; ++channel) {
        auto &entry = baseline[channel];
        const float floor = active.floor[channel % features];
        if (!baseline_valid || !std::isfinite(entry.center)) {
            entry.on = entry.off = std::numeric_limits<float>::infinity();
            entry.body_on = entry.body_off = entry.split = std::numeric_limits<float>::infinity();
            entry.drop_on = entry.drop_off = none;
            continue;
        }
        const float margin = active.k * entry.spread;
        const auto lines = lines_of(entry, channel, active.k, floor, active.impact_z);
        entry.on = lines.on;
        entry.off = lines.off;
        entry.body_on = lines.body_on;
        entry.body_off = lines.body_off;
        entry.split = lines.split;
        // A quiet machine below the floor cannot drop further in any useful way.
        const bool drops = active.drop && floor > 0.0f && entry.center >= floor;
        entry.drop_on = drops ? entry.lo - margin : none;
        entry.drop_off = drops ? entry.lo - 0.5f * margin : none;
    }
    band_dirty = false;
}

void request_band(uint32_t window_number)
{
    if (band_job_open || band_task == nullptr) {
        return;
    }
    BandJob job{generation,
                window_number + apply_delay,
                learned,
                active.quantile,
                active.impact_z > 0,
                active.k,
                active.impact_z,
                active.floor,
                {},
                {}};
    const uint32_t limit = horizon();
    for (size_t channel = 0; channel < channels; ++channel) {
        job.seen[channel] = learned_history[channel].seen;
        job.count[channel] = std::min(job.seen[channel], limit);
    }
    portENTER_CRITICAL(&band_lock);
    band_job = job;
    band_result_done = false;
    band_job_pending = true;
    portEXIT_CRITICAL(&band_lock);
    band_job_open = true;
    since_request = 0;
    xTaskNotifyGive(band_task);
}

// Takes a finished band for window `window_number` on. A late result applies when it arrives.
// Returns true when the band changed.
bool take_band(uint32_t window_number)
{
    if (!band_job_open || window_number < band_job.apply_at) {
        return false;
    }
    portENTER_CRITICAL(&band_lock);
    const bool done = band_result_done;
    portEXIT_CRITICAL(&band_lock);
    if (!done) {
        if (window_number == band_job.apply_at) {
            ++late_bands;
        }
        return false;
    }
    band_job_open = false;
    portENTER_CRITICAL(&band_lock);
    taken_band = band_result;
    portEXIT_CRITICAL(&band_lock);
    const BandResult &result = taken_band;
    band_us = result.us;
    longest_band = std::max(longest_band, band_us);
    if (!result.complete) {
        since_request = std::max(since_request, recompute_every);
        return false;
    }
    // A restored band stays until a band from a full new learning time replaces it.
    if (restored && result.job.basis < std::max(active.learn_s, min_learned)) {
        return false;
    }
    restored = false;
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto &stats = result.stats[channel];
        auto &entry = baseline[channel];
        entry.center = stats.center;
        entry.spread = stats.spread;
        entry.lo = stats.lo;
        entry.hi = stats.hi;
        entry.cluster = stats.cluster;
    }
    baseline_valid = true;
    band_basis = result.job.basis;
    band_size = result.size;
    return true;
}

void learn_value(size_t channel, float value)
{
    portENTER_CRITICAL(&band_lock);
    learned_history[channel].append(value);
    portEXIT_CRITICAL(&band_lock);
}

void clear_baseline()
{
    portENTER_CRITICAL(&band_lock);
    for (auto &history : learned_history) {
        history.seen = 0;
    }
    ++generation;
    band_job_pending = false;
    portEXIT_CRITICAL(&band_lock);
    band_job_open = false;
    run_search = {};
    learned = 0;
    since_request = 0;
    baseline_valid = false;
    restored = false;
    band_basis = 0;
    band_size = 0;
    for (auto &entry : baseline) {
        entry = {};
        entry.center = entry.spread = entry.lo = entry.hi = std::numeric_limits<float>::quiet_NaN();
    }
    update_thresholds();
}

// Applies a queued saved band once, at the first window after the settings took effect.
bool take_restore()
{
    if (!restore_requested.exchange(false, std::memory_order_acq_rel)) {
        return false;
    }
    portENTER_CRITICAL(&settings_lock);
    const SavedBand saved = pending_restore;
    portEXIT_CRITICAL(&settings_lock);
    const uint32_t target = std::max(active.learn_s, min_learned);
    if (saved.learn_s != active.learn_s || saved.fixed != active.fixed ||
        saved.horizon_s != active.horizon_s || saved.quantile != active.quantile ||
        saved.basis < target || saved.size < min_learned || learned != 0 ||
        saved.impact_z != active.impact_z) {
        return false;
    }
    for (size_t channel = 0; channel < channels; ++channel) {
        auto &entry = baseline[channel];
        entry.center = saved.band[channel][0];
        entry.spread = saved.band[channel][1];
        entry.lo = saved.band[channel][2];
        entry.hi = saved.band[channel][3];
        entry.cluster = saved.cluster[channel];
        entry.run = {0, saved.longest[channel]};
    }
    baseline_valid = true;
    restored = true;
    band_basis = saved.basis;
    band_size = saved.size;
    return true;
}

bool ready()
{
    return active.enabled && baseline_valid &&
           band_basis >= std::max(active.learn_s, min_learned) && band_size >= min_learned;
}

void start_event(size_t channel, float value, uint64_t index, uint64_t now_us, uint8_t flags)
{
    phase = Phase::event;
    ++event_count;
    event_channel = static_cast<uint8_t>(channel);
    event_flags = flags;
    event_rhythm_reasons = flags & flag_rhythm_mask;
    event_largest = value;
    event_trigger = index;
    quiet_windows = 0;

    const uint64_t pre = static_cast<uint64_t>(active.pre_s) * processing::output_rate_hz;
    portENTER_CRITICAL(&raw_lock);
    event_id = next_id++;
    uint64_t first = index > pre ? index - pre : 0;
    first = std::max(first, last_raw_end);
    if (raw_written > RAW_RING - RAW_MARGIN) {
        first = std::max(first, raw_written - (RAW_RING - RAW_MARGIN));
    }
    ranges[event_id % RANGES] = {event_id, first, 0, true};
    portEXIT_CRITICAL(&raw_lock);

    const Channel entry = (flags & flag_rhythm_mask) ? Channel{} : baseline[channel];
    const Event start{event_start,
                      flags,
                      static_cast<uint8_t>(channel / features),
                      static_cast<uint8_t>(channel % features),
                      event_id,
                      value,
                      entry.center,
                      entry.spread / sigma_per_mad,
                      (flags & flag_drop)        ? entry.drop_on
                      : (flags & flag_sustained) ? entry.body_on
                                                 : entry.on,
                      index,
                      now_us,
                      first,
                      0};
    portENTER_CRITICAL(&status_lock);
    last_start = start;
    portEXIT_CRITICAL(&status_lock);
    emit(start);
}

void end_event(uint64_t index, uint64_t now_us, uint8_t flags)
{
    phase = ready() ? Phase::armed : Phase::learning;
    uint64_t first = 0;
    portENTER_CRITICAL(&raw_lock);
    auto &range = ranges[event_id % RANGES];
    range.end = index;
    range.active = false;
    first = range.first;
    last_raw_end = index;
    portEXIT_CRITICAL(&raw_lock);

    const Channel entry = (event_flags & flag_rhythm_mask) ? Channel{} : baseline[event_channel];
    flags |= event_rhythm_reasons;
    emit({event_end, static_cast<uint8_t>(event_flags | flags),
          static_cast<uint8_t>(event_channel / features),
          static_cast<uint8_t>(event_channel % features), event_id, event_largest, entry.center,
          entry.spread / sigma_per_mad,
          (event_flags & flag_drop)        ? entry.drop_off
          : (event_flags & flag_sustained) ? entry.body_off
                                           : entry.off,
          index, now_us, first, index});
}

// Strongest channel above its trigger threshold, by distance in sigma.
bool window_channel(size_t channel)
{
    return active.rhythm_threshold == 0 || channel % features == 0;
}

// Strongest channel outside its trigger thresholds, by distance beyond the threshold in spreads.
// `drop` tells whether it fell below the drop threshold.
bool strongest(const std::array<float, channels> &values, size_t &best, bool &drop)
{
    float best_score = 0.0f;
    bool found = false;
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto &entry = baseline[channel];
        const bool rise = values[channel] > entry.on;
        const bool fall = values[channel] < entry.drop_on;
        if (!window_channel(channel) || !(rise || fall)) {
            continue;
        }
        const float spread = std::max(entry.spread, 1e-9f);
        const float score =
            (fall ? entry.drop_on - values[channel] : values[channel] - entry.on) / spread;
        if (!found || score > best_score) {
            best = channel;
            best_score = score;
            drop = fall;
            found = true;
        }
    }
    return found;
}

// Rule B while learning: every finite value is in the learned set, so the longest run above the
// new body trigger is found in it, as the replay does over all windows. The exact hour covers
// them all up to 3,600 learned windows. Beyond that, or when `keep` is set because lines moved
// while armed, a learned run is never shortened: the longer of the old and the new value stays.
// The same holds while the history is shorter than the band, as after a restart: it cannot
// contain the runs that were learned before.
// With a new band the band task has counted the runs. Without one, only the channels whose line a
// setting moved from `before` are measured, and all when monitoring was switched: a rise that
// is under way at that moment counts as learned. They need the whole hour, as does a band that was
// requested under other settings or came more than scan_margin windows late. Reading that for nine
// channels at once fills the sensor FIFO, so search_runs() does it in the following blocks.
void rescan_runs(bool keep, bool new_band, bool switched, const std::array<float, channels> &before)
{
    for (size_t channel = 0; channel < channels; ++channel) {
        auto &entry = baseline[channel];
        if (!new_band && !switched && entry.body_on == before[channel]) {
            continue;
        }
        const auto &history = learned_history[channel];
        const bool partial =
            keep || history.seen > learned_set::hour_windows || history.seen < band_basis;
        if (new_band && history.covers(entry.body_on, taken_band.runs[channel])) {
            const uint8_t longest = history.longest_run(entry.body_on, taken_band.runs[channel]);
            entry.run.longest = partial ? std::max(entry.run.longest, longest) : longest;
            continue;
        }
        run_search.open[channel] = true;
        run_search.keep[channel] = partial;
        run_search.seen[channel] = history.seen;
        ++run_search.left;
    }
}

// Searches the next open channel, over the hour before the window of the request.
void search_runs()
{
    for (size_t channel = 0; channel < channels; ++channel) {
        if (!run_search.open[channel]) {
            continue;
        }
        auto &entry = baseline[channel];
        const uint8_t longest =
            learned_history[channel].longest_run(entry.body_on, run_search.seen[channel]);
        entry.run.longest =
            run_search.keep[channel] ? std::max(entry.run.longest, longest) : longest;
        run_search.open[channel] = false;
        --run_search.left;
        return;
    }
}

void finish_run_search()
{
    while (run_search.left > 0) {
        search_runs();
    }
}

// Status first, then the count: who sees the new count finds the final status of that window.
// While a search is open the status is provisional and the count stays behind it.
void publish_window()
{
    publish_status();
    if (run_search.left == 0) {
        published_windows.store(windows_seen, std::memory_order_release);
    }
}

// Channel of a sustained rise: the one furthest beyond its longest learned run.
size_t longest_rise()
{
    size_t best = 0;
    int best_excess = std::numeric_limits<int>::min();
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto &entry = baseline[channel];
        if (!window_channel(channel) || !impact::sustained(entry.run, std::isfinite(entry.split))) {
            continue;
        }
        const int excess = int{entry.run.run} - int{entry.run.longest};
        if (excess > best_excess) {
            best = channel;
            best_excess = excess;
        }
    }
    return best;
}

void finish_chunk(uint64_t chunk_first, uint64_t now_us)
{
    if (!mean_valid || (phase != Phase::armed && phase != Phase::event)) {
        return;
    }
    std::array<float, channels> values{};
    size_t loud_axis = axes;
    float loud_value = 0.0f;
    for (size_t axis = 0; axis < axes; ++axis) {
        const float peak =
            std::max(chunk_max[axis] - mean_ref[axis], mean_ref[axis] - chunk_min[axis]);
        values[channel_of(axis, 1)] = peak;
        if (peak > baseline[channel_of(axis, 1)].off) {
            loud_chunk = true;
        }
        if (peak > baseline[channel_of(axis, 1)].on && peak > loud_value) {
            loud_axis = axis;
            loud_value = peak;
        }
    }
    if (phase == Phase::event) {
        const size_t channel = event_channel;
        if (channel % features == 1 && !(event_flags & flag_drop)) {
            event_largest = std::max(event_largest, values[channel]);
        }
        return;
    }
    if (loud_axis < axes) {
        start_event(channel_of(loud_axis, 1), loud_value, chunk_first, now_us, flag_fast_path);
    }
}

void clear_rhythm()
{
    impact_detector = {};
    rhythm = {};
    extra_capture_started = false;
    chunk_fill = 0;
    loud_chunk = false;
}

void rhythm_alarm(uint8_t flags, const Impact &impact, uint64_t now_us)
{
    if (phase != Phase::event) {
        start_event(channel_of(impact.axis, 1), impact.strength, impact.sample, now_us, flags);
    }
    // Keep an overlapping reason on the end frame of the already open raw clip.
    event_rhythm_reasons |= flags;
    if (event_flags == flags) {
        loud_chunk = true;
        event_largest = std::max(event_largest, impact.strength);
    }
}

void process_impact(const Impact &impact)
{
    const uint32_t incidents = rhythm.status().extra_incidents;
    const uint32_t missing = rhythm.status().missing;
    const ImpactKind kind = rhythm.observe(impact);
    if (kind == ImpactKind::extra) {
        if (rhythm.status().extra_incidents != incidents) {
            extra_capture_started = false;
        }
        if (!extra_capture_started || (phase == Phase::event && event_flags == flag_rhythm_extra)) {
            rhythm_alarm(flag_rhythm_extra, impact, static_cast<uint64_t>(esp_timer_get_time()));
            extra_capture_started = true;
        }
    } else if (kind == ImpactKind::strength_alarm) {
        rhythm_alarm(flag_rhythm_strength, impact, static_cast<uint64_t>(esp_timer_get_time()));
    }
    if (rhythm.status().missing != missing) {
        rhythm_alarm(flag_rhythm_missing, {rhythm.status().last_missing, 0.0f, 0},
                     static_cast<uint64_t>(esp_timer_get_time()));
    }
}

}  // namespace

Settings default_settings()
{
    return {true, 3.0f, {0.1f, 0.5f, 6.0f}, 3600, 2, 2, 30, 0.0f, true, false, 3600, 0.99f, 4.0f};
}

Settings settings()
{
    portENTER_CRITICAL(&settings_lock);
    const Settings copy = requested;
    portEXIT_CRITICAL(&settings_lock);
    return copy;
}

bool set_settings(const Settings &value)
{
    if (!setup::valid(value)) {
        return false;
    }
    portENTER_CRITICAL(&settings_lock);
    requested = value;
    settings_pending = true;
    portEXIT_CRITICAL(&settings_lock);
    return true;
}

void restore_band(const SavedBand &band)
{
    portENTER_CRITICAL(&settings_lock);
    pending_restore = band;
    portEXIT_CRITICAL(&settings_lock);
    restore_requested.store(true, std::memory_order_release);
}

void request_baseline_reset()
{
    reset_count.fetch_add(1, std::memory_order_acq_rel);
}

uint32_t reset_requests()
{
    return reset_count.load(std::memory_order_acquire);
}

void request_rhythm_accept()
{
    rhythm_accept_requested.store(true, std::memory_order_release);
}

Status status()
{
    portENTER_CRITICAL(&status_lock);
    const Status copy = shared_status;
    portEXIT_CRITICAL(&status_lock);
    return copy;
}

uint32_t window_count()
{
    return published_windows.load(std::memory_order_acquire);
}

bool last_trigger(Event &out)
{
    portENTER_CRITICAL(&status_lock);
    out = last_start;
    portEXIT_CRITICAL(&status_lock);
    return out.kind == event_start;
}

uint32_t dropped_frames()
{
    portENTER_CRITICAL(&status_lock);
    const uint32_t count = shared_status.dropped_frames;
    portEXIT_CRITICAL(&status_lock);
    return count;
}

const Event *event_front()
{
    const uint32_t read = tail.load(std::memory_order_relaxed);
    if (read == head.load(std::memory_order_acquire)) {
        return nullptr;
    }
    return &queue[read % EVENT_QUEUE];
}

void event_pop()
{
    tail.store(tail.load(std::memory_order_relaxed) + 1, std::memory_order_release);
}

void consumer_reset()
{
    while (event_front() != nullptr) {
        event_pop();
    }
    portENTER_CRITICAL(&raw_lock);
    send_id = next_id;
    portEXIT_CRITICAL(&raw_lock);
    send_pos = 0;
}

bool raw_next(RawChunk &chunk)
{
    Range range{};
    uint64_t written = 0;
    uint64_t end = 0;
    // Skip events whose samples are all sent, so a later event's samples still go out before
    // the final STATUS. Every pass either returns or advances send_id past a table entry.
    for (size_t pass = 0;; ++pass) {
        if (pass > RANGES) {
            return false;
        }
        portENTER_CRITICAL(&raw_lock);
        written = raw_written;
        // Oldest event at or after send_id that is still in the table.
        bool found = false;
        for (const Range &candidate : ranges) {
            if (candidate.id >= std::max(send_id, session_first_id) &&
                (!found || candidate.id < range.id)) {
                range = candidate;
                found = true;
            }
        }
        portEXIT_CRITICAL(&raw_lock);
        if (!found) {
            return false;
        }
        if (range.id != send_id) {
            send_id = range.id;
            send_pos = range.first;
        }
        end = range.active ? written : std::min(range.end, written);
        send_pos = std::max(send_pos, range.first);
        if (written > RAW_RING - RAW_MARGIN) {
            send_pos = std::max(send_pos, written - (RAW_RING - RAW_MARGIN));
        }
        if (send_pos < end) {
            break;
        }
        if (range.active || send_pos < range.end) {
            return false;  // waiting for more samples of this event
        }
        ++send_id;  // this event is complete
    }
    const auto count = static_cast<uint16_t>(std::min<uint64_t>(end - send_pos, raw_chunk_samples));
    for (uint16_t i = 0; i < count; ++i) {
        const size_t slot = ((send_pos + i) % RAW_RING) * axes;
        for (size_t axis = 0; axis < axes; ++axis) {
            chunk.xyz[i * axes + axis] = raw_ring[slot + axis];
        }
    }
    portENTER_CRITICAL(&raw_lock);
    written = raw_written;
    portEXIT_CRITICAL(&raw_lock);
    const uint64_t first = send_pos;
    send_pos += count;
    if (written + RAW_MARGIN > first + RAW_RING) {
        return false;  // overwritten while copying, the gap shows in the sample index
    }
    chunk.event_id = range.id;
    chunk.first_index = first;
    chunk.count = count;
    return true;
}

void reset_session(uint64_t now_us)
{
    (void)now_us;
    portENTER_CRITICAL(&raw_lock);
    raw_written = 0;
    last_raw_end = 0;
    ranges = {};
    session_first_id = next_id;
    portEXIT_CRITICAL(&raw_lock);
    if (phase == Phase::event) {
        phase = Phase::armed;
    }
    // Runs are windows in a row. The windows before a stop or an error do not count on.
    for (auto &entry : baseline) {
        entry.run.run = 0;
    }
    mean_valid = false;
    clear_rhythm();
    publish_status();
}

void push(const std::array<float, axes> &value, uint64_t outputs)
{
    const size_t slot = ((outputs - 1) % RAW_RING) * axes;
    const bool rhythm_mode = active.rhythm_threshold > 0;
    for (size_t axis = 0; axis < axes; ++axis) {
        const float counts = std::round(value[axis] / processing::m_s2_per_count());
        raw_ring[slot + axis] = static_cast<int16_t>(std::clamp(counts, -32768.0f, 32767.0f));
        if (rhythm_mode) {
            continue;
        }
        if (chunk_fill == 0) {
            chunk_min[axis] = chunk_max[axis] = value[axis];
        } else {
            chunk_min[axis] = std::min(chunk_min[axis], value[axis]);
            chunk_max[axis] = std::max(chunk_max[axis], value[axis]);
        }
    }
    if (rhythm_mode) {
        Impact impact{};
        if (active.enabled &&
            impact_detector.push(value, outputs - 1, active.rhythm_threshold, impact)) {
            process_impact(impact);
        }
        return;
    }
    if (++chunk_fill == chunk_samples) {
        chunk_fill = 0;
        finish_chunk(outputs - chunk_samples, static_cast<uint64_t>(esp_timer_get_time()));
    }
}

void end_block(uint64_t outputs, uint64_t now_us)
{
    portENTER_CRITICAL(&raw_lock);
    raw_written = outputs;
    portEXIT_CRITICAL(&raw_lock);
    if (run_search.left > 0 && !window_in_block) {
        search_runs();
        if (run_search.left == 0) {
            publish_window();
        }
    }
    window_in_block = false;
    if (active.enabled && rhythm.status().accepted && outputs > ImpactDetector::max_delay) {
        const uint32_t missing = rhythm.status().missing;
        // A pending impact may still be reported with an earlier sample index.
        rhythm.advance(outputs - 1 - ImpactDetector::max_delay);
        if (rhythm.status().missing != missing) {
            rhythm_alarm(flag_rhythm_missing, {rhythm.status().last_missing, 0.0f, 0}, now_us);
        }
    }
}

void window(const processing::WindowStats &stats, uint64_t outputs)
{
    // Only when fewer blocks than channels passed since the last window, never in a capture.
    finish_run_search();
    window_in_block = true;
    bool changed = false;
    bool restart_rhythm = false;
    if (band_task == nullptr) {
        xTaskCreatePinnedToCore(band_task_main, "band", 4096, nullptr, 1, &band_task, 0);
        clear_baseline();
    }
    bool relearn = false;
    bool recompute = false;
    bool switched = false;
    portENTER_CRITICAL(&settings_lock);
    if (settings_pending) {
        restart_rhythm = active.rhythm_threshold != requested.rhythm_threshold ||
                         (active.rhythm_threshold > 0 && active.enabled != requested.enabled);
        // A new learning time or mode starts learning anew, like `baseline reset`.
        // So does rule B: the learned set was admitted under other end lines.
        relearn = active.learn_s != requested.learn_s || active.fixed != requested.fixed ||
                  active.impact_z != requested.impact_z;
        switched = active.enabled != requested.enabled;
        recompute =
            active.horizon_s != requested.horizon_s || active.quantile != requested.quantile;
        active = requested;
        settings_pending = false;
        changed = true;
    }
    portEXIT_CRITICAL(&settings_lock);
    // At the first window the saved settings replace the defaults: that is no reset, and the
    // saved band is still to be restored.
    if (relearn && windows_seen > 0) {
        request_baseline_reset();
    }
    const uint32_t resets = reset_requests();
    if (resets != resets_applied) {
        resets_applied = resets;
        relearn = true;
        restore_requested.store(false, std::memory_order_release);  // the reset came first
    }
    if (relearn) {
        clear_baseline();
        restart_rhythm |= active.rhythm_threshold > 0;
        changed = true;
    }
    if (take_restore()) {
        changed = true;
    }
    if (restart_rhythm) {
        if (phase == Phase::event) {
            end_event(outputs, stats.done_us, 0);
        }
        clear_rhythm();
    }
    if (rhythm_accept_requested.exchange(false, std::memory_order_acq_rel) && active.enabled &&
        active.rhythm_threshold > 0) {
        rhythm.accept(outputs - 1);
    }
    const uint32_t window_number = windows_seen;
    const bool armed_before = ready();
    // The band and thresholds that judged the first window of an event stay until it ends. A
    // band computed meanwhile applies at the first window after the event.
    const bool new_band = phase != Phase::event && take_band(window_number);
    if (new_band || changed) {
        band_dirty = true;
    }
    std::array<float, channels> body_before{};
    for (size_t channel = 0; channel < channels; ++channel) {
        body_before[channel] = baseline[channel].body_on;
    }
    if (band_dirty && phase != Phase::event) {
        update_thresholds();
    }
    // The body lines moved: the learned runs are measured again against them. While armed, or
    // after a change of k, a floor or the quantile, without shortening a learned run. During an
    // event the lines stay, so a change waits for its end as they do.
    runs_stale = runs_stale || changed;
    runs_switched = runs_switched || switched;
    if (phase != Phase::event) {
        if (baseline_valid && active.impact_z > 0 && ((new_band && !armed_before) || runs_stale)) {
            rescan_runs(armed_before, new_band, runs_switched, body_before);
        }
        runs_stale = false;
        runs_switched = false;
    }
    if (recompute && !(active.fixed && ready())) {
        request_band(window_number);
    }

    std::array<float, channels> values{};
    for (size_t axis = 0; axis < axes; ++axis) {
        mean_ref[axis] = stats.axis[axis].mean;
        for (size_t feature = 0; feature < features; ++feature) {
            const float value = feature_value(stats.axis[axis], feature);
            values[channel_of(axis, feature)] = value;
            baseline[channel_of(axis, feature)].last = value;
            auto &entry = baseline[channel_of(axis, feature)];
            entry.verdict = 0;
            if (!std::isfinite(value)) {
                entry.verdict = verdict_ignored;
            } else if (ready()) {
                entry.verdict = (value > entry.on ? verdict_above : 0) |
                                (value < entry.drop_on ? verdict_below : 0) |
                                (value > entry.off || value < entry.drop_off ? verdict_outside : 0);
            }
        }
    }
    mean_valid = true;

    // Rule B: runs above the body trigger, counted in every window once a band exists. While a
    // search is open the longest learned run is not known, so a rise can start one window later.
    std::array<uint8_t, channels> ended{};
    bool sustained = false;
    if (baseline_valid) {
        for (size_t c = 0; c < channels; ++c) {
            auto &entry = baseline[c];
            ended[c] = impact::advance(entry.run, values[c], entry.body_on);
            sustained =
                sustained || (active.impact_z > 0 && run_search.left == 0 && window_channel(c) &&
                              impact::sustained(entry.run, std::isfinite(entry.split)));
        }
    }

    if (phase == Phase::event) {
        bool quiet = !loud_chunk;
        if (!(event_flags & flag_rhythm_mask)) {
            for (size_t channel = 0; channel < channels; ++channel) {
                const auto &entry = baseline[channel];
                const float off = (event_flags & flag_sustained) && channel == event_channel
                                      ? entry.body_off
                                      : entry.off;
                quiet = quiet && (!window_channel(channel) ||
                                  (values[channel] <= off && values[channel] >= entry.drop_off));
            }
            event_largest = (event_flags & flag_drop)
                                ? std::min(event_largest, values[event_channel])
                                : std::max(event_largest, values[event_channel]);
        }
        quiet_windows = quiet ? quiet_windows + 1 : 0;
        const uint64_t length = outputs - event_trigger;
        if (quiet_windows >= active.post_s) {
            end_event(outputs, stats.done_us, 0);
        } else if (length >= static_cast<uint64_t>(active.max_s) * processing::output_rate_hz) {
            end_event(outputs, stats.done_us, flag_max_length);
        }
    } else {
        size_t channel = 0;
        bool drop = false;
        const bool armed = ready();
        if (armed && strongest(values, channel, drop)) {
            start_event(channel, values[channel], stats.first_index, stats.done_us,
                        drop ? flag_drop : uint8_t{0});
        } else if (armed && sustained) {
            start_event(longest_rise(), values[longest_rise()], stats.first_index, stats.done_us,
                        flag_sustained);
        } else if (!armed || !active.fixed) {
            // A run that ended outside an event is learned.
            for (size_t c = 0; c < channels && baseline_valid; ++c) {
                auto &run = baseline[c].run;
                run.longest = std::max(run.longest, ended[c]);
            }
            // Learning: every finite value. Armed in continuous mode: values inside the end lines.
            bool any = false;
            for (size_t c = 0; c < channels; ++c) {
                auto &entry = baseline[c];
                if ((entry.verdict & (verdict_ignored | verdict_outside)) == 0) {
                    learn_value(c, values[c]);
                    entry.verdict |= verdict_learned;
                    any = true;
                }
            }
            if (any) {
                ++learned;
                ++since_request;
            }
            // Recompute every few learned windows, and as soon as the learning time is reached.
            const uint32_t target = std::max(active.learn_s, min_learned);
            // A restored band waits for a full new learning time before the next request.
            if (((any && since_request >= recompute_every) ||
                 (!armed && learned >= target && band_basis < target)) &&
                !(restored && learned < target)) {
                request_band(window_number);
            }
        }
        if (phase != Phase::event) {
            phase = !active.enabled ? Phase::off : ready() ? Phase::armed : Phase::learning;
        }
    }
    loud_chunk = false;
    ++windows_seen;
    window_first_index = stats.first_index;
    window_done_us = stats.done_us;
    publish_window();
}

void session_end(uint64_t outputs, uint64_t now_us)
{
    finish_run_search();
    if (phase == Phase::event) {
        end_event(outputs, now_us, flag_session_end);
    }
    publish_window();
}

}  // namespace monitor
