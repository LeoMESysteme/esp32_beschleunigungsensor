#include "spectrum.hpp"

#include <atomic>
#include <cmath>
#include <numbers>

#include "band_values.hpp"
#include "dsps_fft2r.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "processing.hpp"
#include "sdkconfig.h"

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
EXT_RAM_BSS_ATTR std::array<bands::PowerSums, AXES> power;

#ifdef CONFIG_XYZ_SHADOW_BANDS
constexpr bool shadow_enabled = true;
#else
constexpr bool shadow_enabled = false;
#endif

// Independent one-second sums also give the strongest bin of the entire window,
// regardless of the interval at which the full spectrum is sent.
EXT_RAM_BSS_ATTR std::array<bands::PowerSums, AXES> band_power;
uint16_t band_segments;
bool band_finish_pending;
uint64_t band_first;
uint64_t band_done_us;
bands::Values band_slot;
std::atomic<bool> band_slot_full{false};

size_t segment_start;
size_t next_axis = AXES;  // AXES = no segment pending
bool segment_for_spectrum;
uint16_t segments;
bool finish_pending;
uint64_t period_first;
uint64_t period_end;
uint64_t closing_first;
uint32_t closing_samples;
uint64_t closing_done_us;
bool session_enabled;
bool spectrum_enabled;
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
    segment_for_spectrum = false;
    finish_pending = false;
}

void start_period(uint64_t first)
{
    period_first = first;
    period_end = first + static_cast<uint64_t>(active_interval) * window_samples;
}

void accumulate_power(bands::PowerSums &sum)
{
    for (size_t bin = 0; bin < spectrum_bins; ++bin) {
        const float re = work[2 * bin];
        const float im = work[2 * bin + 1];
        sum[bin] += re * re + im * im;
    }
}

float peak_amplitude(float power_sum, uint16_t bin, float inverse_segments, float scale)
{
    const float edge = (bin == 0 || bin == spectrum_bins - 1) ? 1.0f : 2.0f;
    return std::sqrt(power_sum * inverse_segments) * scale * edge;
}

void finish_bands()
{
    band_finish_pending = false;
    if (band_segments != 0 && !band_slot_full.load(std::memory_order_acquire)) {
        band_slot.first_index = band_first;
        band_slot.done_us = band_done_us;
        band_slot.segments = band_segments;
        const float scale = 1.0f / hann_sum;
        const float inverse_segments = 1.0f / band_segments;
        for (size_t axis = 0; axis < AXES; ++axis) {
            const auto &sum = band_power[axis];
            const uint16_t bin = bands::strongest_bin(sum);
            band_slot.rms[axis] = bands::rms(sum, band_segments);
            band_slot.peak_bin[axis] = bin;
            band_slot.peak_amplitude[axis] = peak_amplitude(sum[bin], bin, inverse_segments, scale);
        }
        band_slot_full.store(true, std::memory_order_release);
    }
    for (auto &axis : band_power) {
        axis.fill(0.0f);
    }
    band_segments = 0;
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
    if (!shadow_enabled || segment_for_spectrum) {
        accumulate_power(power[axis]);
    }
    if constexpr (shadow_enabled) {
        accumulate_power(band_power[axis]);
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
    auto amplitude = [&](size_t axis, uint16_t bin) {
        return peak_amplitude(power[axis][bin], bin, inverse_segments, scale);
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
        const uint16_t best = bands::strongest_bin(power[axis]);
        peaks.peak_hz[axis] = static_cast<float>(best) * output_rate_hz / fft_size;
        peaks.peak_amplitude[axis] = amplitude(axis, best);
        if (deliver) {
            for (uint16_t bin = 0; bin < spectrum_bins; ++bin) {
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

void reset(bool enable_spectrum)
{
    static bool initialised = false;
    spectrum_enabled = enable_spectrum;
    session_enabled = spectrum_enabled || shadow_enabled;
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
    next_axis = AXES;
    clear_period();
    if constexpr (shadow_enabled) {
        for (auto &axis : band_power) {
            axis.fill(0.0f);
        }
        band_segments = 0;
        band_finish_pending = false;
    }
    const uint32_t interval =
        enable_spectrum && fft_ok ? requested.load(std::memory_order_relaxed) : 0;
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
    if ((!shadow_enabled && active_interval == 0) || !fft_ok || outputs < fft_size ||
        (outputs - fft_size) % fft_hop != 0) {
        return;
    }
    if (next_axis < AXES) {
        // The previous segment is still pending. Cannot happen with fft_hop >> AXES blocks.
        return;
    }
    segment_start = (ring_pos + RING - fft_size) % RING;
    if constexpr (shadow_enabled) {
        segment_for_spectrum = active_interval != 0;
    }
    next_axis = 0;
}

void step()
{
    if (next_axis >= AXES) {
        return;
    }
    transform(next_axis);
    if (++next_axis == AXES) {
        if (!shadow_enabled || segment_for_spectrum) {
            ++segments;
            if (finish_pending) {
                finish();
            }
        }
        if constexpr (shadow_enabled) {
            ++band_segments;
            if (band_finish_pending) {
                finish_bands();
            }
        }
    }
}

void window_end(uint64_t outputs, uint64_t done_us)
{
    if (!session_enabled) {
        return;
    }
    if constexpr (shadow_enabled) {
        band_first = outputs - window_samples;
        band_done_us = done_us;
        if (next_axis < AXES) {
            band_finish_pending = true;
        } else {
            finish_bands();
        }
    }
    const uint32_t interval =
        spectrum_enabled && fft_ok ? requested.load(std::memory_order_relaxed) : 0;
    if (interval != active_interval) {
        active_interval = interval;
        clear_period();
        if constexpr (!shadow_enabled) {
            next_axis = AXES;
        }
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

void finish_session()
{
    if constexpr (shadow_enabled) {
        // A STOP can land in the few blocks between a window end and its last FFT.
        if (band_finish_pending) {
            segment_for_spectrum = false;
            while (next_axis < AXES) {
                step();
            }
        }
    }
}

}  // namespace welch

namespace bands {

const Values *front()
{
    return shadow_enabled && band_slot_full.load(std::memory_order_acquire) ? &band_slot : nullptr;
}

void pop()
{
    if constexpr (shadow_enabled) {
        band_slot_full.store(false, std::memory_order_release);
    }
}

}  // namespace bands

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
