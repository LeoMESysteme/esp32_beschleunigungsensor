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
#include "resampler_taps.hpp"
#include "sdkconfig.h"
#include "setup_changes.hpp"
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

// ESP-DSP's dsps_dotprod_f32 uses the S3 SIMD path only for 16-byte aligned inputs and a length
// divisible by 4. The history start moves by one sample per input, so every phase is stored four
// times, shifted by 0 to 3 samples and padded with zeros. The dot product then always starts at
// the aligned history index pos - pos % 4.
constexpr size_t ALIGN = 4;
constexpr size_t PADDED = (PER_PHASE + ALIGN - 1 + ALIGN - 1) / ALIGN * ALIGN;
using AlignedTaps = std::array<std::array<std::array<float, PADDED>, ALIGN>, interp>;

constexpr AlignedTaps make_aligned()
{
    AlignedTaps aligned{};
    for (size_t phase = 0; phase < interp; ++phase) {
        for (size_t shift = 0; shift < ALIGN; ++shift) {
            for (size_t tap = 0; tap < PER_PHASE; ++tap) {
                aligned[phase][shift][shift + tap] = phases[phase][tap];
            }
        }
    }
    return aligned;
}

// Internal RAM instead of flash: about 6.7 KB, read 80 000 times per second.
alignas(16) AlignedTaps aligned_taps = make_aligned();

// The doubled ring needs PADDED floats from the last aligned start, and each row must stay
// 16-byte aligned.
constexpr size_t HISTORY = (2 * PER_PHASE + PADDED + ALIGN - 1) / ALIGN * ALIGN;
static_assert((PER_PHASE - 1) / ALIGN * ALIGN + PADDED <= HISTORY);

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
alignas(16) std::array<std::array<float, HISTORY>, 3> history;
size_t pos;
uint64_t inputs;
uint64_t outputs;
uint32_t in_window;
uint32_t busy_us;
uint32_t dropped;
std::array<uint32_t, parts> part_cycles;
std::atomic<bool> requested_dsp{true};
bool use_dsp = true;
// Sensor gain of the session, set by reset() before the capture runs.
float scale = 0.061e-3f * 9.80665f;
std::array<Accumulator, 3> accumulators;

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
    constexpr uint32_t cycles_per_us = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ;
    for (size_t part = 0; part < parts; ++part) {
        window.part_us[part] = part_cycles[part] / cycles_per_us;
    }
    part_cycles = {};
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
    uint32_t start = esp_cpu_get_cycle_count();
    const size_t phase = outputs * decim % interp;
    std::array<float, 3> output;
    if (use_dsp) {
        const size_t shift = pos % ALIGN;
        const float *taps = aligned_taps[phase][shift].data();
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            float sum = 0.0f;
            dsps_dotprod_f32(taps, history[axis].data() + pos - shift, &sum, PADDED);
            output[axis] = sum * scale;
        }
    } else {
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            output[axis] = dot(phases[phase], history[axis].data() + pos) * scale;
        }
    }
    count(Part::resampler, start);
    for (size_t axis = 0; axis < xyz.size(); ++axis) {
        if (in_window == 0) {
            accumulators[axis].begin(output[axis]);
        }
        accumulators[axis].add(output[axis]);
    }
    ++outputs;
    count(Part::statistics, start);
    welch::push(output, outputs);
    count(Part::spectrum, start);
    monitor::push(output, outputs);
    count(Part::monitor, start);
    if (++in_window == window_samples) {
        in_window = 0;
        finish_window(outputs - window_samples);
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
    pos = 0;
    inputs = 0;
    outputs = 0;
    in_window = 0;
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
    uint32_t start = esp_cpu_get_cycle_count();
    for (auto &accumulator : accumulators) {
        accumulator.flush();
    }
    count(Part::statistics, start);
    welch::step();
    count(Part::spectrum, start);
    monitor::end_block(outputs, static_cast<uint64_t>(esp_timer_get_time()));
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
