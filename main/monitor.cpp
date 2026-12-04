#include "monitor.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <limits>

#include "esp_attr.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"

namespace monitor {
namespace {

// Raw ring at 10 kHz in counts: 2^18 samples, 26 s, 1.5 MB in PSRAM.
constexpr uint64_t RAW_RING = 1U << 18;
// Samples the producer may write between two published positions (one block) plus margin.
constexpr uint64_t RAW_MARGIN = 256;
constexpr size_t EVENT_QUEUE = 16;
constexpr size_t RANGES = 4;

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
std::atomic<bool> reset_requested{false};

// ---- Capture task state -----------------------------------------------------------------
Settings active;
EXT_RAM_BSS_ATTR std::array<std::array<float, ring_minutes>, channels> minute_ring;
EXT_RAM_BSS_ATTR std::array<std::array<float, minute_windows>, channels> minute_values;
EXT_RAM_BSS_ATTR std::array<float, ring_minutes> scratch;
size_t minute_count;  // windows in minute_values
size_t ring_head;
size_t ring_count;
uint32_t learned;
std::array<Channel, channels> baseline;
bool baseline_valid;

Phase phase = Phase::learning;
uint32_t next_id = 1;
uint32_t event_count;
uint32_t event_id;
uint8_t event_channel;
uint8_t event_flags;
float event_largest;
uint64_t event_trigger;
uint32_t quiet_windows;
bool loud_chunk;  // a 100 ms chunk of the current window exceeded an end threshold

std::array<float, axes> mean_ref;
bool mean_valid;
std::array<float, axes> chunk_min;
std::array<float, axes> chunk_max;
uint32_t chunk_fill;

EXT_RAM_BSS_ATTR std::array<int16_t, axes * RAW_RING> raw_ring;

// ---- Shared with the data port task ------------------------------------------------------
portMUX_TYPE raw_lock = portMUX_INITIALIZER_UNLOCKED;
uint64_t raw_written;  // samples written into raw_ring in this session
std::array<Range, RANGES> ranges;
uint64_t last_raw_end;
uint32_t session_first_id = 1;

portMUX_TYPE status_lock = portMUX_INITIALIZER_UNLOCKED;
Status shared_status;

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

// Median as numpy computes it: the mean of the two middle values for an even count.
float median_of(float *values, size_t count)
{
    std::sort(values, values + count);
    const size_t middle = count / 2;
    return count % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2.0f;
}

void publish_status()
{
    Status copy{};
    copy.phase = phase;
    copy.learned_windows = learned;
    copy.minutes = static_cast<uint16_t>(ring_count);
    copy.events = event_count;
    copy.active_id = phase == Phase::event ? event_id : 0;
    copy.dropped_frames = dropped_frames;
    copy.channel = baseline;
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

void recompute_baseline()
{
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto &values = minute_ring[channel];
        std::copy(values.begin(), values.begin() + ring_count, scratch.begin());
        const float median = median_of(scratch.data(), ring_count);
        for (size_t i = 0; i < ring_count; ++i) {
            scratch[i] = std::fabs(values[i] - median);
        }
        const float mad = median_of(scratch.data(), ring_count);
        auto &entry = baseline[channel];
        entry.median = median;
        entry.mad = mad;
    }
    baseline_valid = ring_count >= min_minutes;
}

void update_thresholds()
{
    for (size_t channel = 0; channel < channels; ++channel) {
        auto &entry = baseline[channel];
        const float floor = active.floor[channel % features];
        const float sigma = sigma_per_mad * entry.mad;
        entry.on = std::max(entry.median + active.k * sigma, floor);
        entry.off = std::max(entry.median + 0.5f * active.k * sigma, off_floor_ratio * floor);
    }
}

void learn(const std::array<float, channels> &values)
{
    for (size_t channel = 0; channel < channels; ++channel) {
        minute_values[channel][minute_count] = values[channel];
    }
    ++learned;
    if (++minute_count < minute_windows) {
        return;
    }
    minute_count = 0;
    for (size_t channel = 0; channel < channels; ++channel) {
        std::copy(minute_values[channel].begin(), minute_values[channel].end(), scratch.begin());
        minute_ring[channel][ring_head] = median_of(scratch.data(), minute_windows);
    }
    ring_head = (ring_head + 1) % ring_minutes;
    ring_count = std::min(ring_count + 1, ring_minutes);
    recompute_baseline();
    update_thresholds();
}

void clear_baseline()
{
    minute_count = 0;
    ring_head = 0;
    ring_count = 0;
    learned = 0;
    baseline_valid = false;
    baseline = {};
}

bool ready()
{
    return active.enabled && baseline_valid && learned >= active.learn_s;
}

void start_event(size_t channel, float value, uint64_t index, uint64_t now_us, uint8_t flags)
{
    phase = Phase::event;
    ++event_count;
    event_channel = static_cast<uint8_t>(channel);
    event_flags = flags;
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

    const auto &entry = baseline[channel];
    emit({event_start, flags, static_cast<uint8_t>(channel / features),
          static_cast<uint8_t>(channel % features), event_id, value, entry.median, entry.mad,
          entry.on, index, now_us, first, 0});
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

    const auto &entry = baseline[event_channel];
    emit({event_end, static_cast<uint8_t>(event_flags | flags),
          static_cast<uint8_t>(event_channel / features),
          static_cast<uint8_t>(event_channel % features), event_id, event_largest, entry.median,
          entry.mad, entry.off, index, now_us, first, index});
}

// Strongest channel above its trigger threshold, by distance in sigma.
bool strongest(const std::array<float, channels> &values, size_t &best)
{
    float best_score = 0.0f;
    bool found = false;
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto &entry = baseline[channel];
        if (!(values[channel] > entry.on)) {
            continue;
        }
        const float sigma = std::max(sigma_per_mad * entry.mad, 1e-9f);
        const float score = (values[channel] - entry.median) / sigma;
        if (!found || score > best_score) {
            best = channel;
            best_score = score;
            found = true;
        }
    }
    return found;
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
        if (channel % features == 1) {
            event_largest = std::max(event_largest, values[channel]);
        }
        return;
    }
    if (loud_axis < axes) {
        start_event(channel_of(loud_axis, 1), loud_value, chunk_first, now_us, flag_fast_path);
    }
}

}  // namespace

Settings default_settings()
{
    return {true, 6.0f, {0.1f, 0.5f, 6.0f}, 3600, 2, 2, 30};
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
    const bool valid = value.k >= 1.0f && value.k <= 100.0f && value.floor[0] >= 0.0f &&
                       value.floor[1] >= 0.0f && value.floor[2] >= 0.0f &&
                       value.learn_s <= 7 * 86400 && value.pre_s <= 10 && value.post_s >= 1 &&
                       value.post_s <= 60 && value.max_s >= 1 && value.max_s <= 600;
    if (!valid) {
        return false;
    }
    portENTER_CRITICAL(&settings_lock);
    requested = value;
    settings_pending = true;
    portEXIT_CRITICAL(&settings_lock);
    return true;
}

void request_baseline_reset()
{
    reset_requested.store(true, std::memory_order_release);
}

Status status()
{
    portENTER_CRITICAL(&status_lock);
    const Status copy = shared_status;
    portEXIT_CRITICAL(&status_lock);
    return copy;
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
    const uint64_t end = range.active ? written : std::min(range.end, written);
    send_pos = std::max(send_pos, range.first);
    if (written > RAW_RING - RAW_MARGIN) {
        send_pos = std::max(send_pos, written - (RAW_RING - RAW_MARGIN));
    }
    if (send_pos >= end) {
        if (!range.active && send_pos >= range.end) {
            ++send_id;  // this event is complete
        }
        return false;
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
    mean_valid = false;
    chunk_fill = 0;
    loud_chunk = false;
}

void push(const std::array<float, axes> &value, uint64_t outputs)
{
    const size_t slot = ((outputs - 1) % RAW_RING) * axes;
    for (size_t axis = 0; axis < axes; ++axis) {
        const float counts = std::round(value[axis] / processing::m_s2_per_count);
        raw_ring[slot + axis] = static_cast<int16_t>(std::clamp(counts, -32768.0f, 32767.0f));
        if (chunk_fill == 0) {
            chunk_min[axis] = chunk_max[axis] = value[axis];
        } else {
            chunk_min[axis] = std::min(chunk_min[axis], value[axis]);
            chunk_max[axis] = std::max(chunk_max[axis], value[axis]);
        }
    }
    if (++chunk_fill == chunk_samples) {
        chunk_fill = 0;
        finish_chunk(outputs - chunk_samples, static_cast<uint64_t>(esp_timer_get_time()));
    }
}

void end_block(uint64_t outputs, uint64_t now_us)
{
    (void)now_us;
    portENTER_CRITICAL(&raw_lock);
    raw_written = outputs;
    portEXIT_CRITICAL(&raw_lock);
}

void window(const processing::WindowStats &stats, uint64_t outputs)
{
    bool changed = false;
    portENTER_CRITICAL(&settings_lock);
    if (settings_pending) {
        active = requested;
        settings_pending = false;
        changed = true;
    }
    portEXIT_CRITICAL(&settings_lock);
    if (reset_requested.exchange(false, std::memory_order_acq_rel)) {
        clear_baseline();
        changed = true;
    }
    if (changed) {
        update_thresholds();
    }

    std::array<float, channels> values{};
    bool finite = true;
    for (size_t axis = 0; axis < axes; ++axis) {
        mean_ref[axis] = stats.axis[axis].mean;
        for (size_t feature = 0; feature < features; ++feature) {
            const float value = feature_value(stats.axis[axis], feature);
            values[channel_of(axis, feature)] = value;
            baseline[channel_of(axis, feature)].last = value;
            finite = finite && std::isfinite(value);
        }
    }
    mean_valid = true;

    if (phase == Phase::event) {
        bool quiet = !loud_chunk;
        for (size_t channel = 0; channel < channels; ++channel) {
            quiet = quiet && values[channel] <= baseline[channel].off;
        }
        event_largest = std::max(event_largest, values[event_channel]);
        quiet_windows = quiet ? quiet_windows + 1 : 0;
        const uint64_t length = outputs - event_trigger;
        if (quiet_windows >= active.post_s) {
            end_event(outputs, stats.done_us, 0);
        } else if (length >= static_cast<uint64_t>(active.max_s) * processing::output_rate_hz) {
            end_event(outputs, stats.done_us, flag_max_length);
        }
    } else {
        size_t channel = 0;
        if (ready() && strongest(values, channel)) {
            start_event(channel, values[channel], stats.first_index, stats.done_us, 0);
        } else if (finite) {
            learn(values);
        }
        if (phase != Phase::event) {
            phase = !active.enabled ? Phase::off : ready() ? Phase::armed : Phase::learning;
        }
    }
    loud_chunk = false;
    publish_status();
}

void session_end(uint64_t outputs, uint64_t now_us)
{
    if (phase == Phase::event) {
        end_event(outputs, now_us, flag_session_end);
    }
    publish_status();
}

}  // namespace monitor
