#include "welch.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <utility>

namespace processing {

RealFft::RealFft(size_t n) : n_(n), twiddles_(n), reversed_(n / 2)
{
    for (size_t k = 0; k < n / 2; ++k) {
        const double phase = 2.0 * std::numbers::pi * static_cast<double>(k) / n;
        twiddles_[2 * k] = static_cast<float>(std::cos(phase));
        twiddles_[2 * k + 1] = static_cast<float>(-std::sin(phase));
    }
    size_t bits = 0;
    while ((size_t{1} << bits) < n / 2) {
        ++bits;
    }
    for (size_t i = 0; i < n / 2; ++i) {
        uint32_t r = 0;
        for (size_t bit = 0; bit < bits; ++bit) {
            r |= ((i >> bit) & 1U) << (bits - 1 - bit);
        }
        reversed_[i] = r;
    }
}

// Butterflies of the stages with lengths from `first` to `last` on `count` complex values.
void RealFft::stages(float *data, size_t count, size_t first, size_t last) const
{
    for (size_t length = first; length <= last; length *= 2) {
        const size_t half = length / 2;
        const size_t stride = n_ / length;
        for (size_t start = 0; start < count; start += length) {
            float *a = data + 2 * start;
            float *b = a + 2 * half;
            const float *w = twiddles_.data();
            for (size_t k = 0; k < half; ++k, a += 2, b += 2, w += 2 * stride) {
                const float tr = b[0] * w[0] - b[1] * w[1];
                const float ti = b[0] * w[1] + b[1] * w[0];
                b[0] = a[0] - tr;
                b[1] = a[1] - ti;
                a[0] += tr;
                a[1] += ti;
            }
        }
    }
}

void RealFft::transform(float *data) const
{
    // The even and odd points form n / 2 complex values.
    const size_t points = n_ / 2;
    for (size_t i = 0; i < points; ++i) {
        const size_t j = reversed_[i];
        if (j > i) {
            std::swap(data[2 * i], data[2 * j]);
            std::swap(data[2 * i + 1], data[2 * j + 1]);
        }
    }
    // The short stages run block by block, so that a block stays in the data cache of the
    // ESP32-S3 while the buffer itself lies in PSRAM.
    constexpr size_t BLOCK = 1024;  // complex values, 8 KB
    const size_t block = std::min(BLOCK, points);
    for (size_t start = 0; start < points; start += block) {
        stages(data + 2 * start, block, 2, block);
    }
    stages(data, points, 2 * block, points);
    // Separate the spectra of the even and odd points and join them.
    const float re0 = data[0];
    const float im0 = data[1];
    data[0] = re0 + im0;
    data[1] = 0.0f;
    data[n_] = re0 - im0;
    data[n_ + 1] = 0.0f;
    for (size_t k = 1; k <= points / 2; ++k) {
        float *low = data + 2 * k;
        float *high = data + 2 * (points - k);
        const float wr = twiddles_[2 * k];
        const float wi = twiddles_[2 * k + 1];
        const float even_re = 0.5f * (low[0] + high[0]);
        const float even_im = 0.5f * (low[1] - high[1]);
        const float odd_re = 0.5f * (low[1] + high[1]);
        const float odd_im = 0.5f * (high[0] - low[0]);
        const float re = odd_re * wr - odd_im * wi;
        const float im = odd_re * wi + odd_im * wr;
        low[0] = even_re + re;
        low[1] = even_im + im;
        high[0] = even_re - re;
        high[1] = im - even_im;
    }
}

WelchAccumulator::WelchAccumulator(size_t fft_size, size_t hop)
    : fft_(fft_size), hop_(hop), hann_(fft_size), work_(fft_size + 2)
{
    for (size_t i = 0; i < fft_size; ++i) {
        // Periodic Hann, as scipy.signal.get_window("hann", N).
        const double phase = 2.0 * std::numbers::pi * static_cast<double>(i) / fft_size;
        hann_[i] = static_cast<float>(0.5 - 0.5 * std::cos(phase));
        hann_sum_ += hann_[i];
        hann_square_sum_ += static_cast<double>(hann_[i]) * hann_[i];
    }
    for (auto &ring : ring_) {
        ring.assign(fft_size, 0.0f);
    }
    for (auto &power : power_) {
        power.assign(bins(), 0.0);
    }
}

void WelchAccumulator::reset()
{
    pos_ = 0;
    next_segment_ = 0;
    for (auto &ring : ring_) {
        ring.assign(ring.size(), 0.0f);
    }
    clear_sums();
}

void WelchAccumulator::clear_sums()
{
    for (auto &power : power_) {
        power.assign(power.size(), 0.0);
    }
    segments_ = 0;
}

void WelchAccumulator::push(const std::array<float, 3> &value, uint64_t count)
{
    const size_t n = fft_.size();
    for (size_t axis = 0; axis < ring_.size(); ++axis) {
        ring_[axis][pos_] = value[axis];
    }
    pos_ = pos_ + 1 == n ? 0 : pos_ + 1;
    if (next_segment_ == 0) {
        next_segment_ = count <= n ? n : n + (count - n + hop_ - 1) / hop_ * hop_;
    }
    if (count == next_segment_) {
        next_segment_ += hop_;
        transform_segment();
    }
}

void WelchAccumulator::transform_segment()
{
    const size_t n = fft_.size();
    for (size_t axis = 0; axis < ring_.size(); ++axis) {
        // pos_ is the oldest sample of the ring.
        size_t pos = pos_;
        for (size_t i = 0; i < n; ++i) {
            work_[i] = ring_[axis][pos] * hann_[i];
            pos = pos + 1 == n ? 0 : pos + 1;
        }
        fft_.transform(work_.data());
        auto &sum = power_[axis];
        for (size_t bin = 0; bin < sum.size(); ++bin) {
            const float re = work_[2 * bin];
            const float im = work_[2 * bin + 1];
            sum[bin] += re * re + im * im;
        }
    }
    ++segments_;
}

double WelchAccumulator::mean_power(size_t axis, size_t bin) const
{
    return segments_ == 0 ? 0.0 : power_[axis][bin] / segments_;
}

float WelchAccumulator::amplitude(size_t axis, size_t bin) const
{
    const double edge = (bin == 0 || bin == bins() - 1) ? 1.0 : 2.0;
    return static_cast<float>(std::sqrt(mean_power(axis, bin)) / hann_sum_ * edge);
}

double WelchAccumulator::mean_square(size_t axis, size_t first, size_t end) const
{
    const double n = static_cast<double>(fft_.size());
    double sum = 0.0;
    for (size_t bin = first; bin < end && bin < bins(); ++bin) {
        const double edge = (bin == 0 || bin == bins() - 1) ? 1.0 : 2.0;
        sum += edge * mean_power(axis, bin);
    }
    return sum / (n * hann_square_sum_);
}

double WelchAccumulator::velocity_mean_square(size_t axis, size_t first, size_t end,
                                              double rate_hz) const
{
    const double n = static_cast<double>(fft_.size());
    double sum = 0.0;
    for (size_t bin = first == 0 ? 1 : first; bin < end && bin < bins(); ++bin) {
        const double edge = bin == bins() - 1 ? 1.0 : 2.0;
        const double omega = 2.0 * std::numbers::pi * static_cast<double>(bin) * rate_hz / n;
        sum += edge * mean_power(axis, bin) / (omega * omega);
    }
    return sum / (n * hann_square_sum_);
}

size_t WelchAccumulator::strongest_bin(size_t axis) const
{
    const auto &power = power_[axis];
    size_t best = 2;
    for (size_t bin = 3; bin < power.size(); ++bin) {
        if (power[bin] > power[best]) {
            best = bin;
        }
    }
    return best;
}

size_t edge_bin(double hz, size_t fft_size, double rate_hz)
{
    return static_cast<size_t>(std::ceil(hz * static_cast<double>(fft_size) / rate_hz));
}

}  // namespace processing
