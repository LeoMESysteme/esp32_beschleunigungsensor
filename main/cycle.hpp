#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <vector>

#include "moments.hpp"
#include "resampler.hpp"
#include "signal_check.hpp"
#include "welch.hpp"

// Cycle processor: raw sensor samples of one measurement cycle in, one cycle result out.
// Portable: the PC replay uses it today, the firmware from the interval mode on.
// Definitions and frame layout: docs/firmware/zyklusergebnis.md.
namespace cycle {

inline constexpr float not_available = std::numeric_limits<float>::quiet_NaN();
inline constexpr uint8_t layout_version = 1;
inline constexpr uint16_t algorithm_revision = 1;
inline constexpr size_t max_bands = 8;

enum class Kind : uint8_t { interval = 0, shadow = 1, command = 2, replay = 3 };

// Flags of section A.
namespace flag {
inline constexpr uint16_t utc_valid = 1U << 0;
inline constexpr uint16_t rate_measured = 1U << 1;
inline constexpr uint16_t speed_valid = 1U << 2;
inline constexpr uint16_t load_valid = 1U << 3;
inline constexpr uint16_t state_steady = 1U << 4;
inline constexpr uint16_t health_reference = 1U << 5;
inline constexpr uint16_t learning = 1U << 6;
inline constexpr uint16_t envelope_valid = 1U << 7;
inline constexpr uint16_t window_short = 1U << 8;
inline constexpr uint16_t speed_test = 1U << 9;  // generated pulses, not a machine
}  // namespace flag

// Quality bits of section A; 0 is a good window.
namespace quality {
inline constexpr uint8_t gap = 1U << 0;
inline constexpr uint8_t saturation = 1U << 1;
inline constexpr uint8_t capture_error = 1U << 2;
}  // namespace quality

struct BandSet {
    uint8_t id;
    uint8_t count;
    std::array<uint16_t, max_bands + 1> edges_hz;
};

// Band set 1, "machine", as the D3 band values.
inline constexpr BandSet machine_bands{1, 4, {10, 200, 1000, 2400, 4500}};

struct Config {
    // 10 kHz samples in the window. 106,496 = 4096 + 50 * 2048 = 16384 + 11 * 8192, so both
    // Welch sums cover the window completely: 51 and 12 segments.
    uint32_t window_samples = 106496;
    // Outputs before the window, at least one filter length (135 inputs, 51 outputs), so a
    // restarted resampler gives the same window as the running stream.
    uint32_t preroll_outputs = 64;
    uint16_t fft_size = 4096;
    uint16_t velocity_fft_size = 16384;
    uint16_t velocity_low_hz = 10;
    uint16_t velocity_high_hz = 1000;
    BandSet bands = machine_bands;
};

struct AxisFeatures {
    float mean;
    float rms;
    float peak;
    float crest;
    float kurtosis;  // not excess: a Gaussian signal gives 3
    float velocity_rms_mm_s;
    uint16_t strongest_bin;
    float strongest_amplitude;
};

// Optional section 1, "bearing": the diagnosis of one bearing from this window. Plain values as
// they are on the wire; add_bearing() in cycle_bearing.hpp fills them from the bearing core.
inline constexpr size_t max_bearings = 2;
inline constexpr size_t bearing_components = 4;  // BPFO, BPFI, BSF, FTF
inline constexpr uint16_t bearing_rules_revision = 1;

namespace line_status {
inline constexpr uint8_t not_scored = 0;
inline constexpr uint8_t clear = 1;
inline constexpr uint8_t hint = 2;     // rolling element or cage: worth a look, never an alarm
inline constexpr uint8_t suspect = 3;  // outer or inner race
}  // namespace line_status

namespace bearing_method {
inline constexpr uint16_t shaft_locked_removed = 1U << 0;
}  // namespace bearing_method

inline constexpr uint8_t owner_none = 255;
inline constexpr uint8_t owner_shaft = 254;
inline constexpr uint8_t confidence_unknown = 255;

struct BearingLine {
    float order = not_available;  // in shaft orders
    float score_db = not_available;
    uint8_t confidence_pct = confidence_unknown;
    uint8_t status = line_status::not_scored;
    uint8_t owner = owner_none;  // component or owner_shaft whose pattern the line belongs to
};

struct BearingAxis {
    uint8_t axis = 0;             // 0 X, 1 Y, 2 Z
    uint8_t state = 2;            // bearing::State: 0 ok, 1 degraded, 2 invalid
    uint8_t reason = 0;           // bearing::Reason
    uint8_t signal_problems = 0;  // bits of signal_check::problem
    uint16_t revolutions = 0;
    uint16_t repaired_pulses = 0;
    std::array<BearingLine, bearing_components> lines{};
};

struct BearingSection {
    uint8_t number = 0;  // which bearing of the measuring point, different in every section
    uint16_t method = 0;
    uint16_t rules_revision = bearing_rules_revision;
    uint16_t pulses_per_rev = 0;
    uint16_t rolling_elements = 0;
    uint16_t band_low_hz = 0;
    uint16_t band_high_hz = 0;
    float ball_mm = not_available;
    float pitch_mm = not_available;
    float angle_deg = not_available;
    uint8_t axis_count = 0;
    std::array<BearingAxis, 3> axes{};
};

// One cycle result, sections A to G of the documentation plus the common frame header and the
// optional sections. The processor fills the window, quality counters of the samples, features,
// spectrum and bands; the caller fills identity, time, operating state and the references.
struct Result {
    // Common header.
    uint32_t config_number = 0;
    uint32_t sequence = 0;
    uint64_t first_index = 0;  // first 10 kHz sample of the window in its session
    uint64_t done_us = 0;      // uptime when the window was complete

    // A. Identity, window and quality.
    Kind kind = Kind::interval;
    uint16_t flags = 0;
    uint16_t algorithm = algorithm_revision;
    uint32_t node_id = 0;
    uint32_t firmware_version = 0;
    uint32_t boot_id = 0;
    uint32_t cycle_number = 0;
    uint32_t config_id = 0;
    // Window start. With flag::utc_valid UTC, otherwise the node's own clock since power-on,
    // which runs on in deep sleep; 0 without either.
    uint32_t utc_s = 0;
    uint32_t utc_age_s = 0xFFFFFFFF;
    uint32_t window_samples = 0;
    float sensor_rate_hz = 80000.0f / 3.0f;  // nominal, 26,666.67 Hz
    uint16_t fft_size = 0;
    uint16_t velocity_fft_size = 0;
    uint8_t range_g = 0;
    uint8_t quality = 0;
    uint16_t clipped_samples = 0;
    uint16_t lost_blocks = 0;
    uint16_t bus_errors = 0;

    // B. Operating state.
    float speed_rpm = not_available;
    float speed_variation_pct = not_available;
    float load = not_available;
    uint8_t load_unit = 0;
    uint8_t operating_state = 255;
    uint16_t state_map_version = 0;
    float temperature_c = not_available;
    uint16_t battery_mv = 0;
    uint8_t state_of_charge = 255;

    // C and D. Features and spectrum summary.
    std::array<AxisFeatures, 3> axis{};
    uint16_t segments = 0;

    // E. Health reference.
    uint8_t health_status = 0;
    uint16_t notice_mask = 0;
    uint32_t reference_revision = 0;
    uint32_t baseline_revision = 0;
    std::array<float, 9> deviation{not_available, not_available, not_available,
                                   not_available, not_available, not_available,
                                   not_available, not_available, not_available};

    // F. Envelope, bearing and verdict.
    uint16_t carrier_low_hz = 0;
    uint16_t carrier_high_hz = 0;
    float envelope_rms = not_available;
    float repetition_hz = not_available;
    uint8_t evidence = 0;
    uint8_t verdict = 0;

    // G. Bands, band RMS in m/s^2 per axis.
    BandSet bands{};
    std::array<std::array<float, max_bands>, 3> band_rms{};

    // Optional sections. Without a bearing the frame ends after the bands.
    uint8_t bearing_count = 0;
    std::array<BearingSection, max_bearings> bearings{};
    // Decoder only: sections with an unknown ID or version that were skipped.
    uint8_t skipped_sections = 0;
    // Decoder only: valid bearing sections beyond max_bearings. They are checked, not kept.
    uint8_t extra_bearings = 0;
};

// Turns `result` into the report of a cycle without a measurement: no window and every
// measured value not available. sensor_failed sets quality::capture_error, otherwise the
// machine was not in its operating range. Identity, time and operating state stay.
void mark_not_measured(Result &result, bool sensor_failed);

// Allocates about 890 KB on construction, most of it for the 16384-point velocity Welch sum,
// and runs the FFTs inside feed(). On the node it needs PSRAM and a task without a real-time
// deadline (interval mode computes after the measurement). A shadow cycle in the capture task
// would have to spread the FFTs over several blocks, as spectrum.cpp does. The resampler uses
// the plain dot product, so a restarted cycle equals the running stream bit for bit.
class Processor {
public:
    explicit Processor(const Config &config = Config{});
    Processor(const Processor &) = delete;  // the accumulators refer to fft_block_
    Processor &operator=(const Processor &) = delete;

    const Config &config() const
    {
        return config_;
    }

    // Starts a cycle. first_input is the session index of the first sensor sample that will
    // be fed; it sets the resampler phase.
    void begin(float m_s2_per_count, uint64_t first_input = 0);
    // Feeds raw counts X, Y, Z per sample. Feed whole 64-sample blocks: the moment sums are
    // flushed after every call, as in the firmware. Samples after the window are ignored.
    void feed(const std::array<int16_t, 3> *samples, size_t count);
    // Feeds one block in the sensor's byte order (little-endian i16 X, Y, Z per sample).
    void feed_bytes(const uint8_t *bytes, size_t samples);

    bool complete() const
    {
        return in_window_ == config_.window_samples;
    }
    uint64_t window_first_index() const
    {
        return window_first_;
    }
    // Fitness of one axis for a diagnosis, over the sensor samples of the window. Its problem
    // bits go into the bearing section. reference_rms_counts: learned healthy RMS in the same
    // range, or 0.
    signal_check::Report signal_report(size_t axis, double reference_rms_counts = 0.0) const
    {
        return signal_[axis].finish(reference_rms_counts);
    }
    // Copies the window of the chosen axes times `scale` while it is computed, for the bearing
    // core: one buffer of window_samples values per axis, nullptr for an axis nobody needs.
    // Call before begin(). The buffers stay the caller's.
    void keep_samples(const std::array<float *, 3> &buffers, float scale)
    {
        kept_ = buffers;
        kept_scale_ = scale;
    }
    // Fills the computed fields of `out`. Before complete() the window is marked short.
    void finish(Result &out) const;

private:
    void push_output(const std::array<float, 3> &value);

    Config config_;
    processing::Resampler resampler_;
    processing::FftBlock fft_block_;
    processing::WelchAccumulator welch_;
    processing::WelchAccumulator velocity_welch_;
    std::array<processing::MomentAccumulator, 3> moments_{};
    std::array<signal_check::AxisCheck, 3> signal_{};
    std::array<float *, 3> kept_{};
    float kept_scale_ = 1.0f;
    float scale_ = 0.0f;
    uint64_t window_first_ = 0;
    uint32_t in_window_ = 0;
    uint32_t clipped_ = 0;
};

}  // namespace cycle
