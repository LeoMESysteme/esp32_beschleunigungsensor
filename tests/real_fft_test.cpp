// Power spectrum from the half-size FFT (real_fft.hpp) against a double-precision transform and
// against the full-size complex FFT in single precision that the firmware used before.
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstdlib>
#include <numbers>
#include <random>
#include <vector>

#include "processing.hpp"
#include "real_fft.hpp"

namespace {

constexpr size_t N = processing::fft_size;
constexpr size_t BINS = processing::spectrum_bins;

void require(bool ok, const char *what)
{
    if (!ok) {
        std::printf("FAILED: %s\n", what);
        std::exit(1);
    }
}

// Radix 2, decimation in time. T = float has the same kind of rounding as ESP-DSP.
template <typename T>
void fft(std::vector<std::complex<T>> &data)
{
    const size_t n = data.size();
    for (size_t i = 1, j = 0; i < n; ++i) {
        size_t bit = n / 2;
        for (; j & bit; bit /= 2) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            std::swap(data[i], data[j]);
        }
    }
    for (size_t width = 2; width <= n; width *= 2) {
        for (size_t k = 0; k < width / 2; ++k) {
            const std::complex<T> w(std::polar(1.0, -2 * std::numbers::pi * k / width));
            for (size_t base = k; base < n; base += width) {
                const std::complex<T> high = data[base + width / 2] * w;
                data[base + width / 2] = data[base] - high;
                data[base] += high;
            }
        }
    }
}

std::vector<float> hann_window()
{
    std::vector<float> hann(N);
    for (size_t i = 0; i < N; ++i) {
        hann[i] = static_cast<float>(0.5 - 0.5 * std::cos(2 * std::numbers::pi * i / N));
    }
    return hann;
}

template <typename T>
std::vector<double> full_size(const std::vector<float> &values)
{
    std::vector<std::complex<T>> data(values.begin(), values.end());
    fft(data);
    std::vector<double> power(BINS);
    for (size_t bin = 0; bin < BINS; ++bin) {
        power[bin] = std::norm(std::complex<double>(data[bin]));
    }
    return power;
}

std::vector<double> half_size(const std::vector<float> &values, const std::vector<float> &hann)
{
    std::vector<std::complex<float>> data(N / 2);
    for (size_t i = 0; i < N / 2; ++i) {
        data[i] = {values[2 * i], values[2 * i + 1]};
    }
    fft(data);
    std::vector<float> z;
    for (const auto &value : data) {
        z.push_back(value.real());
        z.push_back(value.imag());
    }
    std::vector<double> power(BINS);
    std::vector<int> calls(BINS);
    processing::real_fft::for_each_power(z, hann, [&](size_t bin, float value) {
        require(bin < BINS, "bin inside the spectrum");
        power[bin] = value;
        ++calls[bin];
    });
    require(std::ranges::all_of(calls, [](int count) { return count == 1; }), "every bin once");
    return power;
}

// Largest error of an amplitude, in units of the largest amplitude.
double error(const std::vector<double> &power, const std::vector<double> &exact)
{
    double worst = 0;
    for (size_t bin = 0; bin < BINS; ++bin) {
        worst = std::max(worst, std::abs(std::sqrt(power[bin]) - std::sqrt(exact[bin])));
    }
    return worst / std::sqrt(*std::ranges::max_element(exact));
}

}  // namespace

int main()
{
    const auto hann = hann_window();
    std::mt19937 random(1);
    std::normal_distribution<double> noise;
    const auto check = [&](const char *name, auto signal) {
        std::vector<float> values(N);
        for (size_t i = 0; i < N; ++i) {
            values[i] = static_cast<float>(signal(i)) * hann[i];
        }
        const auto exact = full_size<double>(values);
        const double before = error(full_size<float>(values), exact);
        const double now = error(half_size(values, hann), exact);
        std::printf("%-22s full size %.1e, half size %.1e of the largest bin\n", name, before, now);
        // window_stats.py check allows 2e-5 of the largest bin.
        require(now < 5e-7, name);
    };
    const auto sine = [](double bin, size_t i, double phase = 0.3) {
        return std::sin(2 * std::numbers::pi * bin * i / N + phase);
    };
    check("gravity", [](size_t) { return 9.80665; });
    check("gravity and noise", [&](size_t) { return 9.80665 + 0.02 * noise(random); });
    check("noise", [&](size_t) { return noise(random); });
    // Both halves of the split, its fixed points and the ends.
    for (const double bin : {1.0, 2.0, 300.0, 300.5, 1023.0, 1024.0, 1025.0, 1747.3, 2047.0}) {
        check("sine", [&](size_t i) { return sine(bin, i); });
    }
    check("sine at Nyquist", [&](size_t i) { return sine(N / 2, i); });
    check("weak beside strong",
          [&](size_t i) { return 50 * sine(40.2, i) + 1e-3 * sine(1900, i); });
    check("one impact", [](size_t i) { return i == 1777 ? 100.0 : 0.0; });
    check("silence", [](size_t i) { return i == 0 ? 0.0 : 1e-12; });
}
