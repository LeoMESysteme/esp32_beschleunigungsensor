#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "large_vector.hpp"

// Portable FFT and Welch accumulator for three axes. Used by the cycle processor and the PC
// replay. The firmware's 1 s spectrum (spectrum.cpp) uses ESP-DSP with the same conventions;
// the replay compares both on recordings. scripts/window_stats.py is the reference model.
namespace processing {

// Complex FFT of up to 1024 points with its tables and two buffers, 22 KB. On the node it has to
// lie in internal RAM: that is what makes the long transforms fast.
class FftBlock {
public:
    static constexpr size_t max_points = 1024;
    using Buffer = std::array<float, 2 * max_points>;

    FftBlock();
    // Where the transform of `points` values expects value i, as an index of a complex value.
    size_t place(size_t i, size_t points) const
    {
        return reversed_[i] / (max_points / points);
    }
    // In place, from the order of place() to the natural order.
    void run(float *data, size_t points) const;

    alignas(16) std::array<Buffer, 2> buffers;

private:
    std::array<float, max_points> twiddles_;  // cos, -sin of 2*pi*k/1024 for k < 512
    std::array<uint16_t, max_points> reversed_;
};

// Power spectrum of n real values, n a power of two from 4 to 16384.
//
// The even and odd samples form n / 2 complex values. A long transform is split into 2, 4 or 8
// parts of at most 1024 values: the first pass joins values that lie far apart, then every part
// is transformed in the FftBlock. Measured on the ESP32-S3, the arithmetic is a small share and
// the PSRAM the large one, so every long buffer is read and written once and in order. For the
// same reason the sums stay in the order in which the parts deliver them, see index().
//
// Twiddles are computed in double and stored as float, like ESP-DSP's tables.
class PowerFft {
public:
    static constexpr size_t max_size = 16 * FftBlock::max_points;

    PowerFft(size_t n, FftBlock &block);
    size_t size() const
    {
        return n_;
    }
    size_t bins() const
    {
        return n_ / 2 + 1;
    }
    // Position of a bin in the sums.
    size_t index(size_t bin) const
    {
        return bin == n_ / 2 ? bin : bin % parts_ * points_ + bin / parts_;
    }
    // Transforms samples[(first + i) % n] * window[i] and adds |X|^2 of all bins to `sums`.
    void add_power(const float *samples, size_t first, const float *window, float *sums);

private:
    template <size_t Parts>
    void first_pass(const float *samples, size_t first, const float *window);
    void load(size_t part, float *to) const;
    void add_pair(size_t part, float *sums) const;

    size_t n_;
    size_t points_;  // per part
    size_t parts_;   // 1, 2, 4 or 8
    FftBlock *block_;
    LargeVector<float> work_;   // the parts after the first pass
    LargeVector<float> join_;   // cos, -sin of 2*pi*k/(n/2) for k < points_
    LargeVector<float> split_;  // cos, -sin of 2*pi*k/(2*points_) for k < points_
};

// Welch power sums with a periodic Hann window, segments of fft_size advanced by hop.
// A segment is taken when the sample with count c is pushed, c >= fft_size and
// (c - fft_size) % hop == 0, where c counts the samples from the alignment origin, this one
// included. The firmware aligns to the session start; the cycle to its window start.
class WelchAccumulator {
public:
    // The block is only used inside push(), so accumulators of one task can share it.
    WelchAccumulator(size_t fft_size, size_t hop, FftBlock &block);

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
        return fft_.bins();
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

    PowerFft fft_;
    size_t hop_;
    LargeVector<float> hann_;
    double hann_sum_ = 0.0;
    double hann_square_sum_ = 0.0;
    std::array<LargeVector<float>, 3> ring_;
    size_t pos_ = 0;
    uint64_t next_segment_ = 0;                // count of the next segment, 0 not known yet
    std::array<LargeVector<float>, 3> power_;  // in the order of fft_.index()
    uint16_t segments_ = 0;
};

// Bin of a band edge: ceil(hz * fft_size / rate), the rule of the D3 band values.
size_t edge_bin(double hz, size_t fft_size, double rate_hz);

}  // namespace processing
