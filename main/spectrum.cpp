#include "spectrum.hpp"

#include <atomic>
#include <cmath>
#include <numbers>

#include "dsps_fft2r.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "processing.hpp"

// Welch amplitude spectrum per averaging period of whole 1 s windows. Segments of fft_size
// samples with a periodic Hann window advance by fft_hop. A segment belongs to the period
// (F, F + P] that contains its last sample. Power is averaged over the segments, then
// amplitude = sqrt(mean |X|^2) / sum(hann), doubled for all bins except DC and Nyquist.
namespace processing {
namespace {

const char *const TAG = "spectrum";

// Extra room lets new samples arrive while a finished segment is still transformed.
constexpr size_t RING = fft_size + 256;
constexpr size_t AXES = 3;
// One axis is transformed per input block, so a segment takes AXES blocks of 24 outputs.
static_assert(RING - fft_size >= AXES * 24 * 2);
// Interval and configuration number share one word, so readers get a consistent pair.
constexpr uint32_t INTERVAL_BITS = 12;
static_assert(max_spectrum_interval_s < (1U << INTERVAL_BITS));

// Large buffers live in PSRAM. Only the FFT work buffer stays internal for speed.
EXT_RAM_BSS_ATTR std::array<std::array<float, RING>, AXES> ring;
size_t ring_pos;
alignas(16) std::array<float, 2 * fft_size> work;
EXT_RAM_BSS_ATTR std::array<float, fft_size> hann;
float hann_sum;
bool fft_ok;
EXT_RAM_BSS_ATTR std::array<std::array<float, spectrum_bins>, AXES> power;

size_t segment_start;
size_t next_axis = AXES;  // AXES = no segment pending
uint16_t segments;
bool finish_pending;
uint64_t period_first;
uint64_t period_end;
uint64_t closing_first;
uint32_t closing_samples;
uint64_t closing_done_us;
bool session_enabled;
uint32_t active_interval;
uint32_t dropped;

std::atomic<uint32_t> requested{default_spectrum_interval_s};
std::atomic<uint32_t> config_word{0};

EXT_RAM_BSS_ATTR Spectrum slot;
std::atomic<bool> slot_full{false};
portMUX_TYPE summary_lock = portMUX_INITIALIZER_UNLOCKED;
SpectrumSummary summary;
bool has_summary;

void publish_config(uint32_t interval)
{
    const uint32_t number = (config_word.load(std::memory_order_relaxed) >> INTERVAL_BITS) + 1;
    config_word.store((number << INTERVAL_BITS) | interval, std::memory_order_release);
}

void clear_period()
{
    for (auto &axis : power) {
        axis.fill(0.0f);
    }
    segments = 0;
    next_axis = AXES;
    finish_pending = false;
}

void start_period(uint64_t first)
{
    period_first = first;
    period_end = first + static_cast<uint64_t>(active_interval) * window_samples;
}

void transform(size_t axis)
{
    const auto &source = ring[axis];
    size_t pos = segment_start;
    for (size_t i = 0; i < fft_size; ++i) {
        work[2 * i] = source[pos] * hann[i];
        work[2 * i + 1] = 0.0f;
        pos = pos + 1 == RING ? 0 : pos + 1;
    }
    dsps_fft2r_fc32(work.data(), fft_size);
    dsps_bit_rev_fc32(work.data(), fft_size);
    auto &sum = power[axis];
    for (size_t bin = 0; bin < spectrum_bins; ++bin) {
        const float re = work[2 * bin];
        const float im = work[2 * bin + 1];
        sum[bin] += re * re + im * im;
    }
}

void finish()
{
    finish_pending = false;
    if (segments == 0) {
        return;
    }
    const float scale = 1.0f / hann_sum;
    const float inverse_segments = 1.0f / segments;
    auto amplitude = [&](size_t axis, size_t bin) {
        const float edge = (bin == 0 || bin == spectrum_bins - 1) ? 1.0f : 2.0f;
        return std::sqrt(power[axis][bin] * inverse_segments) * scale * edge;
    };

    const bool deliver = !slot_full.load(std::memory_order_acquire);
    if (!deliver) {
        ++dropped;
    }
    SpectrumSummary peaks{};
    peaks.first_index = closing_first;
    peaks.period_samples = closing_samples;
    peaks.segments = segments;
    peaks.dropped = dropped;
    for (size_t axis = 0; axis < AXES; ++axis) {
        size_t best = 2;
        for (size_t bin = 3; bin < spectrum_bins; ++bin) {
            if (power[axis][bin] > power[axis][best]) {
                best = bin;
            }
        }
        peaks.peak_hz[axis] = static_cast<float>(best) * output_rate_hz / fft_size;
        peaks.peak_amplitude[axis] = amplitude(axis, best);
        if (deliver) {
            for (size_t bin = 0; bin < spectrum_bins; ++bin) {
                slot.amplitude[axis][bin] = amplitude(axis, bin);
            }
        }
    }
    if (deliver) {
        slot.first_index = closing_first;
        slot.done_us = closing_done_us;
        slot.period_samples = closing_samples;
        slot.segments = segments;
        slot.dropped = dropped;
        slot_full.store(true, std::memory_order_release);
    }
    portENTER_CRITICAL(&summary_lock);
    summary = peaks;
    has_summary = true;
    portEXIT_CRITICAL(&summary_lock);
    for (auto &axis : power) {
        axis.fill(0.0f);
    }
    segments = 0;
}

}  // namespace

namespace welch {

void reset(bool enabled)
{
    static bool initialised = false;
    session_enabled = enabled;
    if (session_enabled && !initialised) {
        initialised = true;
        const esp_err_t init = dsps_fft2r_init_fc32(nullptr, fft_size);
        fft_ok = init == ESP_OK;
        if (!fft_ok) {
            ESP_LOGE(TAG, "FFT setup failed: 0x%X", static_cast<unsigned>(init));
        }
        hann_sum = 0.0f;
        for (size_t i = 0; i < fft_size; ++i) {
            // Periodic Hann, as scipy.signal.get_window("hann", N).
            const double phase = 2.0 * std::numbers::pi * static_cast<double>(i) / fft_size;
            hann[i] = static_cast<float>(0.5 - 0.5 * std::cos(phase));
            hann_sum += hann[i];
        }
    }
    ring_pos = 0;
    dropped = 0;
    clear_period();
    const uint32_t interval =
        session_enabled && fft_ok ? requested.load(std::memory_order_relaxed) : 0;
    if (interval != active_interval || config_word.load(std::memory_order_relaxed) == 0) {
        active_interval = interval;
        publish_config(interval);
    }
    start_period(0);
    portENTER_CRITICAL(&summary_lock);
    has_summary = false;
    portEXIT_CRITICAL(&summary_lock);
}

void push(const std::array<float, 3> &value, uint64_t outputs)
{
    if (!session_enabled) {
        return;
    }
    for (size_t axis = 0; axis < AXES; ++axis) {
        ring[axis][ring_pos] = value[axis];
    }
    ring_pos = ring_pos + 1 == RING ? 0 : ring_pos + 1;
    if (active_interval == 0 || outputs < fft_size || (outputs - fft_size) % fft_hop != 0) {
        return;
    }
    if (next_axis < AXES) {
        // The previous segment is still pending. Cannot happen with fft_hop >> AXES blocks.
        return;
    }
    segment_start = (ring_pos + RING - fft_size) % RING;
    next_axis = 0;
}

void step()
{
    if (next_axis >= AXES) {
        return;
    }
    transform(next_axis);
    if (++next_axis == AXES) {
        ++segments;
        if (finish_pending) {
            finish();
        }
    }
}

void window_end(uint64_t outputs, uint64_t done_us)
{
    if (!session_enabled) {
        return;
    }
    const uint32_t interval = fft_ok ? requested.load(std::memory_order_relaxed) : 0;
    if (interval != active_interval) {
        active_interval = interval;
        clear_period();
        start_period(outputs);
        publish_config(interval);
        return;
    }
    if (active_interval == 0 || outputs != period_end) {
        return;
    }
    closing_first = period_first;
    closing_samples = static_cast<uint32_t>(period_end - period_first);
    closing_done_us = done_us;
    start_period(outputs);
    if (next_axis < AXES) {
        finish_pending = true;
    } else {
        finish();
    }
}

}  // namespace welch

Config active_config()
{
    const uint32_t word = config_word.load(std::memory_order_acquire);
    return {word >> INTERVAL_BITS, word & ((1U << INTERVAL_BITS) - 1)};
}

uint32_t requested_spectrum_interval()
{
    return requested.load(std::memory_order_relaxed);
}

bool set_spectrum_interval(uint32_t seconds)
{
    if (seconds > max_spectrum_interval_s) {
        return false;
    }
    requested.store(seconds, std::memory_order_relaxed);
    return true;
}

bool latest(SpectrumSummary &out)
{
    portENTER_CRITICAL(&summary_lock);
    const bool valid = has_summary;
    out = summary;
    portEXIT_CRITICAL(&summary_lock);
    return valid;
}

const Spectrum *spectrum_front()
{
    return slot_full.load(std::memory_order_acquire) ? &slot : nullptr;
}

void spectrum_pop()
{
    slot_full.store(false, std::memory_order_release);
}

}  // namespace processing
