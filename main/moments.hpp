#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>

// Moment sums and the statistics of one window. Portable: the firmware (processing.cpp) and
// the PC replay (host tools) use this code. scripts/window_stats.py is the reference model.
namespace processing {

struct AxisStats {
    float mean;
    float min;
    float max;
    float rms;
    float peak;
    float kurtosis;  // NaN for a window without variance
};

// Moment sums of (y - reference) for one axis. The reference is the first sample of the
// window, so the central moments do not cancel against the 1 g offset. Short float sums per
// block are flushed into double sums, because double arithmetic is emulated on the ESP32-S3.
// The flush points change the result in the last bits: flush after every 64-sample input
// block, as the firmware does.
struct MomentAccumulator {
    float reference;
    float min;
    float max;
    std::array<float, 4> partial;
    std::array<double, 4> total;

    void begin(float value)
    {
        reference = min = max = value;
        partial = {};
        total = {};
    }

    void add(float value)
    {
        min = std::min(min, value);
        max = std::max(max, value);
        const float d = value - reference;
        const float d2 = d * d;
        partial[0] += d;
        partial[1] += d2;
        partial[2] += d2 * d;
        partial[3] += d2 * d2;
    }

    void flush()
    {
        for (size_t power = 0; power < total.size(); ++power) {
            total[power] += partial[power];
        }
        partial = {};
    }

    // n is the number of samples added since begin(). Call flush() first.
    AxisStats finish(double n) const
    {
        const double mu = total[0] / n;
        const double e2 = total[1] / n;
        const double e3 = total[2] / n;
        const double e4 = total[3] / n;
        const double m2 = e2 - mu * mu;
        const double m4 = e4 - 4 * mu * e3 + 6 * mu * mu * e2 - 3 * mu * mu * mu * mu;
        const double mean = reference + mu;
        AxisStats stats{};
        stats.mean = static_cast<float>(mean);
        stats.min = min;
        stats.max = max;
        stats.rms = m2 > 0 ? static_cast<float>(std::sqrt(m2)) : 0.0f;
        stats.peak = static_cast<float>(std::max(max - mean, mean - min));
        stats.kurtosis =
            m2 > 0 ? static_cast<float>(m4 / (m2 * m2)) : std::numeric_limits<float>::quiet_NaN();
        return stats;
    }
};

// Statistics of consecutive windows of a fixed length over three axes.
class WindowAccumulator {
public:
    explicit WindowAccumulator(uint32_t window_samples) : window_samples_(window_samples) {}

    void reset()
    {
        in_window_ = 0;
    }
    uint32_t window_samples() const
    {
        return window_samples_;
    }
    uint32_t in_window() const
    {
        return in_window_;
    }

    // Adds one output sample. Returns true when it completed a window; the statistics are
    // then in `out`.
    bool add(const std::array<float, 3> &value, std::array<AxisStats, 3> &out)
    {
        for (size_t axis = 0; axis < value.size(); ++axis) {
            if (in_window_ == 0) {
                axes_[axis].begin(value[axis]);
            }
            axes_[axis].add(value[axis]);
        }
        if (++in_window_ < window_samples_) {
            return false;
        }
        in_window_ = 0;
        for (size_t axis = 0; axis < axes_.size(); ++axis) {
            axes_[axis].flush();
            out[axis] = axes_[axis].finish(window_samples_);
        }
        return true;
    }

    // Call once per input block.
    void flush()
    {
        for (auto &axis : axes_) {
            axis.flush();
        }
    }

private:
    uint32_t window_samples_;
    uint32_t in_window_ = 0;
    std::array<MomentAccumulator, 3> axes_{};
};

}  // namespace processing
