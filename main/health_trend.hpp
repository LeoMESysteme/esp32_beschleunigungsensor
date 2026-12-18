#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace health_trend {

inline constexpr size_t features = 3;
inline constexpr size_t channels = 3 * features;
inline constexpr uint32_t min_learned = 30;
inline constexpr uint32_t max_learned = 86400;
inline constexpr int32_t q8 = 256;

using Values = std::array<float, channels>;  // X/Y/Z, each RMS, peak, kurtosis

enum class Quality : uint8_t { good, gap, saturation, capture_error };

struct Window {
    Values values{};
    Quality quality = Quality::good;
};

// Candidate fitting needs a good window with all nine values finite.
bool usable(const Window &window);

struct Provenance {
    uint32_t full_scale_g;
    uint32_t sensor_definition;   // Identifies the sensor and its measurement configuration.
    uint32_t feature_definition;  // Identifies units, rate, window and feature definitions.
    uint32_t mount_version;       // Reserved for a mounting-point revision; 0 is a placeholder.

    bool operator==(const Provenance &) const = default;
};

struct Parameters {
    // Q8 scale units; cusum_h is in Q8 scale units times windows.
    int32_t limit = 4 * q8;
    int32_t clip = 8 * q8;
    int32_t allowance = 4 * q8;
    int32_t cusum_h = 120 * q8;
    uint16_t minimum_windows = 1;  // Consecutive usable threshold crossings.
    uint8_t ewma_shift = 8;
    bool falls = true;
    std::array<float, features> scale_rel{0.05f, 0.05f, 0.05f};  // RMS, peak, kurtosis
};

struct ChannelReference {
    float center;
    float spread;
    float lo;
    float hi;
    float scale;
    int32_t bias;  // Mean clipped deviation in Q8, truncated toward zero.
};

struct Reference {
    uint32_t revision;
    uint32_t learned_windows;
    Provenance provenance;
    Parameters parameters;
    float upper_quantile;
    std::array<ChannelReference, channels> channel;
};

// Fit a candidate to a separate healthy run. Skips whole unusable rows. The caller supplies one
// float of scratch per usable window, and checks the run before explicitly approving the result.
// On failure, out is unchanged. No capture history lives in the detector.
bool fit_reference(std::span<const Window> windows, std::span<float> scratch, Provenance provenance,
                   uint32_t revision, const Parameters &parameters, Reference &out,
                   float upper_quantile = 0.99f);

struct Trend {
    int32_t accumulator;
    int32_t up;
    int32_t down;
    uint32_t up_windows;
    uint32_t down_windows;
};

enum class Direction : int8_t { fall = -1, none = 0, rise = 1 };
enum class Edge : uint8_t { start, end };
inline constexpr uint8_t by_ewma = 1;
inline constexpr uint8_t by_cusum = 2;

struct Notice {
    uint32_t window;
    uint32_t start_window;
    float change;  // Signed fractional change from the reference at start; NaN for center 0.
    uint8_t channel;
    Direction direction;
    Edge edge;
    uint8_t causes;
};

struct Notices {
    std::array<Notice, channels> items{};
    size_t count = 0;

    const Notice *begin() const
    {
        return items.data();
    }
    const Notice *end() const
    {
        return begin() + count;
    }
    size_t size() const
    {
        return count;
    }
    bool empty() const
    {
        return count == 0;
    }
    const Notice &front() const
    {
        return items.front();
    }
};

struct CheckpointPosition {
    uint64_t capture_epoch;
    uint32_t window;  // Last window supplied to step(), including a paused window.
};

// Versioned little-endian records with a trailing CRC-32, independent of struct padding.
using ReferenceBytes = std::array<uint8_t, 4 * (17 + features + 6 * channels)>;
using CheckpointBytes = std::array<uint8_t, 4 * (7 + 10 * channels)>;

class Detector {
public:
    explicit Detector(Provenance current);

    // Invalidate the approval and clear the trend when measurement settings change.
    void set_provenance(Provenance current);
    bool approve(const Reference &candidate);
    void discard();
    void reset_trend();
    const Reference *reference() const;
    std::array<Trend, channels> trend() const;

    // Call once per window in increasing window order. When an epoch ends, reset the trend
    // before feeding the next one. Bad window quality pauses all channels. A non-finite
    // feature in an otherwise good window pauses only its channel.
    Notices step(const Window &window, uint32_t number);

    // Load only trusted, previously approved records. Reference-only restore starts a fresh
    // trend. The caller manages the epoch and window sequence.
    bool save_reference(ReferenceBytes &out) const;
    bool load_reference(std::span<const uint8_t> bytes);
    bool save_checkpoint(CheckpointBytes &out, CheckpointPosition position) const;
    // Keep the approved reference. On success, resume its trend after last_window.
    // On failure, start a fresh trend and leave last_window unchanged.
    bool load_checkpoint(std::span<const uint8_t> bytes, uint64_t capture_epoch,
                         uint32_t &last_window);

private:
    struct ChannelState {
        Trend trend;
        int32_t consecutive;  // Signed count; sign is the pending direction.
        uint32_t start_window;
        int32_t magnitude;  // Unsigned size in Q8 stored in an int32.
        Direction active;
        uint8_t causes;
    };

    static bool valid_state(const ChannelState &state, const ChannelReference &reference,
                            const Parameters &parameters);

    Provenance current_;
    Reference reference_{};
    Values inv_{};
    std::array<ChannelState, channels> state_{};
};

}  // namespace health_trend
