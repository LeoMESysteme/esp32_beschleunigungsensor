// Host tests of the portable cycle processing: resampler, moment sums, FFT and Welch sums,
// the cycle processor and the 0xE7 frame and compact status encoders.
// Synthetic signals with physically motivated expected values and explicit tolerances.

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>
#include <numbers>
#include <vector>

#include "cycle.hpp"
#include "cycle_record.hpp"
#include "frames.hpp"
#include "moments.hpp"
#include "resampler.hpp"
#include "welch.hpp"

namespace {

int checks = 0;
int failures = 0;

void check_true(bool ok, const char *expr, const char *file, int line)
{
    ++checks;
    if (!ok) {
        ++failures;
        std::printf("%s:%d: CHECK(%s) failed\n", file, line, expr);
    }
}

void check_int(long long actual, long long expected, const char *a, const char *e, const char *file,
               int line)
{
    ++checks;
    if (actual != expected) {
        ++failures;
        std::printf("%s:%d: %s == %s failed: %lld vs %lld\n", file, line, a, e, actual, expected);
    }
}

// |actual - expected| <= tolerance * |expected|
void check_rel(double actual, double expected, double tolerance, const char *a, const char *file,
               int line)
{
    ++checks;
    const double error = std::fabs(actual - expected);
    if (!(error <= tolerance * std::fabs(expected))) {
        ++failures;
        std::printf("%s:%d: %s = %.9g, expected %.9g within %.3g relative (error %.3g)\n", file,
                    line, a, actual, expected, tolerance,
                    expected != 0 ? error / std::fabs(expected) : error);
    }
}

// |actual - expected| <= tolerance
void check_abs(double actual, double expected, double tolerance, const char *a, const char *file,
               int line)
{
    ++checks;
    const double error = std::fabs(actual - expected);
    if (!(error <= tolerance)) {
        ++failures;
        std::printf("%s:%d: %s = %.9g, expected %.9g within %.3g (error %.3g)\n", file, line, a,
                    actual, expected, tolerance, error);
    }
}

// Bit-identical floats, so NaN compares equal to the same NaN.
void check_bits(float actual, float expected, const char *a, const char *e, const char *file,
                int line)
{
    ++checks;
    const uint32_t x = std::bit_cast<uint32_t>(actual);
    const uint32_t y = std::bit_cast<uint32_t>(expected);
    if (x != y) {
        ++failures;
        std::printf("%s:%d: %s == %s failed: %.9g (0x%08X) vs %.9g (0x%08X)\n", file, line, a, e,
                    actual, static_cast<unsigned>(x), expected, static_cast<unsigned>(y));
    }
}

#define CHECK(cond) check_true((cond), #cond, __FILE__, __LINE__)
#define CHECK_EQ(a, b) \
    check_int(static_cast<long long>(a), static_cast<long long>(b), #a, #b, __FILE__, __LINE__)
#define CHECK_REL(a, e, tol) check_rel((a), (e), (tol), #a, __FILE__, __LINE__)
#define CHECK_ABS(a, e, tol) check_abs((a), (e), (tol), #a, __FILE__, __LINE__)
#define CHECK_BITS(a, b) check_bits((a), (b), #a, #b, __FILE__, __LINE__)

constexpr double pi = std::numbers::pi;
constexpr double sensor_rate_hz = 80000.0 / 3.0;
constexpr double output_rate_hz = 10000.0;
constexpr float nan_f = std::numeric_limits<float>::quiet_NaN();

// Deterministic pseudo-random numbers.
struct Lcg {
    uint32_t state;
    // Uniform in [-1, 1).
    double uniform()
    {
        state = state * 1664525U + 1013904223U;
        return static_cast<double>(state >> 8) / 8388608.0 - 1.0;
    }
};

// ---------------------------------------------------------------------------------------------
// 1. Resampler: DC gain, output bookkeeping, restart phase.

void resampler_dc_and_bookkeeping()
{
    std::puts("1. resampler: DC gain, output count, restart phase");
    const auto &taps = processing::resampler_taps;
    double total = 0.0;
    std::array<double, 3> phase{};
    for (size_t i = 0; i < taps.size(); ++i) {
        total += taps[i];
        phase[i % processing::interp] += taps[i];
    }
    CHECK_REL(total, 3.0, 1e-4);
    for (double sum : phase) {
        CHECK_REL(sum, 1.0, 1e-3);
    }

    // DC stays DC. The history is primed with the first sample, so there is no transient.
    for (float c : {1234.0f, -16384.0f, 0.5f}) {
        processing::Resampler r;
        r.reset(0);
        const std::array<float, 3> in{c, -c, 2.0f * c};
        std::array<float, 3> out{};
        double worst = 0.0;
        size_t produced = 0;
        for (size_t i = 0; i < 2000; ++i) {
            if (!r.push(in, out, processing::PlainDot{})) {
                continue;
            }
            ++produced;
            for (size_t axis = 0; axis < 3; ++axis) {
                worst =
                    std::max<double>(worst, std::fabs(out[axis] - in[axis]) / std::fabs(in[axis]));
            }
        }
        CHECK_EQ(produced, 750);
        CHECK_ABS(worst, 0.0, 1e-4);
    }

    // N inputs from reset(0) give ceil(3N / 8) outputs; output n comes at input floor(8n / 3).
    for (size_t n_inputs : {1, 2, 3, 4, 7, 8, 9, 100, 1000, 4097}) {
        processing::Resampler r;
        r.reset(0);
        std::array<float, 3> out{};
        size_t produced = 0;
        size_t wrong_input = 0;
        for (size_t i = 0; i < n_inputs; ++i) {
            if (r.push({1.0f, 2.0f, 3.0f}, out, processing::PlainDot{})) {
                const uint64_t n = r.outputs() - 1;
                wrong_input += (r.inputs() - 1 != n * 8 / 3) ? 1 : 0;
                ++produced;
            }
        }
        CHECK_EQ(produced, (3 * n_inputs + 7) / 8);
        CHECK_EQ(r.outputs(), produced);
        CHECK_EQ(r.inputs(), n_inputs);
        CHECK_EQ(wrong_input, 0);
    }

    // A resampler restarted at input k0 matches the running stream once its history holds
    // only real samples: same output indices, bit-identical values.
    constexpr size_t k0 = 640;
    constexpr size_t total_inputs = 3000;
    Lcg lcg{12345};
    std::vector<std::array<float, 3>> x(total_inputs);
    for (auto &sample : x) {
        for (auto &value : sample) {
            value = static_cast<float>(std::round(20000.0 * lcg.uniform()));
        }
    }
    processing::Resampler a;
    a.reset(0);
    std::vector<std::array<float, 3>> a_out;
    std::array<float, 3> out{};
    for (const auto &sample : x) {
        if (a.push(sample, out, processing::PlainDot{})) {
            CHECK_EQ(a.outputs() - 1, a_out.size());
            a_out.push_back(out);
        }
    }
    processing::Resampler b;
    b.reset(k0);
    CHECK_EQ(b.outputs(), (3 * k0 + 7) / 8);
    CHECK_EQ(b.inputs(), k0);
    size_t compared = 0;
    size_t different = 0;
    size_t wrong_input = 0;
    for (size_t i = k0; i < total_inputs; ++i) {
        if (!b.push(x[i], out, processing::PlainDot{})) {
            continue;
        }
        const uint64_t n = b.outputs() - 1;
        wrong_input += (b.inputs() - 1 != n * 8 / 3 || i != n * 8 / 3) ? 1 : 0;
        if (i >= k0 + processing::resampler_per_phase) {
            ++compared;
            for (size_t axis = 0; axis < 3; ++axis) {
                different +=
                    std::bit_cast<uint32_t>(out[axis]) != std::bit_cast<uint32_t>(a_out[n][axis])
                        ? 1
                        : 0;
            }
        }
    }
    CHECK_EQ(processing::resampler_per_phase, 135);
    CHECK_EQ(wrong_input, 0);
    CHECK(compared > 800);
    CHECK_EQ(different, 0);
    CHECK_EQ(b.outputs(), a.outputs());
}

// ---------------------------------------------------------------------------------------------
// 2. Resampler passband and stopband.

// Amplitude of the sine at freq_hz in y[first, first + count), over whole periods.
double fit_amplitude(const std::vector<double> &y, size_t first, size_t count, double freq_hz,
                     double rate_hz)
{
    double c = 0.0;
    double s = 0.0;
    for (size_t i = first; i < first + count; ++i) {
        const double phase = 2.0 * pi * freq_hz * static_cast<double>(i) / rate_hz;
        c += y[i] * std::cos(phase);
        s += y[i] * std::sin(phase);
    }
    return 2.0 / static_cast<double>(count) * std::hypot(c, s);
}

void resampler_passband_and_stopband()
{
    std::puts("2. resampler: 1 kHz and 2 kHz pass, 6 kHz is attenuated");
    constexpr double amplitude = 8000.0;
    processing::Resampler r;
    r.reset(0);
    std::array<std::vector<double>, 3> y;
    std::array<float, 3> out{};
    for (size_t i = 0; y[0].size() < 11000; ++i) {
        const double t = static_cast<double>(i) / sensor_rate_hz;
        const std::array<float, 3> in{
            static_cast<float>(amplitude * std::sin(2.0 * pi * 1000.0 * t)),
            static_cast<float>(amplitude * std::sin(2.0 * pi * 6000.0 * t)),
            static_cast<float>(0.5 * amplitude * std::cos(2.0 * pi * 2000.0 * t + 0.3))};
        if (r.push(in, out, processing::PlainDot{})) {
            for (size_t axis = 0; axis < 3; ++axis) {
                y[axis].push_back(out[axis]);
            }
        }
    }
    // 10,000 outputs are exactly 1000 periods of 1 kHz and 2000 of 2 kHz.
    constexpr size_t first = 500;
    constexpr size_t count = 10000;
    CHECK_REL(fit_amplitude(y[0], first, count, 1000.0, output_rate_hz), amplitude, 1e-3);
    CHECK_REL(fit_amplitude(y[2], first, count, 2000.0, output_rate_hz), 0.5 * amplitude, 1e-3);

    // 6 kHz lies above the output Nyquist frequency; whatever remains aliases to 4 kHz.
    double square = 0.0;
    for (size_t i = first; i < first + count; ++i) {
        square += y[1][i] * y[1][i];
    }
    const double rms = std::sqrt(square / count);
    const double attenuation_db = 20.0 * std::log10(rms / (amplitude / std::sqrt(2.0)));
    std::printf("   6 kHz attenuation %.1f dB\n", attenuation_db);
    CHECK(attenuation_db < -60.0);
}

// ---------------------------------------------------------------------------------------------
// 3. Moment sums against a direct double computation.

struct Direct {
    double mean;
    double rms;
    double peak;
    double kurtosis;
};

Direct direct_stats(const std::vector<float> &v, size_t first, size_t count)
{
    double sum = 0.0;
    double lo = v[first];
    double hi = v[first];
    for (size_t i = first; i < first + count; ++i) {
        sum += v[i];
        lo = std::min<double>(lo, v[i]);
        hi = std::max<double>(hi, v[i]);
    }
    const double mean = sum / count;
    double m2 = 0.0;
    double m4 = 0.0;
    for (size_t i = first; i < first + count; ++i) {
        const double d = v[i] - mean;
        m2 += d * d;
        m4 += d * d * d * d;
    }
    m2 /= count;
    m4 /= count;
    return {mean, std::sqrt(m2), std::max(hi - mean, mean - lo), m4 / (m2 * m2)};
}

void moments_against_direct()
{
    std::puts("3. moment sums: mean, RMS, peak, kurtosis against double reference");
    constexpr size_t count = 100000;
    Lcg lcg{777};
    std::vector<float> v(count);
    for (size_t i = 0; i < count; ++i) {
        const double t = static_cast<double>(i) / output_rate_hz;
        v[i] = static_cast<float>(9.81 + 0.3 * std::sin(2.0 * pi * 37.0 * t) + 0.2 * lcg.uniform() +
                                  (i % 5003 == 17 ? 2.5 : 0.0));
    }

    processing::MomentAccumulator m;
    m.begin(v[0]);
    for (size_t i = 0; i < count; ++i) {
        m.add(v[i]);
        if (i % 64 == 63) {
            m.flush();
        }
    }
    m.flush();
    const processing::AxisStats s = m.finish(count);
    const Direct d = direct_stats(v, 0, count);
    CHECK_REL(s.mean, d.mean, 1e-5);
    CHECK_REL(s.rms, d.rms, 1e-5);
    CHECK_REL(s.peak, d.peak, 1e-5);
    CHECK_REL(s.kurtosis, d.kurtosis, 1e-4);
    CHECK_BITS(s.min, *std::min_element(v.begin(), v.end()));
    CHECK_BITS(s.max, *std::max_element(v.begin(), v.end()));

    // Window accumulator: three windows of 4096, flushed per 64-sample block. Axis 1 is
    // constant, axis 2 is the signal negated.
    processing::WindowAccumulator w(4096);
    std::array<processing::AxisStats, 3> out{};
    size_t windows = 0;
    for (size_t i = 0; i < 3 * 4096; ++i) {
        if (w.add({v[i], 9.81f, -v[i]}, out)) {
            ++windows;
            CHECK_EQ(i + 1, windows * 4096);
            const Direct e = direct_stats(v, i + 1 - 4096, 4096);
            CHECK_REL(out[0].mean, e.mean, 1e-5);
            CHECK_REL(out[0].rms, e.rms, 1e-5);
            CHECK_REL(out[0].peak, e.peak, 1e-5);
            CHECK_REL(out[0].kurtosis, e.kurtosis, 1e-4);
            CHECK_REL(out[2].mean, -e.mean, 1e-5);
            CHECK_REL(out[2].rms, e.rms, 1e-5);
            CHECK_REL(out[2].kurtosis, e.kurtosis, 1e-4);
            // A constant signal has no variance.
            CHECK_BITS(out[1].mean, 9.81f);
            CHECK_BITS(out[1].rms, 0.0f);
            CHECK_BITS(out[1].peak, 0.0f);
            CHECK(std::isnan(out[1].kurtosis));
        }
        if (i % 64 == 63) {
            w.flush();
        }
    }
    CHECK_EQ(windows, 3);
    CHECK_EQ(w.in_window(), 0);
}

// ---------------------------------------------------------------------------------------------
// 4. FFT against a naive DFT.

void fft_against_dft(size_t n)
{
    Lcg lcg{static_cast<uint32_t>(n)};
    std::vector<float> data(n);
    for (size_t i = 0; i < n; ++i) {
        data[i] = static_cast<float>(lcg.uniform());
    }
    std::vector<double> cos_table(n);
    std::vector<double> sin_table(n);
    for (size_t k = 0; k < n; ++k) {
        cos_table[k] = std::cos(2.0 * pi * static_cast<double>(k) / n);
        sin_table[k] = std::sin(2.0 * pi * static_cast<double>(k) / n);
    }
    std::vector<double> re(n / 2 + 1);
    std::vector<double> im(n / 2 + 1);
    double largest = 0.0;
    for (size_t k = 0; k <= n / 2; ++k) {
        double sr = 0.0;
        double si = 0.0;
        for (size_t j = 0; j < n; ++j) {
            const size_t idx = (j * k) % n;
            // x * exp(-i phase)
            sr += data[j] * cos_table[idx];
            si -= data[j] * sin_table[idx];
        }
        re[k] = sr;
        im[k] = si;
        largest = std::max(largest, std::hypot(sr, si));
    }
    const auto block = std::make_unique<processing::FftBlock>();
    processing::PowerFft fft(n, *block);
    CHECK_EQ(fft.size(), n);
    // From the middle of a ring with a window, as the accumulator uses it.
    const std::vector<float> window(n, 2.0f);
    std::vector<float> ring(n);
    for (size_t i = 0; i < n; ++i) {
        ring[(i + n / 2 + 3) % n] = data[i] / 2.0f;
    }
    std::vector<float> power(fft.bins(), 0.0f);
    fft.add_power(ring.data(), (n / 2 + 3) % n, window.data(), power.data());
    double worst = 0.0;
    for (size_t k = 0; k <= n / 2; ++k) {
        worst = std::max(worst, std::abs(std::sqrt(static_cast<double>(power[fft.index(k)])) -
                                         std::hypot(re[k], im[k])));
    }
    std::printf("   n = %zu: max error %.3g of the largest magnitude\n", n, worst / largest);
    CHECK_ABS(worst / largest, 0.0, 2e-6);
}

// ---------------------------------------------------------------------------------------------
// 5. Welch sums: amplitude, Parseval, segment count, strongest bin.

void welch_sine_and_noise()
{
    std::puts("5. Welch: bin-centred and off-bin sines, white noise, segment count");
    constexpr size_t n = 4096;
    constexpr size_t samples = 106496;
    constexpr size_t k = 100;
    constexpr double a = 3.0;
    const auto block = std::make_unique<processing::FftBlock>();
    processing::WelchAccumulator w(n, n / 2, *block);
    CHECK_EQ(w.bins(), n / 2 + 1);
    Lcg lcg{99};
    double noise_square = 0.0;
    for (size_t i = 0; i < samples; ++i) {
        const double t = static_cast<double>(i);
        const float noise = static_cast<float>(lcg.uniform());
        noise_square += static_cast<double>(noise) * noise;
        w.push({static_cast<float>(a * std::sin(2.0 * pi * k * t / n + 0.4)),
                static_cast<float>(a * std::sin(2.0 * pi * (k + 0.37) * t / n)), noise},
               i + 1);
    }
    CHECK_EQ(w.segments(), 51);
    CHECK_REL(w.amplitude(0, k), a, 5e-3);
    CHECK_REL(w.mean_square(0, k - 2, k + 3), a * a / 2.0, 5e-3);
    CHECK_REL(w.mean_square(1, k - 4, k + 5), a * a / 2.0, 1e-2);
    CHECK_EQ(w.strongest_bin(0), k);
    CHECK_EQ(w.strongest_bin(1), k);
    // Parseval: all bins of white noise give its mean square (every sample lies in a segment).
    CHECK_REL(w.mean_square(2, 0, w.bins()), noise_square / samples, 2e-2);

    w.clear_sums();
    CHECK_EQ(w.segments(), 0);
    CHECK_BITS(static_cast<float>(w.mean_power(0, k)), 0.0f);
}

// ---------------------------------------------------------------------------------------------
// 6. Velocity from the acceleration spectrum.

void welch_velocity()
{
    std::puts("6. Welch: velocity RMS of 50 Hz, 12 Hz and 500 Hz sines");
    constexpr size_t n = 16384;
    constexpr size_t samples = 106496;
    const std::array<double, 3> freq{50.0, 12.0, 500.0};
    const std::array<double, 3> amp{2.0, 0.5, 7.0};
    const auto block = std::make_unique<processing::FftBlock>();
    processing::WelchAccumulator w(n, n / 2, *block);
    for (size_t i = 0; i < samples; ++i) {
        const double t = static_cast<double>(i) / output_rate_hz;
        std::array<float, 3> value{};
        for (size_t axis = 0; axis < 3; ++axis) {
            value[axis] = static_cast<float>(amp[axis] * std::sin(2.0 * pi * freq[axis] * t));
        }
        w.push(value, i + 1);
    }
    CHECK_EQ(w.segments(), 12);
    const size_t first = processing::edge_bin(10, n, output_rate_hz);
    const size_t end = processing::edge_bin(1000, n, output_rate_hz);
    for (size_t axis = 0; axis < 3; ++axis) {
        const double v_rms = std::sqrt(w.velocity_mean_square(axis, first, end, output_rate_hz));
        const double expected = amp[axis] / (2.0 * pi * freq[axis] * std::sqrt(2.0));
        CHECK_REL(v_rms, expected, 2e-2);
    }
}

// ---------------------------------------------------------------------------------------------
// 7. Band edge bins.

void band_edges()
{
    std::puts("7. edge_bin: machine bands at 4096 and velocity range at 16384");
    const std::array<double, 5> edges{10, 200, 1000, 2400, 4500};
    const std::array<size_t, 5> bins{5, 82, 410, 984, 1844};
    for (size_t i = 0; i < edges.size(); ++i) {
        CHECK_EQ(processing::edge_bin(edges[i], 4096, output_rate_hz), bins[i]);
    }
    CHECK_EQ(processing::edge_bin(10, 16384, output_rate_hz), 17);
    CHECK_EQ(processing::edge_bin(1000, 16384, output_rate_hz), 1639);
}

// ---------------------------------------------------------------------------------------------
// 8 and 9. Cycle processor end to end.

using Raw = std::array<int16_t, 3>;

// X: 120 Hz, 2000 counts. Y: 3000 Hz, 1000 counts. Z: 16384 counts + 50 Hz, 500 counts.
std::vector<Raw> make_raw(size_t count)
{
    std::vector<Raw> raw(count);
    for (size_t i = 0; i < count; ++i) {
        const double t = static_cast<double>(i) / sensor_rate_hz;
        raw[i] = {
            static_cast<int16_t>(std::lround(2000.0 * std::sin(2.0 * pi * 120.0 * t))),
            static_cast<int16_t>(std::lround(1000.0 * std::sin(2.0 * pi * 3000.0 * t))),
            static_cast<int16_t>(std::lround(16384.0 + 500.0 * std::sin(2.0 * pi * 50.0 * t)))};
    }
    return raw;
}

// Feeds 64-sample blocks of raw[first, first + count) until the window is complete.
void feed_blocks(cycle::Processor &p, const std::vector<Raw> &raw, size_t first, size_t count)
{
    for (size_t i = first; i + 64 <= first + count && !p.complete(); i += 64) {
        p.feed(&raw[i], 64);
    }
}

std::vector<uint8_t> encode(const cycle::Result &r)
{
    std::vector<uint8_t> frame(cycle::max_frame_bytes);
    frame.resize(cycle::encode_frame(r, frame.data(), frame.size()));
    return frame;
}

void processor_end_to_end()
{
    std::puts("8. cycle processor: synthetic three-axis signal");
    const float g = static_cast<float>(0.061e-3 * 9.80665);
    const double gain = g;
    const std::vector<Raw> raw = make_raw(4500 * 64);

    cycle::Processor p;
    p.begin(g, 0);
    CHECK_EQ(p.window_first_index(), 64);
    feed_blocks(p, raw, 0, raw.size());
    CHECK(p.complete());
    cycle::Result r;
    r.kind = cycle::Kind::replay;
    p.finish(r);

    CHECK_EQ(r.window_samples, 106496);
    CHECK_EQ(r.segments, 51);
    CHECK_EQ(r.flags & cycle::flag::window_short, 0);
    CHECK_EQ(r.quality, 0);
    CHECK_EQ(r.clipped_samples, 0);
    CHECK_EQ(r.first_index, p.window_first_index());
    CHECK_EQ(r.first_index, 0 + 64);
    CHECK_EQ(r.fft_size, 4096);
    CHECK_EQ(r.velocity_fft_size, 16384);
    CHECK_EQ(r.algorithm, cycle::algorithm_revision);
    CHECK_EQ(r.bands.id, 1);
    CHECK_EQ(r.bands.count, 4);

    const double x_rms = 2000.0 * gain / std::sqrt(2.0);
    const double y_rms = 1000.0 * gain / std::sqrt(2.0);
    const auto &x = r.axis[0];
    const auto &y = r.axis[1];
    const auto &z = r.axis[2];
    CHECK_ABS(x.mean, 0.0, 1e-3 * x_rms);
    CHECK_REL(x.rms, x_rms, 5e-3);
    CHECK_REL(x.crest, std::sqrt(2.0), 1e-2);
    CHECK_REL(x.kurtosis, 1.5, 2e-2);
    CHECK_REL(x.velocity_rms_mm_s, 2000.0 * gain / (2.0 * pi * 120.0 * std::sqrt(2.0)) * 1000.0,
              2e-2);
    CHECK_ABS(static_cast<double>(x.strongest_bin), std::round(120.0 * 4096 / 10000), 1.0);
    // 120 Hz sits 0.15 bin off the bin centre: Hann scalloping lowers the line by about 1.4 %.
    CHECK(x.strongest_amplitude > 0.97 * 2000.0 * gain);
    CHECK(x.strongest_amplitude < 1.001 * 2000.0 * gain);
    CHECK_REL(r.band_rms[0][0], x.rms, 1e-2);
    CHECK(r.band_rms[0][1] < 1e-3 * x.rms);
    CHECK(r.band_rms[0][2] < 1e-3 * x.rms);
    CHECK(r.band_rms[0][3] < 1e-3 * x.rms);

    CHECK_REL(y.rms, y_rms, 5e-3);
    CHECK_REL(r.band_rms[1][3], y.rms, 1e-2);
    CHECK(r.band_rms[1][0] < 1e-3 * y.rms);
    CHECK(r.band_rms[1][2] < 1e-2 * y.rms);
    CHECK_ABS(static_cast<double>(y.strongest_bin), std::round(3000.0 * 4096 / 10000), 1.0);

    CHECK_REL(z.mean, 16384.0 * gain, 1e-4);
    CHECK_REL(z.rms, 500.0 * gain / std::sqrt(2.0), 5e-3);
    for (size_t axis = 0; axis < 3; ++axis) {
        CHECK(std::isnan(r.band_rms[axis][4]));
    }

    std::puts("9. cycle processor: feed_bytes is bit-identical to feed");
    std::vector<uint8_t> bytes(6 * raw.size());
    for (size_t i = 0; i < raw.size(); ++i) {
        for (size_t axis = 0; axis < 3; ++axis) {
            const auto bits = std::bit_cast<uint16_t>(raw[i][axis]);
            bytes[6 * i + 2 * axis] = static_cast<uint8_t>(bits);
            bytes[6 * i + 2 * axis + 1] = static_cast<uint8_t>(bits >> 8);
        }
    }
    cycle::Processor q;
    q.begin(g, 0);
    // Chunks of 4096 samples: feed_bytes splits them into 64-sample blocks itself.
    for (size_t i = 0; i + 4096 <= raw.size() && !q.complete(); i += 4096) {
        q.feed_bytes(&bytes[6 * i], 4096);
    }
    CHECK(q.complete());
    cycle::Result rq;
    rq.kind = cycle::Kind::replay;
    q.finish(rq);
    const std::vector<uint8_t> frame_p = encode(r);
    const std::vector<uint8_t> frame_q = encode(rq);
    CHECK_EQ(frame_p.size(), 327);
    CHECK(frame_p == frame_q);
    CHECK_BITS(rq.axis[0].rms, r.axis[0].rms);
    CHECK_BITS(rq.axis[2].kurtosis, r.axis[2].kurtosis);
    CHECK_BITS(rq.band_rms[1][3], r.band_rms[1][3]);

    std::puts("8. cycle processor: short window, restart phase and clipping");
    constexpr size_t first_input = 6400;
    constexpr size_t fed = 150016;  // 2344 blocks, fewer than one window needs
    std::vector<Raw> part(raw.begin() + first_input, raw.begin() + first_input + fed);
    part[10][0] = INT16_MAX;      // in the preroll: not counted
    part[100000][1] = INT16_MAX;  // inside the window
    part[100001][2] = INT16_MIN;  // inside the window
    cycle::Processor c;
    c.begin(g, first_input);
    const uint64_t window_first = (3 * first_input + 7) / 8 + 64;
    CHECK_EQ(c.window_first_index(), window_first);
    feed_blocks(c, part, 0, part.size());
    CHECK(!c.complete());
    cycle::Result rc;
    c.finish(rc);
    const uint64_t in_window = (3 * (first_input + fed) + 7) / 8 - window_first;
    CHECK_EQ(rc.first_index, window_first);
    CHECK(rc.window_samples < 106496);
    CHECK_EQ(rc.window_samples, in_window);
    CHECK_EQ(rc.flags & cycle::flag::window_short, cycle::flag::window_short);
    CHECK_EQ(rc.segments, (in_window - 4096) / 2048 + 1);
    CHECK_EQ(rc.clipped_samples, 2);
    CHECK_EQ(rc.quality & cycle::quality::saturation, cycle::quality::saturation);
    // The signal check sees the sensor samples of the window only, in counts.
    for (size_t axis = 0; axis < 3; ++axis) {
        const signal_check::Report check = c.signal_report(axis);
        CHECK(check.samples > 0 && check.samples < fed);
        CHECK_EQ(check.clipped, axis == 0 ? 0 : 1);
        CHECK_EQ(check.problems & signal_check::problem::clipped, 0);  // 1 sample is allowed
    }
    CHECK_REL(c.signal_report(0).rms_counts * g, x_rms, 1e-2);
    // The short window still measures the same signal.
    CHECK_REL(rc.axis[0].rms, x_rms, 1e-2);
    CHECK_REL(rc.band_rms[0][0], x_rms, 2e-2);
    CHECK(std::isfinite(rc.axis[0].velocity_rms_mm_s));
}

// ---------------------------------------------------------------------------------------------
// 10. Frame encoder and decoder.

cycle::Result make_record()
{
    cycle::Result r;
    r.config_number = 0x01020304;
    r.sequence = 0x05060708;
    r.first_index = 0x1122334455667788ULL;
    r.done_us = 0x99AABBCCDDEEFF01ULL;
    r.kind = cycle::Kind::replay;
    r.flags = 0x0155;
    r.algorithm = 7;
    r.node_id = 0xA1A2A3A4;
    r.firmware_version = 0x00010203;
    r.boot_id = 0xB1B2B3B4;
    r.cycle_number = 123456;
    r.config_id = 0xC0FFEE11;
    r.utc_s = 1797552000;
    r.utc_age_s = 42;
    r.window_samples = 106496;
    r.sensor_rate_hz = 26651.5f;
    r.fft_size = 4096;
    r.velocity_fft_size = 16384;
    r.range_g = 16;
    r.quality = 2;
    r.clipped_samples = 3;
    r.lost_blocks = 4;
    r.bus_errors = 5;
    r.speed_rpm = nan_f;
    r.speed_variation_pct = 1.25f;
    r.load = -3.5f;
    r.load_unit = 3;
    r.operating_state = 7;
    r.state_map_version = 9;
    r.temperature_c = 31.5f;
    r.battery_mv = 3700;
    r.state_of_charge = 88;
    for (size_t a = 0; a < 3; ++a) {
        const float f = static_cast<float>(a);
        r.axis[a] = {0.1f + f,
                     1.1f + f,
                     2.2f + f,
                     3.3f + f,
                     a == 1 ? nan_f : 4.4f + f,
                     5.5f + f,
                     static_cast<uint16_t>(49 + 100 * a),
                     0.7f + f};
    }
    r.segments = 51;
    r.health_status = 3;
    r.notice_mask = 0x0123;
    r.reference_revision = 77;
    r.baseline_revision = 78;
    for (size_t i = 0; i < r.deviation.size(); ++i) {
        r.deviation[i] = i == 4 ? nan_f : 0.05f * static_cast<float>(i + 1) - 0.2f;
    }
    r.carrier_low_hz = 2000;
    r.carrier_high_hz = 4000;
    r.envelope_rms = 0.123f;
    r.repetition_hz = nan_f;
    r.evidence = 2;
    r.verdict = 4;
    r.bands = cycle::machine_bands;
    for (size_t a = 0; a < 3; ++a) {
        for (size_t b = 0; b < cycle::max_bands; ++b) {
            r.band_rms[a][b] = 0.01f * static_cast<float>(1 + b + 10 * a);
        }
    }
    return r;
}

void check_same_record(const cycle::Result &d, const cycle::Result &e)
{
    CHECK_EQ(d.config_number, e.config_number);
    CHECK_EQ(d.sequence, e.sequence);
    CHECK(d.first_index == e.first_index);
    CHECK(d.done_us == e.done_us);
    CHECK_EQ(d.kind, e.kind);
    CHECK_EQ(d.flags, e.flags);
    CHECK_EQ(d.algorithm, e.algorithm);
    CHECK_EQ(d.node_id, e.node_id);
    CHECK_EQ(d.firmware_version, e.firmware_version);
    CHECK_EQ(d.boot_id, e.boot_id);
    CHECK_EQ(d.cycle_number, e.cycle_number);
    CHECK_EQ(d.config_id, e.config_id);
    CHECK_EQ(d.utc_s, e.utc_s);
    CHECK_EQ(d.utc_age_s, e.utc_age_s);
    CHECK_EQ(d.window_samples, e.window_samples);
    CHECK_BITS(d.sensor_rate_hz, e.sensor_rate_hz);
    CHECK_EQ(d.fft_size, e.fft_size);
    CHECK_EQ(d.velocity_fft_size, e.velocity_fft_size);
    CHECK_EQ(d.range_g, e.range_g);
    CHECK_EQ(d.quality, e.quality);
    CHECK_EQ(d.clipped_samples, e.clipped_samples);
    CHECK_EQ(d.lost_blocks, e.lost_blocks);
    CHECK_EQ(d.bus_errors, e.bus_errors);
    CHECK_BITS(d.speed_rpm, e.speed_rpm);
    CHECK_BITS(d.speed_variation_pct, e.speed_variation_pct);
    CHECK_BITS(d.load, e.load);
    CHECK_EQ(d.load_unit, e.load_unit);
    CHECK_EQ(d.operating_state, e.operating_state);
    CHECK_EQ(d.state_map_version, e.state_map_version);
    CHECK_BITS(d.temperature_c, e.temperature_c);
    CHECK_EQ(d.battery_mv, e.battery_mv);
    CHECK_EQ(d.state_of_charge, e.state_of_charge);
    for (size_t a = 0; a < 3; ++a) {
        CHECK_BITS(d.axis[a].mean, e.axis[a].mean);
        CHECK_BITS(d.axis[a].rms, e.axis[a].rms);
        CHECK_BITS(d.axis[a].peak, e.axis[a].peak);
        CHECK_BITS(d.axis[a].crest, e.axis[a].crest);
        CHECK_BITS(d.axis[a].kurtosis, e.axis[a].kurtosis);
        CHECK_BITS(d.axis[a].velocity_rms_mm_s, e.axis[a].velocity_rms_mm_s);
        CHECK_EQ(d.axis[a].strongest_bin, e.axis[a].strongest_bin);
        CHECK_BITS(d.axis[a].strongest_amplitude, e.axis[a].strongest_amplitude);
    }
    CHECK_EQ(d.segments, e.segments);
    CHECK_EQ(d.health_status, e.health_status);
    CHECK_EQ(d.notice_mask, e.notice_mask);
    CHECK_EQ(d.reference_revision, e.reference_revision);
    CHECK_EQ(d.baseline_revision, e.baseline_revision);
    for (size_t i = 0; i < d.deviation.size(); ++i) {
        CHECK_BITS(d.deviation[i], e.deviation[i]);
    }
    CHECK_EQ(d.carrier_low_hz, e.carrier_low_hz);
    CHECK_EQ(d.carrier_high_hz, e.carrier_high_hz);
    CHECK_BITS(d.envelope_rms, e.envelope_rms);
    CHECK_BITS(d.repetition_hz, e.repetition_hz);
    CHECK_EQ(d.evidence, e.evidence);
    CHECK_EQ(d.verdict, e.verdict);
    CHECK_EQ(d.bands.id, e.bands.id);
    CHECK_EQ(d.bands.count, e.bands.count);
    for (size_t edge = 0; edge <= e.bands.count; ++edge) {
        CHECK_EQ(d.bands.edges_hz[edge], e.bands.edges_hz[edge]);
    }
    for (size_t a = 0; a < 3; ++a) {
        for (size_t b = 0; b < e.bands.count; ++b) {
            CHECK_BITS(d.band_rms[a][b], e.band_rms[a][b]);
        }
    }
}

// Sets the length field and the CRC after an edit of the payload.
void reseal(std::vector<uint8_t> &f)
{
    const size_t payload = f.size() - frames::envelope_bytes;
    f[2] = static_cast<uint8_t>(payload >> 8);
    f[3] = static_cast<uint8_t>(payload);
    const uint16_t crc = frames::crc16(f.data() + 1, f.size() - 4);
    f[f.size() - 3] = static_cast<uint8_t>(crc >> 8);
    f[f.size() - 2] = static_cast<uint8_t>(crc);
}

cycle::DecodeError decode(const std::vector<uint8_t> &f, cycle::Result &out)
{
    return cycle::decode_frame(f.data(), f.size(), out);
}

void frame_round_trip()
{
    std::puts("10. cycle frame: layout, round trip, errors, longer fixed part");
    constexpr size_t body = 4 + frames::header_bytes;  // frame offset of the body
    const cycle::Result r = make_record();
    const std::vector<uint8_t> f = encode(r);
    CHECK_EQ(f.size(), 7 + 24 + 236 + 2 + 2 * 5 + 4 * 12);
    CHECK_EQ(f.size(), 327);
    CHECK_EQ(f[0], frames::prefix);
    CHECK_EQ(f[1], 0xE7);
    CHECK_EQ((f[2] << 8) | f[3], 327 - 7);
    CHECK_EQ(f.back(), frames::suffix);
    // CRC of this record from the encoder before the optional sections (commit 7e9ef76): the
    // frame without a section keeps every byte.
    CHECK_EQ((f[324] << 8) | f[325], 0xF5F3);
    CHECK_EQ(f[body + 0], cycle::layout_version);
    CHECK_EQ(f[body + 1], 3);
    CHECK_EQ((f[body + 2] << 8) | f[body + 3], 236);
    CHECK_EQ(f[body + 236], 1);                            // band set
    CHECK_EQ(f[body + 237], 4);                            // band count
    CHECK_EQ((f[body + 238] << 8) | f[body + 239], 10);    // first edge
    CHECK_EQ((f[body + 246] << 8) | f[body + 247], 4500);  // last edge
    CHECK_EQ(f[4 + 8], 0x11);                              // first_index, big-endian
    std::vector<uint8_t> small(326);
    CHECK_EQ(cycle::encode_frame(r, small.data(), small.size()), 0);

    cycle::Result d;
    CHECK_EQ(decode(f, d), cycle::DecodeError::none);
    check_same_record(d, r);

    // Errors leave the output untouched.
    cycle::Result untouched;
    untouched.sequence = 999;

    std::vector<uint8_t> bad = f;
    bad[100] ^= 0x01;
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::crc);

    bad = f;
    bad[1] = static_cast<uint8_t>(frames::Type::stats);
    reseal(bad);
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::type);

    bad = f;
    bad.erase(bad.end() - 7, bad.end() - 3);  // last band value
    reseal(bad);
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::length);

    bad = f;
    bad.resize(body + 100);
    bad.push_back(0);
    bad.push_back(0);
    bad.push_back(frames::suffix);
    reseal(bad);
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::length);

    bad = f;
    bad.pop_back();
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::envelope);

    bad = f;
    bad[body + 0] = 2;
    reseal(bad);
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::layout);

    bad = f;
    bad[body + 3] = 200;
    reseal(bad);
    CHECK_EQ(decode(bad, untouched), cycle::DecodeError::layout);
    CHECK_EQ(untouched.sequence, 999);

    // A later layout with 4 more bytes in the fixed part: the bands still decode.
    std::vector<uint8_t> longer = f;
    longer.insert(longer.begin() + body + 236, 4, 0xEE);
    longer[body + 2] = 0;
    longer[body + 3] = 240;
    reseal(longer);
    cycle::Result l;
    CHECK_EQ(decode(longer, l), cycle::DecodeError::none);
    check_same_record(l, r);
}

// ---------------------------------------------------------------------------------------------
// 11. Compact status.

uint16_t be16(const std::array<uint8_t, cycle::status_bytes> &s, size_t offset)
{
    return static_cast<uint16_t>((s[offset] << 8) | s[offset + 1]);
}

void compact_status()
{
    std::puts("11. compact status: layout, scaling, saturation, not available");
    cycle::Result r;
    r.verdict = 4;
    r.flags = 0x0102;
    r.cycle_number = 0x12345;
    r.operating_state = 7;
    r.quality = 2;
    r.state_of_charge = 55;
    r.axis[0].velocity_rms_mm_s = 1.234f;
    r.axis[1].velocity_rms_mm_s = nan_f;
    r.axis[2].velocity_rms_mm_s = -1.0f;
    r.axis[0].rms = 0.5f;
    r.axis[1].rms = 1e9f;
    r.axis[2].rms = 12.34f;
    r.axis[0].peak = 0.75f;
    r.axis[0].kurtosis = 3.0f;
    r.axis[1].kurtosis = nan_f;
    r.envelope_rms = 0.042f;
    r.deviation[0] = 0.1f;
    r.deviation[4] = -0.25f;
    r.deviation[8] = 0.2f;
    r.config_id = 0xDEADBEEF;
    const auto s = cycle::encode_status(r);
    CHECK_EQ(s.size(), 45);
    CHECK_EQ(s[0], 1);
    CHECK_EQ(s[1], 4);
    CHECK_EQ(be16(s, 2), 0x0102);
    CHECK_EQ(be16(s, 4), 0x2345);
    CHECK_EQ(s[6], 7);
    CHECK_EQ(s[7], 2);
    CHECK_EQ(be16(s, 8), 0xFFFF);   // speed NaN
    CHECK_EQ(be16(s, 10), 0x7FFF);  // load NaN
    CHECK_EQ(s[12], 55);
    CHECK_EQ(be16(s, 13), 123);
    CHECK_EQ(be16(s, 15), 0xFFFF);
    CHECK_EQ(be16(s, 17), 0);
    CHECK_EQ(be16(s, 19), 50);
    CHECK_EQ(be16(s, 21), 65534);  // saturated, not the NaN marker
    CHECK_EQ(be16(s, 23), 1234);
    CHECK_EQ(be16(s, 25), 75);
    CHECK_EQ(be16(s, 31), 300);  // kurtosis 3.0 in 0.01 steps
    CHECK_EQ(be16(s, 33), 0xFFFF);
    CHECK_EQ(be16(s, 37), 42);
    // Largest |deviation| -0.25 = -25 % in 0.1 % steps.
    CHECK_EQ(static_cast<int16_t>(be16(s, 39)), -250);
    CHECK_EQ(s[41], 0xDE);
    CHECK_EQ(s[42], 0xAD);
    CHECK_EQ(s[43], 0xBE);
    CHECK_EQ(s[44], 0xEF);

    cycle::Result q;
    q.speed_rpm = 1500.0f;
    q.load = -1.5f;
    const auto t = cycle::encode_status(q);
    CHECK_EQ(be16(t, 8), 7500);                         // 0.2 rpm steps
    CHECK_EQ(static_cast<int16_t>(be16(t, 10)), -150);  // 0.01 steps
    CHECK_EQ(be16(t, 39), 0x7FFF);                      // no deviation available
    CHECK_EQ(t[12], 255);                               // state of charge unknown
}

}  // namespace

int main()
{
    resampler_dc_and_bookkeeping();
    resampler_passband_and_stopband();
    moments_against_direct();
    std::puts("4. FFT against a naive DFT");
    fft_against_dft(4);
    fft_against_dft(64);
    fft_against_dft(2048);
    fft_against_dft(4096);
    fft_against_dft(8192);
    fft_against_dft(16384);  // the velocity spectrum
    welch_sine_and_noise();
    welch_velocity();
    band_edges();
    processor_end_to_end();
    frame_round_trip();
    compact_status();
    std::printf("%d checks, %d failures\n", checks, failures);
    if (failures != 0) {
        std::puts("cycle tests FAILED");
        return 1;
    }
    std::puts("11 cycle test groups passed");
    return 0;
}
