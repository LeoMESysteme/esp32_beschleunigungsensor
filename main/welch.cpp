#include "welch.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <numbers>

namespace processing {

namespace {

struct Complex {
    float re;
    float im;
};
inline Complex operator+(Complex a, Complex b)
{
    return {a.re + b.re, a.im + b.im};
}
inline Complex operator-(Complex a, Complex b)
{
    return {a.re - b.re, a.im - b.im};
}
inline Complex times_minus_i(Complex a)
{
    return {a.im, -a.re};
}
inline Complex multiply(const float *a, const float *w)
{
    return {a[0] * w[0] - a[1] * w[1], a[0] * w[1] + a[1] * w[0]};
}
inline void store(float *to, Complex value)
{
    to[0] = value.re;
    to[1] = value.im;
}

void twiddle(float *to, double turn)
{
    const double phase = 2.0 * std::numbers::pi * turn;
    to[0] = static_cast<float>(std::cos(phase));
    to[1] = static_cast<float>(-std::sin(phase));
}

// In-place transform of four values.
inline void dft4(Complex &a, Complex &b, Complex &c, Complex &d)
{
    const Complex even = a + c;
    const Complex even_odd = a - c;
    const Complex odd = b + d;
    const Complex odd_odd = times_minus_i(b - d);
    a = even + odd;
    b = even_odd + odd_odd;
    c = even - odd;
    d = even_odd - odd_odd;
}

}  // namespace

FftBlock::FftBlock()
{
    for (size_t k = 0; k < max_points / 2; ++k) {
        twiddle(&twiddles_[2 * k], static_cast<double>(k) / max_points);
    }
    for (size_t i = 0; i < max_points; ++i) {
        uint32_t reversed = 0;
        for (size_t bit = 1; bit < max_points; bit *= 2) {
            reversed = 2 * reversed + ((i & bit) != 0 ? 1 : 0);
        }
        reversed_[i] = static_cast<uint16_t>(reversed);
    }
}

void FftBlock::run(size_t points)
{
    float *const data = data_.data();
    size_t length = 2;
    if (points >= 4) {
        // The first two stages need no multiplication.
        for (float *p = data; p < data + 2 * points; p += 8) {
            const Complex a{p[0], p[1]};
            const Complex b{p[2], p[3]};
            const Complex c{p[4], p[5]};
            const Complex d{p[6], p[7]};
            const Complex ab = a + b;
            const Complex a_b = a - b;
            const Complex cd = c + d;
            const Complex c_d = times_minus_i(c - d);
            store(p, ab + cd);
            store(p + 2, a_b + c_d);
            store(p + 4, ab - cd);
            store(p + 6, a_b - c_d);
        }
        length = 8;
    }
    for (; length <= points; length *= 2) {
        const size_t half = length / 2;
        const size_t step = 2 * (max_points / length);
        for (float *start = data; start < data + 2 * points; start += 2 * length) {
            float *a = start;
            float *b = start + 2 * half;
            const float *w = twiddles_.data();
            for (size_t k = 0; k < half; ++k, a += 2, b += 2, w += step) {
                const Complex first{a[0], a[1]};
                const Complex second = multiply(b, w);
                store(a, first + second);
                store(b, first - second);
            }
        }
    }
}

RealFft::RealFft(size_t n, FftBlock &block)
    : n_(n),
      points_(std::min(n / 2, FftBlock::max_points)),
      parts_(n / 2 / points_),
      block_(&block),
      join_(2 * points_ * (parts_ - 1)),
      split_(n / 2 + 2)
{
    assert(n >= 4 && n <= max_size && (n & (n - 1)) == 0);
    float *to = join_.data();
    for (size_t k = 0; k < points_; ++k) {
        for (size_t part = 1; part < parts_; ++part, to += 2) {
            twiddle(to, static_cast<double>(k * part) / (n / 2));
        }
    }
    for (size_t k = 0; k <= n / 4; ++k) {
        twiddle(&split_[2 * k], static_cast<double>(k) / n);
    }
}

// Block r holds the transform of the complex values r, r + Parts, r + 2 Parts and so on.
template <size_t Parts>
void RealFft::join(float *out) const
{
    const float *w = join_.data();
    for (size_t k = 0; k < points_; ++k) {
        std::array<Complex, Parts> v;
        float *const base = out + 2 * k;
        v[0] = {base[0], base[1]};
        for (size_t part = 1; part < Parts; ++part, w += 2) {
            v[part] = multiply(base + 2 * points_ * part, w);
        }
        if constexpr (Parts == 2) {
            const Complex sum = v[0] + v[1];
            v[1] = v[0] - v[1];
            v[0] = sum;
        } else if constexpr (Parts == 4) {
            dft4(v[0], v[1], v[2], v[3]);
        } else {
            static_assert(Parts == 8);
            constexpr float HALF_ROOT = std::numbers::sqrt2_v<float> / 2.0f;
            dft4(v[0], v[2], v[4], v[6]);
            dft4(v[1], v[3], v[5], v[7]);
            const Complex o1{HALF_ROOT * (v[3].re + v[3].im), HALF_ROOT * (v[3].im - v[3].re)};
            const Complex o2 = times_minus_i(v[5]);
            const Complex o3{HALF_ROOT * (v[7].im - v[7].re), -HALF_ROOT * (v[7].re + v[7].im)};
            const Complex o0 = v[1];
            const Complex e0 = v[0], e1 = v[2], e2 = v[4], e3 = v[6];
            v = {e0 + o0, e1 + o1, e2 + o2, e3 + o3, e0 - o0, e1 - o1, e2 - o2, e3 - o3};
        }
        for (size_t part = 0; part < Parts; ++part) {
            store(base + 2 * points_ * part, v[part]);
        }
    }
}

void RealFft::transform(const float *samples, size_t first, const float *window, float *out) const
{
    const size_t mask = n_ - 1;
    float *const data = block_->data();
    for (size_t part = 0; part < parts_; ++part) {
        for (size_t i = 0; i < points_; ++i) {
            const size_t even = 2 * (part + parts_ * i);
            float *const to = data + 2 * block_->place(i, points_);
            to[0] = samples[(first + even) & mask] * window[even];
            to[1] = samples[(first + even + 1) & mask] * window[even + 1];
        }
        block_->run(points_);
        std::copy_n(data, 2 * points_, out + 2 * points_ * part);
    }
    switch (parts_) {
        case 2:
            join<2>(out);
            break;
        case 4:
            join<4>(out);
            break;
        case 8:
            join<8>(out);
            break;
        default:
            break;
    }
    // Separate the spectra of the even and odd samples and join them.
    const float re0 = out[0];
    const float im0 = out[1];
    out[0] = re0 + im0;
    out[1] = 0.0f;
    out[n_] = re0 - im0;
    out[n_ + 1] = 0.0f;
    for (size_t k = 1; k <= n_ / 4; ++k) {
        float *low = out + 2 * k;
        float *high = out + n_ - 2 * k;
        const float wr = split_[2 * k];
        const float wi = split_[2 * k + 1];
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

WelchAccumulator::WelchAccumulator(size_t fft_size, size_t hop, FftBlock &block)
    : fft_(fft_size, block), hop_(hop), hann_(fft_size), work_(fft_size + 2)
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
        power.assign(bins(), 0.0f);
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
        power.assign(power.size(), 0.0f);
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
    for (size_t axis = 0; axis < ring_.size(); ++axis) {
        // pos_ is the oldest sample of the ring.
        fft_.transform(ring_[axis].data(), pos_, hann_.data(), work_.data());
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
    return segments_ == 0 ? 0.0 : static_cast<double>(power_[axis][bin]) / segments_;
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
