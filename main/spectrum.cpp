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
#include "real_fft.hpp"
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
// The FIFO of the sensor fills while a block is processed, so the long steps never share one: a
// block transforms one axis, or closes one axis of a finished period, or completes a window. A
// segment that ends with a window waits for that block and the closing. Each block has at most
// 25 outputs.
static_assert(RING - fft_size >= (1 + AXES + AXES + 1) * 25);
// Interval and configuration number share one word, so readers get a consistent pair.
constexpr uint32_t INTERVAL_BITS = 12;
static_assert(max_spectrum_interval_s < (1U << INTERVAL_BITS));

// Large buffers live in PSRAM. Only the FFT work buffer stays internal for speed.
EXT_RAM_BSS_ATTR std::array<std::array<float, RING>, AXES> ring;
size_t ring_pos;
// fft_size real values as fft_points complex ones, see real_fft.hpp.
constexpr size_t fft_points = fft_size / 2;
alignas(16) std::array<float, 2 * fft_points> work;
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
uint16_t closing_segments;
size_t closing_axis = AXES;  // AXES = no period to close
bool closing_deliver;
SpectrumSummary closing_peaks;
bool window_in_block;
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
    closing_axis = AXES;
}

void start_period(uint64_t first)
{
    period_first = first;
    period_end = first + static_cast<uint64_t>(active_interval) * window_samples;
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
        work[i] = source[pos] * hann[i];
        pos = pos + 1 == RING ? 0 : pos + 1;
    }
    dsps_fft2r_fc32(work.data(), fft_points);
    dsps_bit_rev_fc32(work.data(), fft_points);
    if constexpr (shadow_enabled) {
        auto &band = band_power[axis];
        if (segment_for_spectrum) {
            auto &sum = power[axis];
            real_fft::for_each_power(work, hann, [&](size_t bin, float value) {
                sum[bin] += value;
                band[bin] += value;
            });
        } else {
            real_fft::for_each_power(work, hann,
                                     [&](size_t bin, float value) { band[bin] += value; });
        }
    } else {
        auto &sum = power[axis];
        real_fft::for_each_power(work, hann, [&](size_t bin, float value) { sum[bin] += value; });
    }
}

// Begins to close a period. close_axis() does the work, one axis per block.
void begin_closing()
{
    finish_pending = false;
    if (segments == 0) {
        return;
    }
    closing_segments = segments;
    segments = 0;
    closing_deliver = !slot_full.load(std::memory_order_acquire);
    if (!closing_deliver) {
        ++dropped;
    }
    closing_peaks = {};
    closing_peaks.first_index = closing_first;
    closing_peaks.period_samples = closing_samples;
    closing_peaks.segments = closing_segments;
    closing_peaks.dropped = dropped;
    closing_axis = 0;
}

void close_axis(size_t axis)
{
    const float scale = 1.0f / hann_sum;
    const float inverse_segments = 1.0f / closing_segments;
    auto &sum = power[axis];
    const uint16_t best = bands::strongest_bin(sum);
    closing_peaks.peak_hz[axis] = static_cast<float>(best) * output_rate_hz / fft_size;
    closing_peaks.peak_amplitude[axis] = peak_amplitude(sum[best], best, inverse_segments, scale);
    if (closing_deliver) {
        for (uint16_t bin = 0; bin < spectrum_bins; ++bin) {
            slot.amplitude[axis][bin] = peak_amplitude(sum[bin], bin, inverse_segments, scale);
        }
    }
    // Clear before the first segment of the next period is added.
    sum.fill(0.0f);
}

void publish_spectrum()
{
    if (closing_deliver) {
        slot.first_index = closing_first;
        slot.done_us = closing_done_us;
        slot.period_samples = closing_samples;
        slot.segments = closing_segments;
        slot.dropped = closing_peaks.dropped;
        slot_full.store(true, std::memory_order_release);
    }
    portENTER_CRITICAL(&summary_lock);
    summary = closing_peaks;
    has_summary = true;
    portEXIT_CRITICAL(&summary_lock);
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
        const esp_err_t init = dsps_fft2r_init_fc32(nullptr, fft_points);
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
    window_in_block = false;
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
    if (window_in_block) {
        window_in_block = false;
        return;
    }
    if (closing_axis < AXES) {
        close_axis(closing_axis);
        if (++closing_axis == AXES) {
            publish_spectrum();
        }
        return;
    }
    if (next_axis >= AXES) {
        return;
    }
    transform(next_axis);
    if (++next_axis == AXES) {
        if (!shadow_enabled || segment_for_spectrum) {
            ++segments;
            if (finish_pending) {
                begin_closing();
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
    window_in_block = true;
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
        begin_closing();
    }
}

void finish_session()
{
    // A STOP can land in the few blocks between a window end and the end of its spectrum.
    window_in_block = false;
    while (closing_axis < AXES || ((finish_pending || band_finish_pending) && next_axis < AXES)) {
        step();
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
