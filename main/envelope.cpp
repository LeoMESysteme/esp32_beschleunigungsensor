#include "envelope.hpp"

#include <algorithm>
#include <cmath>
#include <complex>
#include <limits>
#include <numbers>

namespace envelope {
namespace {

constexpr float min_line_hz = 10;
constexpr float max_line_hz = 350;
constexpr float tracking_hz = 1.5F;
constexpr uint16_t persistent_windows = 3;

uint16_t continued(const Peak &peak, const Peak &last)
{
    if (last.windows == 0 || std::abs(peak.hz - last.hz) > tracking_hz) {
        return 1;
    }
    return last.windows < std::numeric_limits<uint16_t>::max() ? last.windows + 1 : last.windows;
}

bool valid_narrow_band(const NarrowBand &band)
{
    if (band.low_hz == 0 && band.high_hz == 0) {
        return band.min_rms == 0;
    }
    return band.low_hz >= min_line_hz && band.high_hz <= max_line_hz &&
           band.high_hz - band.low_hz >= 1 && band.min_rms >= 0 && std::isfinite(band.min_rms);
}

}  // namespace

float Analyzer::Biquad::step(float value)
{
    const float out = b0 * value + z1;
    z1 = b1 * value - a1 * out + z2;
    z2 = b2 * value - a2 * out;
    return out;
}

bool Analyzer::configure(const Config &config)
{
    if (!(config.carrier_low_hz >= 100 && config.carrier_high_hz <= 4500 &&
          config.carrier_high_hz - config.carrier_low_hz >= 100 && config.min_peak_rms > 0 &&
          std::isfinite(config.min_peak_rms) && config.repetitions_per_shaft_turn >= 0 &&
          std::isfinite(config.repetitions_per_shaft_turn) &&
          (config.repetitions_per_shaft_turn == 0 || config.repetitions_per_shaft_turn >= 1) &&
          std::all_of(config.narrow.begin(), config.narrow.end(), valid_narrow_band))) {
        return false;
    }
    config_ = config;

    // Transform one pole of the second-order analog Butterworth prototype into two
    // band-pass poles. Each digital biquad pairs one pole with its conjugate and
    // places zeros at DC and Nyquist. Normalize each section at the prewarped center.
    constexpr double pi = std::numbers::pi;
    const double low = std::tan(pi * config.carrier_low_hz / input_rate);
    const double high = std::tan(pi * config.carrier_high_hz / input_rate);
    const auto half = std::polar((high - low) / 2, 3 * pi / 4);
    const auto root = std::sqrt(half * half - low * high);
    const auto delay = std::polar(1.0, -2 * std::atan(std::sqrt(low * high)));
    const std::array poles{half + root, half - root};
    for (size_t i = 0; i < carrier_.size(); ++i) {
        const auto pole = (1.0 + poles[i]) / (1.0 - poles[i]);
        const float a1 = static_cast<float>(-2 * pole.real());
        const float a2 = static_cast<float>(std::norm(pole));
        const float gain =
            static_cast<float>(std::abs(1.0 + double(a1) * delay + double(a2) * delay * delay) /
                               std::abs(1.0 - delay * delay));
        carrier_[i] = {gain, 0, -gain, a1, a2};
    }

    // Eighth-order Butterworth at 400 Hz. Use ascending Q to limit internal peaks.
    const double k = std::tan(pi * 400 / input_rate);
    for (size_t i = 0; i < lowpass_.size(); ++i) {
        const double damping = 2 * std::cos((2 * i + 1) * pi / 16);
        const double den = 1 + damping * k + k * k;
        const float b = static_cast<float>(k * k / den);
        lowpass_[i] = {b, 2 * b, b, static_cast<float>(2 * (k * k - 1) / den),
                       static_cast<float>((1 - damping * k + k * k) / den)};
    }

    for (size_t i = 0; i < window_size; ++i) {
        hann_[i] = static_cast<float>(0.5 - 0.5 * std::cos(2 * pi * i / window_size));
    }
    for (size_t i = 0; i < fft_size / 2; ++i) {
        const double angle = -2 * pi * i / fft_size;
        twiddle_real_[i] = static_cast<float>(std::cos(angle));
        twiddle_imag_[i] = static_cast<float>(std::sin(angle));
    }
    configured_ = true;
    reset();
    return true;
}

void Analyzer::reset()
{
    for (auto &section : carrier_) {
        section.z1 = section.z2 = 0;
    }
    for (auto &section : lowpass_) {
        section.z1 = section.z2 = 0;
    }
    previous_ = {};
    previous_narrow_ = {};
    settle_left_ = settle_samples;
    used_ = phase_ = 0;
    started_ = false;
}

void Analyzer::push(uint64_t first_sample, std::span<const float> samples, Receiver receiver,
                    void *context)
{
    if (!configured_ || samples.empty()) {
        return;
    }
    if (started_ && next_sample_ != first_sample) {
        reset();
    }
    uint64_t index = first_sample;
    for (float sample : samples) {
        ++index;
        if (!std::isfinite(sample)) {
            reset();
            continue;
        }
        if (!started_) {
            offset_ = sample;
            started_ = true;
        }
        float value = sample - offset_;
        for (auto &section : carrier_) {
            value = section.step(value);
        }
        value = std::abs(value);
        for (auto &section : lowpass_) {
            value = section.step(value);
        }
        if (settle_left_ != 0) {
            --settle_left_;
            continue;
        }
        if (phase_ == 0) {
            real_[used_++] = value;
        }
        if (++phase_ == decimation) {
            phase_ = 0;
            if (used_ == window_size) {
                Window result{};
                result.first_sample = index - input_rate;
                result.end_sample = index;
                analyze(result);
                used_ = 0;
                if (receiver) {
                    receiver(result, context);
                }
            }
        }
    }
    next_sample_ = index;
}

void Analyzer::transform()
{
    float sum = 0;
    for (size_t i = 0; i < window_size; ++i) {
        sum += real_[i];
    }
    const float mean = sum / window_size;
    for (size_t i = 0; i < window_size; ++i) {
        real_[i] = (real_[i] - mean) * hann_[i];
    }
    std::fill(real_.begin() + window_size, real_.end(), 0);
    imag_.fill(0);

    for (size_t i = 1, reversed = 0; i < fft_size; ++i) {
        size_t bit = fft_size / 2;
        for (; (reversed & bit) != 0; bit /= 2) {
            reversed ^= bit;
        }
        reversed ^= bit;
        if (i < reversed) {
            std::swap(real_[i], real_[reversed]);
        }
    }

    for (size_t width = 2; width <= fft_size; width *= 2) {
        const size_t half = width / 2;
        for (size_t base = 0; base < fft_size; base += width) {
            for (size_t j = 0; j < half; ++j) {
                const size_t twiddle = j * (fft_size / width);
                const size_t left = base + j;
                const size_t right = left + half;
                const float re =
                    real_[right] * twiddle_real_[twiddle] - imag_[right] * twiddle_imag_[twiddle];
                const float im =
                    real_[right] * twiddle_imag_[twiddle] + imag_[right] * twiddle_real_[twiddle];
                real_[right] = real_[left] - re;
                imag_[right] = imag_[left] - im;
                real_[left] += re;
                imag_[left] += im;
            }
        }
    }
    constexpr float scale = 16.0F / (3 * window_size * fft_size);
    for (size_t i = 1; i < fft_size / 2; ++i) {
        real_[i] = scale * (real_[i] * real_[i] + imag_[i] * imag_[i]);
    }
    real_[0] *= scale * 0.5F * real_[0];
}

Peak Analyzer::line_at(size_t bin) const
{
    const float power = real_[bin];
    if (power <= real_[bin - 1] || power < real_[bin + 1]) {
        return {};
    }
    float surrounding = 0;
    size_t neighbors = 0;
    const size_t first = bin > 12 ? bin - 12 : 1;
    for (size_t i = first; i <= bin + 12; ++i) {
        if (i + 4 < bin || i > bin + 4) {
            surrounding += real_[i];
            ++neighbors;
        } else if (real_[i] > power) {
            return {};
        }
    }
    if (power * neighbors <= 4 * surrounding) {
        return {};
    }
    // Parabolic interpolation of the neighboring powers. The integrated peak strength
    // includes five bins to cover the Hann lobe on either side of a bin boundary.
    const float left = real_[bin - 1];
    const float right = real_[bin + 1];
    const float shift = 0.5F * (left - right) / (left - 2 * power + right);
    float sum = 0;
    for (size_t i = bin - 2; i <= bin + 2; ++i) {
        sum += real_[i];
    }
    return {(bin + shift) * window_size / fft_size, std::sqrt(sum), 1};
}

void Analyzer::analyze(Window &result)
{
    transform();
    std::array<float, narrow_bands> band_power{};
    for (size_t bin = min_line_hz * fft_size / window_size;
         bin <= max_line_hz * fft_size / window_size + 1; ++bin) {
        const float bin_hz = static_cast<float>(bin * window_size) / fft_size;
        const Peak peak = line_at(bin);
        for (size_t i = 0; i < narrow_bands; ++i) {
            const auto &band = config_.narrow[i];
            if (bin_hz >= band.low_hz && bin_hz < band.high_hz) {
                band_power[i] += real_[bin];
            }
            if (peak.hz >= band.low_hz && peak.hz < band.high_hz &&
                peak.rms > result.narrow[i].peak.rms) {
                result.narrow[i].peak = peak;
            }
        }
        if (peak.hz < min_line_hz || peak.hz > max_line_hz || peak.rms < config_.min_peak_rms) {
            continue;
        }
        // Keep only the strongest broad-search peaks, in descending RMS order.
        auto end = result.peaks.begin() + result.peak_count;
        auto at = std::find_if(result.peaks.begin(), end,
                               [&peak](const Peak &other) { return peak.rms > other.rms; });
        if (at == result.peaks.end()) {
            continue;
        }
        if (end == result.peaks.end()) {
            --end;
        } else {
            ++result.peak_count;
        }
        std::move_backward(at, end, end + 1);
        *at = peak;
    }
    for (size_t i = 0; i < result.peak_count; ++i) {
        auto &current = result.peaks[i];
        for (const auto &past : previous_) {
            current.windows = std::max(current.windows, continued(current, past));
        }
    }
    previous_ = result.peaks;
    for (size_t i = 0; i < narrow_bands; ++i) {
        auto &band = result.narrow[i];
        band.rms = std::sqrt(band_power[i]);
        if (band.rms < config_.narrow[i].min_rms) {
            band.peak = {};
        }
        if (band.peak.windows) {
            band.peak.windows = continued(band.peak, previous_narrow_[i]);
        }
        previous_narrow_[i] = band.peak;
    }
    estimate_rates(result, config_.repetitions_per_shaft_turn);
}

void Analyzer::estimate_rates(Window &result, float repetitions_per_shaft_turn)
{
    std::array<float, max_peaks> persistent{};
    size_t count = 0;
    for (size_t i = 0; i < result.peak_count; ++i) {
        if (result.peaks[i].windows >= persistent_windows) {
            persistent[count++] = result.peaks[i].hz;
        }
    }
    if (count == 0) {
        return;
    }
    if (count == 1) {
        result.evidence = Evidence::single_line;
        result.estimated_repetition_hz = persistent[0];
        return;
    }

    const auto end = persistent.begin() + count;
    std::iter_swap(persistent.begin(), std::min_element(persistent.begin(), end));
    const float lowest = persistent[0];
    result.peak_spacing_hz = *std::min_element(persistent.begin() + 1, end) - lowest;
    for (size_t i = 1; i < count; ++i) {
        const float order = std::round(persistent[i] / lowest);
        if (order < 2 || order > 5 || std::abs(persistent[i] - order * lowest) > tracking_hz) {
            result.evidence = Evidence::ambiguous;
            return;
        }
    }
    result.evidence = Evidence::harmonic_series;
    result.harmonic_count = count - 1;
    result.estimated_repetition_hz = lowest;
    if (repetitions_per_shaft_turn > 0) {
        result.estimated_shaft_rpm = 60 * lowest / repetitions_per_shaft_turn;
    }
}

}  // namespace envelope
