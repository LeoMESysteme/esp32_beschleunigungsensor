#pragma once

#include <array>
#include <cstdint>

#include "xyz_capture.hpp"

// Resamples the 26.667 kHz sensor stream to 10 kHz and computes statistics per window.
// scripts/window_stats.py is the reference model and must stay in step with this code.
namespace processing {

inline constexpr uint32_t interp = 3;
inline constexpr uint32_t decim = 8;
inline constexpr uint32_t output_rate_hz = 10000;
inline constexpr uint32_t window_samples = 10000;
// +/-2 g full scale: 0.061 mg per count.
inline constexpr float m_s2_per_count = 0.061e-3f * 9.80665f;

struct AxisStats {
    float mean;
    float min;
    float max;
    float rms;
    float peak;
    float kurtosis;  // NaN for a window without variance
};

struct WindowStats {
    uint64_t first_index;  // index of the first 10 kHz sample in the window
    uint32_t busy_us;      // processing time spent on this window
    uint32_t dropped;      // windows lost because the queue was full, since reset()
    std::array<AxisStats, 3> axis;
};

// Capture task only.
void reset();
void feed(const capture::Block &block);

// Any task.
bool latest(WindowStats &out);

// One consumer task.
const WindowStats *front();
void pop();

}  // namespace processing
