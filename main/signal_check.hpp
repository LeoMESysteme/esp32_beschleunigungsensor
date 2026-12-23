#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

// Is a measurement cycle fit for a diagnosis? One pass over the raw counts of one axis at the
// sensor rate, before the resampler, where a rail and a repeated sample are exact. Port of
// usable_cycle() in tools/research/detection_improvements/ext_checks.py with its limits.
// Portable, no heap. Rules, evidence and what they miss: docs/firmware/bearing-core.md.
namespace signal_check {

// Bits of Report::problems, 0 is a usable signal.
namespace problem {
inline constexpr uint8_t too_short = 1U << 0;  // fewer than min_samples
inline constexpr uint8_t flat = 1U << 1;       // not a single change
inline constexpr uint8_t clipped = 1U << 2;
inline constexpr uint8_t dropout = 1U << 3;    // a held value
inline constexpr uint8_t low_level = 1U << 4;  // far below the learned healthy level
inline constexpr uint8_t knock = 1U << 5;      // one event dominates the window
}  // namespace problem

inline constexpr double sensor_rate_hz = 80'000.0 / 3.0;
inline constexpr uint32_t min_samples = 100;
inline constexpr double clip_level = 0.98;  // of the full scale of 32768 counts
inline constexpr double clip_share = 5e-4;  // more than this share of the samples
inline constexpr double dropout_seconds = 0.003;
inline constexpr double low_ratio = 0.3;  // of the learned RMS
inline constexpr double block_seconds = 0.05;
inline constexpr double knock_ratio = 6.0;   // largest over median block peak
inline constexpr uint32_t knock_blocks = 3;  // at most this many blocks reach half of it
inline constexpr uint32_t min_knock_blocks = 8;

inline constexpr uint32_t block_samples =
    static_cast<uint32_t>(block_seconds * sensor_rate_hz + 0.5);
inline constexpr uint32_t dropout_samples =
    static_cast<uint32_t>(dropout_seconds * sensor_rate_hz + 0.5);
// 11 s at the sensor rate. The cycle window has 10.65 s, 213 blocks.
inline constexpr size_t max_blocks = 220;
inline constexpr uint32_t max_samples = max_blocks * block_samples;

struct Report {
    uint8_t problems = 0;
    uint32_t samples = 0;
    uint32_t clipped = 0;
    uint32_t longest_run = 0;  // equal samples in a row, 0 without a repeated one
    uint32_t blocks = 0;       // that reach half of the largest block peak
    double rms_counts = 0.0;   // without the mean, so without gravity
    double peak_ratio = 0.0;   // largest over median block peak

    bool usable() const
    {
        return problems == 0;
    }
};

class AxisCheck {
public:
    void begin();
    // Samples after max_samples are ignored by all rules.
    void add(int16_t count)
    {
        add(&count, 1, 1);
    }
    // Every `stride`-th value, `length` of them.
    void add(const int16_t *counts, size_t length, size_t stride);
    // reference_rms_counts: learned healthy RMS of this axis in the same range, 0 for none.
    Report finish(double reference_rms_counts = 0.0) const;

private:
    struct Block {
        int16_t min;
        int16_t max;
    };

    std::array<Block, max_blocks> blocks_;
    int64_t sum_ = 0;
    int64_t squares_ = 0;
    uint32_t samples_ = 0;
    uint32_t clipped_ = 0;
    uint32_t run_ = 0;
    uint32_t longest_run_ = 0;
    uint32_t in_block_ = 0;
    uint32_t block_ = 0;
    int16_t previous_ = 0;
};

// Text of one problem bit, as in the Python prototype.
const char *problem_text(uint8_t bit);

}  // namespace signal_check
