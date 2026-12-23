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

void FftBlock::run(float *data, size_t points) const
{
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

PowerFft::PowerFft(size_t n, FftBlock &block)
    : n_(n),
      points_(std::min(n / 2, FftBlock::max_points)),
      parts_(n / 2 / points_),
      block_(&block),
      work_(parts_ > 1 ? n : 0),
      join_(2 * points_),
      split_(2 * points_)
{
    assert(n >= 4 && n <= max_size && (n & (n - 1)) == 0);
    for (size_t k = 0; k < points_; ++k) {
        twiddle(&join_[2 * k], static_cast<double>(k) / (n / 2));
        twiddle(&split_[2 * k], static_cast<double>(k) / (2 * points_));
    }
}

// In-place transform of 2, 4 or 8 values.
template <size_t Parts>
inline void small_dft(std::array<Complex, Parts> &v)
{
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
        const Complex o0 = v[1];
        const Complex o1{HALF_ROOT * (v[3].re + v[3].im), HALF_ROOT * (v[3].im - v[3].re)};
        const Complex o2 = times_minus_i(v[5]);
        const Complex o3{HALF_ROOT * (v[7].im - v[7].re), -HALF_ROOT * (v[7].re + v[7].im)};
        const Complex e0 = v[0], e1 = v[2], e2 = v[4], e3 = v[6];
        v = {e0 + o0, e1 + o1, e2 + o2, e3 + o3, e0 - o0, e1 - o1, e2 - o2, e3 - o3};
    }
}

// Combines the values k, k + points_, k + 2 points_ and so on into value k of every part. Part m
// then transforms to the bins m, m + Parts, m + 2 Parts and so on.
template <size_t Parts>
void PowerFft::first_pass(const float *samples, size_t first, const float *window)
{
    // A few values of every part at a time through the internal buffer. The parts lie 8 KB apart
    // and share the same lines of the data cache, so touching all of them for every single value
    // would read each line again and again.
    constexpr size_t STEP = 32;
    static_assert(2 * STEP * Parts <= 2 * FftBlock::max_points);
    const size_t mask = n_ - 1;
    float *const buffer = block_->buffers[0].data();
    for (size_t start = 0; start < points_; start += STEP) {
        for (size_t part = 0; part < Parts; ++part) {
            const size_t offset = 2 * (points_ * part + start);
            float *const to = buffer + 2 * STEP * part;
            for (size_t i = 0; i < 2 * STEP; ++i) {
                to[i] = samples[(first + offset + i) & mask] * window[offset + i];
            }
        }
        for (size_t k = 0; k < STEP; ++k) {
            float *const base = buffer + 2 * k;
            std::array<Complex, Parts> v;
            for (size_t part = 0; part < Parts; ++part) {
                v[part] = {base[2 * STEP * part], base[2 * STEP * part + 1]};
            }
            small_dft<Parts>(v);
            store(base, v[0]);
            // The twiddles of the parts are powers of one value. The products cost less than
            // reading them from PSRAM.
            const float *const w = &join_[2 * (start + k)];
            std::array<float, 2> turn{w[0], w[1]};
            for (size_t part = 1; part < Parts; ++part) {
                store(base + 2 * STEP * part, multiply(&v[part].re, turn.data()));
                store(turn.data(), multiply(turn.data(), w));
            }
        }
        for (size_t part = 0; part < Parts; ++part) {
            std::copy_n(buffer + 2 * STEP * part, 2 * STEP, &work_[2 * (points_ * part + start)]);
        }
    }
}

// Transforms one part into an internal buffer.
void PowerFft::load(size_t part, float *to) const
{
    const float *from = &work_[2 * points_ * part];
    for (size_t i = 0; i < points_; ++i, from += 2) {
        float *const place = to + 2 * block_->place(i, points_);
        place[0] = from[0];
        place[1] = from[1];
    }
    block_->run(to, points_);
}

// Bin b of the complex transform and its mirror n / 2 - b give the bins b and n / 2 - b of the
// real one. The mirrors of part m lie in part parts_ - m, for 0 and parts_ / 2 in the same.
void PowerFft::add_pair(size_t part, float *sums) const
{
    const size_t mirror = part == 0 ? 0 : parts_ - part;
    const float *const low = block_->buffers[0].data();
    const float *const high = part == mirror ? low : block_->buffers[1].data();
    float *const low_sums = sums + points_ * part;
    float *const high_sums = sums + points_ * mirror;
    std::array<float, 2> turn;  // of bin `part`
    twiddle(turn.data(), static_cast<double>(part) / n_);
    size_t from = 0;
    size_t end = part == mirror ? points_ / 2 : points_;
    size_t last = points_ - 1;  // low + high position
    if (part == 0) {
        const float dc = low[0] + low[1];
        const float nyquist = low[0] - low[1];
        sums[0] += dc * dc;
        sums[n_ / 2] += nyquist * nyquist;
        from = 1;
        last = points_;
    }
    const auto spectrum = [&](size_t i, size_t j, Complex &x, Complex &y) {
        const float *const a = low + 2 * i;
        const float *const b = high + 2 * j;
        const Complex even{0.5f * (a[0] + b[0]), 0.5f * (a[1] - b[1])};
        const Complex odd{0.5f * (a[1] + b[1]), 0.5f * (b[0] - a[0])};
        const Complex w = multiply(&split_[2 * i], turn.data());
        const Complex turned = multiply(&odd.re, &w.re);
        x = even + turned;
        y = {even.re - turned.re, turned.im - even.im};
    };
    Complex x;
    Complex y;
    for (size_t i = from; i < end; ++i) {
        const size_t j = last - i;
        spectrum(i, j, x, y);
        low_sums[i] += x.re * x.re + x.im * x.im;
        high_sums[j] += y.re * y.re + y.im * y.im;
    }
    if (part == 0) {
        // The middle bin is its own mirror.
        spectrum(end, end, x, y);
        low_sums[end] += x.re * x.re + x.im * x.im;
    }
}

void PowerFft::add_power(const float *samples, size_t first, const float *window, float *sums)
{
    float *const low = block_->buffers[0].data();
    float *const high = block_->buffers[1].data();
    if (parts_ == 1) {
        for (size_t i = 0; i < points_; ++i) {
            float *const to = low + 2 * block_->place(i, points_);
            to[0] = samples[(first + 2 * i) & (n_ - 1)] * window[2 * i];
            to[1] = samples[(first + 2 * i + 1) & (n_ - 1)] * window[2 * i + 1];
        }
        block_->run(low, points_);
        add_pair(0, sums);
        return;
    }
    if (parts_ == 2) {
        first_pass<2>(samples, first, window);
    } else if (parts_ == 4) {
        first_pass<4>(samples, first, window);
    } else {
        first_pass<8>(samples, first, window);
    }
    for (size_t part = 0; part <= parts_ / 2; ++part) {
        load(part, low);
        if (part != 0 && part != parts_ / 2) {
            load(parts_ - part, high);
        }
        add_pair(part, sums);
    }
}

WelchAccumulator::WelchAccumulator(size_t fft_size, size_t hop, FftBlock &block)
    : fft_(fft_size, block), hop_(hop), hann_(fft_size)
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
        fft_.add_power(ring_[axis].data(), pos_, hann_.data(), power_[axis].data());
    }
    ++segments_;
}

double WelchAccumulator::mean_power(size_t axis, size_t bin) const
{
    return segments_ == 0 ? 0.0 : static_cast<double>(power_[axis][fft_.index(bin)]) / segments_;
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
    const auto power = [&](size_t bin) { return power_[axis][fft_.index(bin)]; };
    size_t best = 2;
    for (size_t bin = 3; bin < bins(); ++bin) {
        if (power(bin) > power(best)) {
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
