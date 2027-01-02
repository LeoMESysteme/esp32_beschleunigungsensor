#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "impact_rhythm.hpp"
#include "impact_rule.hpp"
#include "processing.hpp"

// Long-term monitoring: a learned band per feature, triggers on outliers and events with
// pre-trigger raw data at 10 kHz. scripts/events.py is the reference model and
// docs/firmware/baseline-v2-design.md the specification (baseline v2, stage A).
//
// Features per axis: RMS, peak and kurtosis of each 1 s window, 9 channels in total.
// Learned set: per channel, the accepted window values of the last `horizon_s` windows (fixed
// mode: of the learning time), at most 24 h. Band: center = median, spread = 1.4826 * MAD,
// lo and hi = quantiles 1 - q and q (numpy `linear`).
// Trigger: value > max(hi + k * spread, floor). The event ends after `post_s` windows in a row
// with every value <= max(hi + k / 2 * spread, 0.8 * floor) and >= the drop end, or after
// `max_s`. Drops, for channels whose center is at least a positive floor: value < lo - k * spread,
// ending at lo - k / 2 * spread.
// Learning: every finite value while learning; after arming, in continuous mode, every value
// inside its end lines. Event windows are not learned and the thresholds are held during an event.
// The band is recomputed in a low-priority task from the set after every `recompute_every`
// learned windows and applies exactly `apply_delay` windows after the request.
// Fast path: the peak of every 100 ms chunk is checked against the peak thresholds.
// Rule B (impact_z > 0, impact_rule.hpp): a channel whose learned set holds a cluster of impact
// windows gets impact lines above the cluster and body lines for the windows between the
// impacts. Its trigger and end are the larger of the stage A and the impact lines. A run of
// windows above the body trigger that is `run_margin` longer than the longest learned run starts
// a sustained-rise event, which ends at the body end line. docs/firmware/impact-rule-firmware.md.
// Restore: a band saved by node_store applies at the first window after a restart when it was
// learned with the active settings. It arms at once and stays until a band computed from a
// full new learning time replaces it; requests wait until then.
namespace monitor {

inline constexpr size_t axes = 3;
inline constexpr size_t features = 3;  // rms, peak, kurtosis
inline constexpr size_t channels = axes * features;
inline constexpr uint32_t ring_windows = 86400;  // 24 h of 1 s windows per channel
inline constexpr uint32_t min_learned = 30;      // learned windows needed before arming
inline constexpr uint32_t recompute_every = 10;  // windows between band recomputations
inline constexpr uint32_t apply_delay = 2;       // windows from request to applied band
inline constexpr uint32_t chunk_samples = 1000;  // 100 ms fast path at 10 kHz
inline constexpr size_t raw_chunk_samples = 500;
inline constexpr float sigma_per_mad = 1.4826f;
inline constexpr float off_floor_ratio = impact::end_floor_ratio;

// Verdict bits of a channel for one window, as sent in the band channel STATUS.
inline constexpr uint8_t verdict_above = 1;    // above the trigger
inline constexpr uint8_t verdict_below = 2;    // below the drop trigger
inline constexpr uint8_t verdict_outside = 4;  // outside the end lines
inline constexpr uint8_t verdict_learned = 8;
inline constexpr uint8_t verdict_pending = 16;  // stage B
inline constexpr uint8_t verdict_ignored = 32;  // not finite

enum class Feature : uint8_t { rms = 0, peak = 1, kurtosis = 2 };

struct Settings {
    bool enabled;
    float k;                            // margin beyond the normal range, in spreads
    std::array<float, features> floor;  // m/s^2 for rms and peak, plain number for kurtosis
    uint32_t learn_s;                   // windows to learn before the first trigger
    uint32_t pre_s;
    uint32_t post_s;
    uint32_t max_s;
    float rhythm_threshold;  // 0 selects the ordinary trigger
    bool drop;               // also trigger when a value falls below the band
    bool fixed;              // fixed mode: learn once, then freeze the band
    uint32_t horizon_s;      // memory of the continuous band in windows
    float quantile;          // upper quantile q of the normal range, 0.9 to 0.999
    float impact_z;          // rule B: margin of the impact lines, 0 for stage A alone

    bool operator==(const Settings &) const = default;
};

Settings default_settings();

// setup_validation.cpp checks every change against these limits and reports them.
namespace limits {
inline constexpr float k_min = 0.5f, k_max = 20.0f;
inline constexpr float floor_min = 0.0f;
inline constexpr uint32_t learn_min_s = 30, learn_max_s = 7 * 86400;
inline constexpr uint32_t horizon_min_s = 60, horizon_max_s = ring_windows;
inline constexpr float quantile_min = 0.9f, quantile_max = 0.999f;
inline constexpr uint32_t pre_max_s = 10;
inline constexpr uint32_t post_min_s = 1, post_max_s = 60;
inline constexpr uint32_t event_min_s = 1, event_max_s = 600;
inline constexpr float rhythm_max = 100.0f;
inline constexpr float impact_z_min = impact::z_min, impact_z_max = impact::z_max;  // or 0
}  // namespace limits

enum class Phase : uint8_t { off, learning, armed, event };

struct Channel {
    float center;    // median of the learned set
    float spread;    // 1.4826 * MAD of the learned set
    float lo;        // quantile 1 - q
    float hi;        // quantile q
    float on;        // trigger threshold
    float off;       // end threshold
    float drop_on;   // drop trigger threshold, -infinity when drops are off for this channel
    float drop_off;  // drop end threshold, -infinity when drops are off for this channel
    float body_on;   // rule B body trigger, equal to `on` without an impact cluster
    float body_off;  // rule B body end, equal to `off` without an impact cluster
    float split;     // rule B cluster split, +infinity without an impact cluster
    impact::Cluster cluster;  // impact cluster statistics of the band, members 0 for none
    impact::Run run;          // windows above the body trigger and the longest learned run
    float last;               // value of the last window
    uint8_t verdict;          // verdict bits of the last window
};

struct Status {
    Phase phase;
    bool holding;              // thresholds held because an event is active
    bool restored;             // the band in use was restored after a restart
    uint32_t band_basis;       // learned windows the band in use was computed from
    uint32_t resets;           // reset_requests() that this status covers
    uint32_t learned_windows;  // windows with at least one learned value since reset
    uint32_t set_size;         // values in the smallest learned set of the band in use
    uint32_t late_bands;       // band recomputations that missed their window
    uint32_t band_us;          // time the band task took for the last band, 0 before the first
    uint32_t longest_band_us;  // longest of these since boot
    uint32_t events;           // events started since boot
    uint32_t active_id;        // 0 when no event is active
    uint32_t dropped_frames;   // event frames lost because the queue was full
    std::array<Channel, channels> channel;
    RhythmStatus rhythm;
    uint32_t window_count;    // windows processed since boot, see window_count()
    uint64_t window_first;    // first 10 kHz sample of the last processed window
    uint64_t window_done_us;  // uptime when that window was complete
    Settings settings;        // settings the thresholds were computed with
};

inline constexpr uint8_t event_start = 1;
inline constexpr uint8_t event_end = 2;
inline constexpr uint8_t flag_fast_path = 1;    // triggered by a 100 ms peak
inline constexpr uint8_t flag_max_length = 2;   // ended because it reached max_s
inline constexpr uint8_t flag_session_end = 4;  // ended because the capture stopped
inline constexpr uint8_t flag_rhythm_extra = 8;
inline constexpr uint8_t flag_rhythm_missing = 16;
inline constexpr uint8_t flag_rhythm_strength = 32;
inline constexpr uint8_t flag_drop = 64;        // the value fell below the drop trigger threshold
inline constexpr uint8_t flag_sustained = 128;  // rule B: a run above the body trigger
inline constexpr uint8_t flag_rhythm_mask =
    flag_rhythm_extra | flag_rhythm_missing | flag_rhythm_strength;

struct Event {
    uint8_t kind;
    uint8_t flags;
    uint8_t axis;
    uint8_t feature;
    uint32_t id;
    float value;   // start: triggering value, end: largest (drop: smallest) value of that channel
    float median;  // band center
    float mad;     // band spread / 1.4826
    float threshold;  // start: trigger, end: end threshold (drop: drop, sustained rise: body)
    uint64_t index;   // start: trigger sample, end: first sample after the event (10 kHz)
    uint64_t timestamp_us;
    uint64_t raw_first;  // first raw sample sent for this event
    uint64_t raw_end;    // end: one past the last raw sample, start: 0
};

struct RawChunk {
    uint32_t event_id;
    uint64_t first_index;
    uint16_t count;
    std::array<int16_t, axes * raw_chunk_samples> xyz;  // counts, x y z interleaved
};

// A band as node_store saves it: the settings that shape the band and its values.
struct SavedBand {
    uint32_t learn_s;
    bool fixed;
    uint32_t horizon_s;
    float quantile;
    uint32_t basis;
    uint32_t size;
    std::array<std::array<float, 4>, channels> band;  // center, spread, lo, hi
    float impact_z;                                   // rule B setting the band was learned with
    std::array<impact::Cluster, channels> cluster;    // rule B cluster statistics, layout 2
    std::array<uint8_t, channels> longest;            // rule B longest learned runs, layout 2
};

// Any task.
Settings settings();
// Queues a saved band for the first window of the next capture. It is dropped there unless
// learn_s, fixed, horizon_s, quantile and impact_z match the active settings and it was ready.
void restore_band(const SavedBand &band);
bool set_settings(const Settings &value);  // applied at the next window boundary
void request_baseline_reset();             // applied at the next window boundary
// Baseline resets since boot, asked for or caused by a changed learning setting. Counts at the
// request, so it is ahead of Status::resets until the next window.
uint32_t reset_requests();
void request_rhythm_accept();  // freeze the approved training data at the next window
Status status();
// Windows processed since boot. Changes once per window, after status() covers that window. After
// a changed setting the longest learned runs in status() follow some blocks later: until then this
// count is behind Status::window_count. A reader that needs the final values reads the count first
// and then a status with the same count.
uint32_t window_count();
// The last event start since boot, also after the event has ended. False when there was none.
bool last_trigger(Event &out);

// Event frames lost because the queue was full, since boot.
uint32_t dropped_frames();

// Data port task.
const Event *event_front();
void event_pop();
void consumer_reset();
// Copies the next raw samples of an event that are not sent yet. Samples overwritten before
// they could be sent are skipped and show as a gap in the sample index.
bool raw_next(RawChunk &chunk);

// Capture task (processing.cpp).
void reset_session(uint64_t now_us);
void push(const std::array<float, axes> &value, uint64_t outputs);
void end_block(uint64_t outputs, uint64_t now_us);
void window(const processing::WindowStats &stats, uint64_t outputs);
void session_end(uint64_t outputs, uint64_t now_us);

}  // namespace monitor
