#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "large_vector.hpp"

// Portable FFT and Welch accumulator for three axes. Used by the cycle processor and the PC
// replay. The firmware's 1 s spectrum (spectrum.cpp) uses ESP-DSP with the same conventions;
// the replay compares both on recordings. scripts/window_stats.py is the reference model.
namespace processing {

// In-place radix-2 FFT of n real values, n a power of two. Leaves the bins 0 to n / 2 as re, im,
// so the buffer holds n + 2 values. Twiddles are computed in double and stored as float, like
// ESP-DSP's tables.
class RealFft {
public:
    explicit RealFft(size_t n);
    size_t size() const
    {
        return n_;
    }
    void transform(float *data) const;

private:
    void stages(float *data, size_t count, size_t first, size_t last) const;

    size_t n_;
    LargeVector<float> twiddles_;  // cos, -sin of 2*pi*k/n for k < n/2
    LargeVector<uint32_t> reversed_;
};

// Welch power sums with a periodic Hann window, segments of fft_size advanced by hop.
// A segment is taken when the sample with count c is pushed, c >= fft_size and
// (c - fft_size) % hop == 0, where c counts the samples from the alignment origin, this one
// included. The firmware aligns to the session start; the cycle to its window start.
class WelchAccumulator {
public:
    WelchAccumulator(size_t fft_size, size_t hop);

    size_t fft_size() const
    {
        return fft_.size();
    }
    size_t hop() const
    {
        return hop_;
    }
    size_t bins() const
    {
        return fft_.size() / 2 + 1;
    }
    uint16_t segments() const
    {
        return segments_;
    }

    // Forgets the samples and the sums.
    void reset();
    // Forgets the sums only, as at the end of an averaging period.
    void clear_sums();
    // `count` grows by one per call until the next reset().
    void push(const std::array<float, 3> &value, uint64_t count);

    // Mean |X|^2 of one bin over the segments.
    double mean_power(size_t axis, size_t bin) const;
    // Peak amplitude as in the SPECTRUM frame: a sine of amplitude a shows as a.
    float amplitude(size_t axis, size_t bin) const;
    // Mean square of the bins [first, end), one-sided Parseval sum: 2 / (N * sum hann^2) per
    // bin, which is 16 / (3 N^2) for the periodic Hann window. DC and Nyquist count once.
    double mean_square(size_t axis, size_t first, size_t end) const;
    // Mean square of the velocity in (m/s)^2 for the bins [first, end), bin 0 excluded.
    double velocity_mean_square(size_t axis, size_t first, size_t end, double rate_hz) const;
    // Strongest bin from bin 2 upwards, as the firmware's spectrum summary.
    size_t strongest_bin(size_t axis) const;

private:
    void transform_segment();

    RealFft fft_;
    size_t hop_;
    LargeVector<float> hann_;
    double hann_sum_ = 0.0;
    double hann_square_sum_ = 0.0;
    std::array<LargeVector<float>, 3> ring_;
    size_t pos_ = 0;
    uint64_t next_segment_ = 0;  // count of the next segment, 0 not known yet
    LargeVector<float> work_;
    std::array<LargeVector<double>, 3> power_;
    uint16_t segments_ = 0;
};

// Bin of a band edge: ceil(hz * fft_size / rate), the rule of the D3 band values.
size_t edge_bin(double hz, size_t fft_size, double rate_hz);

}  // namespace processing
