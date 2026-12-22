#include "processing.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <limits>

#include "dsps_dotprod.h"
#include "esp_cpu.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "monitor.hpp"
#include "sdkconfig.h"
#include "setup_changes.hpp"
#include "spectrum.hpp"

namespace processing {
namespace {

// ESP-DSP dot product for the resampler. It uses the S3 SIMD path, because the resampler
// passes 16-byte aligned taps and history and a length divisible by 4.
struct DspDot {
    float operator()(const float *taps, const float *samples, size_t count) const
    {
        float sum = 0.0f;
        dsps_dotprod_f32(taps, samples, &sum, static_cast<int>(count));
        return sum;
    }
};

constexpr size_t QUEUE_SIZE = 8;

Resampler resampler;
WindowAccumulator window_stats{window_samples};
uint32_t busy_us;
uint32_t dropped;
std::array<uint32_t, parts> part_cycles;
std::atomic<bool> requested_dsp{true};
bool use_dsp = true;
// Sensor gain of the session, set by reset() before the capture runs.
float scale = 0.061e-3f * 9.80665f;

std::array<WindowStats, QUEUE_SIZE> queue;
std::atomic<uint32_t> head{0};
std::atomic<uint32_t> tail{0};
portMUX_TYPE latest_lock = portMUX_INITIALIZER_UNLOCKED;
WindowStats latest_window;
bool has_latest;
uint64_t latest_done_us;

// Adds the cycles since start to one part of the processing time.
inline void count(Part part, uint32_t &start)
{
    const uint32_t now = esp_cpu_get_cycle_count();
    part_cycles[static_cast<size_t>(part)] += now - start;
    start = now;
}

void finish_window(uint64_t first_index, const std::array<AxisStats, 3> &axes)
{
    WindowStats window{};
    window.first_index = first_index;
    window.done_us = static_cast<uint64_t>(esp_timer_get_time());
    window.busy_us = busy_us;
    constexpr uint32_t cycles_per_us = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ;
    for (size_t part = 0; part < parts; ++part) {
        window.part_us[part] = part_cycles[part] / cycles_per_us;
    }
    part_cycles = {};
    window.axis = axes;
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
    uint32_t start = esp_cpu_get_cycle_count();
    std::array<float, 3> output;
    const bool produced =
        use_dsp ? resampler.push(xyz, output, DspDot{}) : resampler.push(xyz, output, PlainDot{});
    if (!produced) {
        return;
    }
    for (auto &value : output) {
        value *= scale;
    }
    count(Part::resampler, start);
    std::array<AxisStats, 3> axes;
    const bool complete = window_stats.add(output, axes);
    const uint64_t outputs = resampler.outputs();
    count(Part::statistics, start);
    welch::push(output, outputs);
    count(Part::spectrum, start);
    monitor::push(output, outputs);
    count(Part::monitor, start);
    if (complete) {
        finish_window(outputs - window_samples, axes);
        count(Part::statistics, start);
        // A waiting candidate of window settings reaches the spectrum and the monitor together.
        setup::window_boundary();
        welch::window_end(outputs, latest_done_us);
        count(Part::spectrum, start);
        monitor::window(latest_window, outputs);
        count(Part::monitor, start);
    }
}

}  // namespace

void reset(bool enable_spectrum, float m_s2_per_count)
{
    scale = m_s2_per_count;
    resampler.reset();
    window_stats.reset();
    busy_us = 0;
    dropped = 0;
    part_cycles = {};
    use_dsp = requested_dsp.load(std::memory_order_relaxed);
    portENTER_CRITICAL(&latest_lock);
    has_latest = false;
    portEXIT_CRITICAL(&latest_lock);
    welch::reset(enable_spectrum);
    monitor::reset_session(static_cast<uint64_t>(esp_timer_get_time()));
}

float m_s2_per_count()
{
    return scale;
}

void finish_session()
{
    welch::finish_session();
    monitor::session_end(resampler.outputs(), static_cast<uint64_t>(esp_timer_get_time()));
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
    uint32_t start = esp_cpu_get_cycle_count();
    window_stats.flush();
    count(Part::statistics, start);
    welch::step();
    count(Part::spectrum, start);
    monitor::end_block(resampler.outputs(), static_cast<uint64_t>(esp_timer_get_time()));
    count(Part::monitor, start);
    busy_us += static_cast<uint32_t>(esp_timer_get_time() - start_us);
}

void set_resampler_dsp(bool dsp)
{
    requested_dsp.store(dsp, std::memory_order_relaxed);
}

bool resampler_dsp()
{
    return requested_dsp.load(std::memory_order_relaxed);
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
