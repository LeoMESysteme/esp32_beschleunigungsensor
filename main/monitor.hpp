#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "impact_rhythm.hpp"
#include "processing.hpp"

// Long-term monitoring: a median baseline per feature, triggers on outliers and events with
// pre-trigger raw data at 10 kHz. scripts/events.py is the reference model.
//
// Features per axis: RMS, peak and kurtosis of each 1 s window, 9 channels in total.
// Baseline: the median of 60 window values forms a minute value, a ring keeps 1440 minute
// values (24 h), and median and MAD over the ring give the baseline. sigma = 1.4826 * MAD.
// Trigger: value > max(median + k * sigma, floor). The event ends after `post_s` windows in a
// row with every value <= max(median + k / 2 * sigma, 0.8 * floor), or after `max_s`.
// Drop trigger, for channels whose median is at least the floor: value < min(median - k * sigma,
// 0.5 * median). It ends like a rise, with every such value >= min(median - k / 2 * sigma,
// 0.75 * median).
// Fast path: the peak of every 100 ms chunk is checked against the peak thresholds.
namespace monitor {

inline constexpr size_t axes = 3;
inline constexpr size_t features = 3;  // rms, peak, kurtosis
inline constexpr size_t channels = axes * features;
inline constexpr size_t minute_windows = 60;
inline constexpr size_t ring_minutes = 1440;
inline constexpr size_t min_minutes = 2;         // baseline needs at least this many minutes
inline constexpr uint32_t chunk_samples = 1000;  // 100 ms fast path at 10 kHz
inline constexpr size_t raw_chunk_samples = 500;
inline constexpr float sigma_per_mad = 1.4826f;
inline constexpr float off_floor_ratio = 0.8f;
inline constexpr float drop_on_ratio = 0.5f;    // a drop must reach at most half the median
inline constexpr float drop_off_ratio = 0.75f;  // and ends above three quarters of it

enum class Feature : uint8_t { rms = 0, peak = 1, kurtosis = 2 };

struct Settings {
    bool enabled;
    float k;
    std::array<float, features> floor;  // m/s^2 for rms and peak, plain number for kurtosis
    uint32_t learn_s;                   // windows to learn before the first trigger
    uint32_t pre_s;
    uint32_t post_s;
    uint32_t max_s;
    float rhythm_threshold;  // 0 selects the ordinary trigger
    bool drop;               // also trigger when a value falls below the baseline
};

Settings default_settings();

enum class Phase : uint8_t { off, learning, armed, event };

struct Channel {
    float median;
    float mad;
    float on;        // trigger threshold
    float off;       // end threshold
    float drop_on;   // drop trigger threshold, -infinity when drops are off for this channel
    float drop_off;  // drop end threshold, -infinity when drops are off for this channel
    float last;      // value of the last window
};

struct Status {
    Phase phase;
    uint32_t learned_windows;
    uint16_t minutes;
    uint32_t events;          // events started since boot
    uint32_t active_id;       // 0 when no event is active
    uint32_t dropped_frames;  // event frames lost because the queue was full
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
inline constexpr uint8_t flag_drop = 64;  // the value fell below the drop trigger threshold
inline constexpr uint8_t flag_rhythm_mask =
    flag_rhythm_extra | flag_rhythm_missing | flag_rhythm_strength;

struct Event {
    uint8_t kind;
    uint8_t flags;
    uint8_t axis;
    uint8_t feature;
    uint32_t id;
    float value;  // start: triggering value, end: largest (drop: smallest) value of that channel
    float median;
    float mad;
    float threshold;  // start: trigger threshold, end: end threshold (drop: drop thresholds)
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

// Any task.
Settings settings();
bool set_settings(const Settings &value);  // applied at the next window boundary
void request_baseline_reset();             // applied at the next window boundary
void request_rhythm_accept();              // freeze the approved training data at the next window
Status status();
// Windows processed since boot. Changes once per window, after status() covers that window.
uint32_t window_count();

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
