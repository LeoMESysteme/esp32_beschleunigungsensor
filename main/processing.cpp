#include "processing.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <limits>

#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "monitor.hpp"
#include "resampler_taps.hpp"
#include "spectrum.hpp"

namespace processing {
namespace {

// Polyphase rational resampler, 26 666.67 Hz * 3 / 8 = 10 000 Hz.
// Output n takes input k = floor(8n / 3) as its newest sample and phase p = 8n mod 3:
// y[n] = sum_j taps[p + 3j] * x[k - j].
constexpr size_t PER_PHASE = resampler_taps.size() / interp;
static_assert(resampler_taps.size() % interp == 0);
static_assert(interp < decim);  // at most one output per input sample

using PhaseTaps = std::array<std::array<float, PER_PHASE>, interp>;

// Each phase reversed, so it lines up with the history from oldest to newest sample.
constexpr PhaseTaps make_phases()
{
    PhaseTaps phases{};
    for (size_t phase = 0; phase < interp; ++phase) {
        for (size_t tap = 0; tap < PER_PHASE; ++tap) {
            phases[phase][tap] = resampler_taps[phase + interp * (PER_PHASE - 1 - tap)];
        }
    }
    return phases;
}

constexpr PhaseTaps phases = make_phases();

constexpr size_t QUEUE_SIZE = 8;

// Moment sums of (y - reference) per axis. The reference is the first sample of the window,
// so the central moments do not cancel against the 1 g offset. Short float sums per block
// are flushed into double sums, because double arithmetic is emulated on the ESP32-S3.
struct Accumulator {
    float reference;
    float min;
    float max;
    std::array<float, 4> partial;
    std::array<double, 4> total;

    void begin(float value)
    {
        reference = min = max = value;
        partial = {};
        total = {};
    }

    void add(float value)
    {
        min = std::min(min, value);
        max = std::max(max, value);
        const float d = value - reference;
        const float d2 = d * d;
        partial[0] += d;
        partial[1] += d2;
        partial[2] += d2 * d;
        partial[3] += d2 * d2;
    }

    void flush()
    {
        for (size_t power = 0; power < total.size(); ++power) {
            total[power] += partial[power];
        }
        partial = {};
    }

    AxisStats finish() const
    {
        const double n = window_samples;
        const double mu = total[0] / n;
        const double e2 = total[1] / n;
        const double e3 = total[2] / n;
        const double e4 = total[3] / n;
        const double m2 = e2 - mu * mu;
        const double m4 = e4 - 4 * mu * e3 + 6 * mu * mu * e2 - 3 * mu * mu * mu * mu;
        const double mean = reference + mu;
        AxisStats stats{};
        stats.mean = static_cast<float>(mean);
        stats.min = min;
        stats.max = max;
        stats.rms = m2 > 0 ? static_cast<float>(std::sqrt(m2)) : 0.0f;
        stats.peak = static_cast<float>(std::max(max - mean, mean - min));
        stats.kurtosis =
            m2 > 0 ? static_cast<float>(m4 / (m2 * m2)) : std::numeric_limits<float>::quiet_NaN();
        return stats;
    }
};

// Doubled ring per axis: the newest PER_PHASE samples are always contiguous at history[pos].
std::array<std::array<float, 2 * PER_PHASE>, 3> history;
size_t pos;
uint64_t inputs;
uint64_t outputs;
uint32_t in_window;
uint32_t busy_us;
uint32_t dropped;
std::array<Accumulator, 3> accumulators;

std::array<WindowStats, QUEUE_SIZE> queue;
std::atomic<uint32_t> head{0};
std::atomic<uint32_t> tail{0};
portMUX_TYPE latest_lock = portMUX_INITIALIZER_UNLOCKED;
WindowStats latest_window;
bool has_latest;
uint64_t latest_done_us;

float dot(const std::array<float, PER_PHASE> &taps, const float *samples)
{
    float sum = 0.0f;
    for (size_t tap = 0; tap < PER_PHASE; ++tap) {
        sum += taps[tap] * samples[tap];
    }
    return sum;
}

void finish_window(uint64_t first_index)
{
    WindowStats window{};
    window.first_index = first_index;
    window.done_us = static_cast<uint64_t>(esp_timer_get_time());
    window.busy_us = busy_us;
    for (size_t axis = 0; axis < accumulators.size(); ++axis) {
        accumulators[axis].flush();
        window.axis[axis] = accumulators[axis].finish();
    }
    busy_us = 0;

    const uint32_t write = head.load(std::memory_order_relaxed);
    if (write - tail.load(std::memory_order_acquire) == QUEUE_SIZE) {
        ++dropped;
    } else {
        window.dropped = dropped;
        queue[write % QUEUE_SIZE] = window;
        head.store(write + 1, std::memory_order_release);
    }
    window.dropped = dropped;
    latest_done_us = window.done_us;
    portENTER_CRITICAL(&latest_lock);
    latest_window = window;
    has_latest = true;
    portEXIT_CRITICAL(&latest_lock);
}

void push_input(const std::array<float, 3> &xyz)
{
    if (inputs == 0) {
        // Samples before the first one repeat it, so the filter starts without a step.
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            history[axis].fill(xyz[axis]);
        }
    }
    for (size_t axis = 0; axis < xyz.size(); ++axis) {
        history[axis][pos] = xyz[axis];
        history[axis][pos + PER_PHASE] = xyz[axis];
    }
    pos = pos + 1 == PER_PHASE ? 0 : pos + 1;

    if (outputs * decim / interp != inputs++) {
        return;
    }
    const auto &taps = phases[outputs * decim % interp];
    std::array<float, 3> output;
    for (size_t axis = 0; axis < xyz.size(); ++axis) {
        const float value = dot(taps, history[axis].data() + pos) * m_s2_per_count;
        if (in_window == 0) {
            accumulators[axis].begin(value);
        }
        accumulators[axis].add(value);
        output[axis] = value;
    }
    ++outputs;
    welch::push(output, outputs);
    monitor::push(output, outputs);
    if (++in_window == window_samples) {
        in_window = 0;
        finish_window(outputs - window_samples);
        welch::window_end(outputs, latest_done_us);
        monitor::window(latest_window, outputs);
    }
}

}  // namespace

void reset()
{
    pos = 0;
    inputs = 0;
    outputs = 0;
    in_window = 0;
    busy_us = 0;
    dropped = 0;
    portENTER_CRITICAL(&latest_lock);
    has_latest = false;
    portEXIT_CRITICAL(&latest_lock);
    welch::reset();
    monitor::reset_session(static_cast<uint64_t>(esp_timer_get_time()));
}

void finish_session()
{
    monitor::session_end(outputs, static_cast<uint64_t>(esp_timer_get_time()));
}

void feed(const capture::Block &block)
{
    const int64_t start_us = esp_timer_get_time();
    for (size_t sample = 0; sample < capture::samples_per_block; ++sample) {
        const uint8_t *bytes = block.data() + sample * capture::bytes_per_sample;
        std::array<float, 3> xyz;
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            const uint16_t bits = bytes[2 * axis] | (bytes[2 * axis + 1] << 8);
            xyz[axis] = std::bit_cast<int16_t>(bits);
        }
        push_input(xyz);
    }
    for (auto &accumulator : accumulators) {
        accumulator.flush();
    }
    welch::step();
    monitor::end_block(outputs, static_cast<uint64_t>(esp_timer_get_time()));
    busy_us += static_cast<uint32_t>(esp_timer_get_time() - start_us);
}

bool latest(WindowStats &out)
{
    portENTER_CRITICAL(&latest_lock);
    const bool valid = has_latest;
    out = latest_window;
    portEXIT_CRITICAL(&latest_lock);
    return valid;
}

const WindowStats *front()
{
    const uint32_t read = tail.load(std::memory_order_relaxed);
    if (read == head.load(std::memory_order_acquire)) {
        return nullptr;
    }
    return &queue[read % QUEUE_SIZE];
}

void pop()
{
    tail.store(tail.load(std::memory_order_relaxed) + 1, std::memory_order_release);
}

}  // namespace processing
