#pragma once

#include <cstddef>
#include <span>

// Power spectrum of N real values from a complex FFT of N / 2 points.
//
// The even samples go into the real parts and the odd ones into the imaginary parts, so the N
// windowed values are simply written one after the other. With Z the FFT of these N / 2 complex
// values, even(k) = (Z[k] + conj Z[N/2 - k]) / 2 and odd(k) = -i (Z[k] - conj Z[N/2 - k]) / 2:
//
//     X[k]       = even(k) + w odd(k)          w = exp(-2 pi i k / N)
//     X[N/2 - k] = conj(even(k) - w odd(k))
namespace processing::real_fft {

// Calls add(bin, |X[bin]|^2) once for each of the N / 2 + 1 bins. `z` holds the N / 2 complex
// results in natural order.
//
// `hann` is the periodic Hann window of N values. It doubles as the table of w:
// cos(2 pi k / N) = 1 - 2 hann[k] and sin(2 pi k / N) = 1 - 2 hann[N/4 - k] for k <= N / 4.
template <typename Add>
void for_each_power(std::span<const float> z, std::span<const float> hann, Add &&add)
{
    const size_t n = hann.size();
    const size_t half = n / 2;
    const size_t quarter = n / 4;
    const float dc = z[0] + z[1];
    const float nyquist = z[0] - z[1];
    add(size_t{0}, dc * dc);
    add(half, nyquist * nyquist);
    for (size_t k = 1; k < quarter; ++k) {
        const size_t mirror = half - k;
        const float a_re = z[2 * k];
        const float a_im = z[2 * k + 1];
        const float b_re = z[2 * mirror];
        const float b_im = z[2 * mirror + 1];
        const float even_re = 0.5f * (a_re + b_re);
        const float even_im = 0.5f * (a_im - b_im);
        const float odd_re = 0.5f * (a_im + b_im);
        const float odd_im = 0.5f * (b_re - a_re);
        const float c = 1.0f - 2.0f * hann[k];
        const float s = 1.0f - 2.0f * hann[quarter - k];
        const float turned_re = c * odd_re + s * odd_im;
        const float turned_im = c * odd_im - s * odd_re;
        const float low_re = even_re + turned_re;
        const float low_im = even_im + turned_im;
        const float high_re = even_re - turned_re;
        const float high_im = even_im - turned_im;
        add(k, low_re * low_re + low_im * low_im);
        add(mirror, high_re * high_re + high_im * high_im);
    }
    // The middle bin is its own mirror: X = conj Z.
    const float re = z[2 * quarter];
    const float im = z[2 * quarter + 1];
    add(quarter, re * re + im * im);
}

}  // namespace processing::real_fft
