#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

// Portable bearing diagnosis of one cycle window: pulse track, envelope, envelope order
// spectrum with the shaft-locked part removed, and the package R scoring rules. Port of
// analyse(..., whole_orders="remove") in tools/research/order_analysis/analysis.py. The
// rules are written down in contract.md beside it. Accuracy, memory and the steps that
// differ from Python: docs/firmware/bearing-core.md.
//
// No heap, no ESP-IDF header. The caller provides all large buffers (class Work). The sample
// loops use float32. Double precision is left for pulse times and a few values per line.
namespace bearing {

inline constexpr double kRateHz = 10'000.0;
inline constexpr size_t kWindowSamples = 106'496;  // one cycle, 10.65 s
inline constexpr size_t kMinSamples = 1'000;
// The window edges disturb the removal of whole orders by about 1 / points. 4096 points keep
// that below 0.1 dB at 21 revolutions, where 2048 points gave 0.17 dB.
inline constexpr size_t kMinFft = 4'096;
inline constexpr size_t kMaxFft = 65'536;  // real points

enum Component : int8_t { kBpfo, kBpfi, kBsf, kFtf, kComponents };
// Owner of a line that belongs to the pattern of something else.
inline constexpr int8_t kNoOwner = -1;
inline constexpr int8_t kShaftOwner = kComponents;

// Fixed outer race, one direction of rotation.
struct Geometry {
    int balls;
    double ball_mm;
    double pitch_mm;
    double angle_deg;
};

struct Config {
    Geometry geometry;
    int pulses_per_rev;
    // The Hilbert filter is accurate from 500 to 4500 Hz, so the band must lie inside.
    double band_low_hz = 2'000.0;
    double band_high_hz = 4'000.0;
    // Configured speed range of the machine, checked for every pulse interval. 0 for none.
    double min_rpm = 0.0;
    double max_rpm = 0.0;
};

enum class State : uint8_t { kOk, kDegraded, kInvalid };

enum class Reason : uint8_t {
    kNone,
    // Python raises an exception for these two instead of returning an invalid result.
    kGeometry,
    kBand,
    kAcceleration,
    kPulseTrain,
    kPulseCoverage,
    kPulseSpacing,
    kSpeedStep,
    kRevolutions,
    kSpeedRange,
    // speed_reasons() of ext_checks.py: the speed leaves the configured range.
    kConfiguredSpeed,
    // The raw samples are not fit for a diagnosis, see Result::signal_problems.
    kSignal,
    // Not in Python: a work buffer is too small.
    kWorkBuffer,
};

// Text of the Python prototype.
const char *reason_text(Reason reason);

struct ComponentResult {
    double order = 0.0;
    float hz = 0.0f;
    float score_db = 0.0f;
    float confidence = 0.0f;
    bool suspect = false;
    int8_t owner = kNoOwner;
    // Amplitude in g of the component's own line, before any transfer by the pattern rules. No
    // rule uses it. It is the input of the healthy reference (bearing_reference.hpp).
    float line_g = 0.0f;
};

struct Result {
    State state = State::kInvalid;
    Reason reason = Reason::kNone;
    double speed_rpm = 0.0;
    uint8_t signal_problems = 0;  // bits of signal_check::problem
    uint32_t repaired = 0;
    uint32_t revolutions = 0;  // the spectrum step is 1 / revolutions
    uint32_t fft_size = 0;
    // Lines of the envelope order spectrum in g, left at the start of Work::fft.
    uint32_t bins = 0;
    std::array<ComponentResult, kComponents> components{};
};

// Buffers of one analysis, on the node in PSRAM.
struct Work {
    static constexpr size_t kFftFloats = kMaxFft + 2;
    static constexpr size_t kTableFloats = kMaxFft / 4 + 1;

    std::span<float> envelope;  // at least as many values as samples
    std::span<float> fft;       // kFftFloats
    std::span<float> table;     // kTableFloats, filled once by fill_table()
};

// Quarter sine wave for the FFT. Call once before the first analyse().
void fill_table(std::span<float> table);

// Orders BPFO, BPFI, BSF, FTF rounded to six decimals. False for an impossible geometry.
bool fault_orders(const Geometry &geometry, std::array<double, kComponents> &orders);

// A line of this geometry that the pattern rules can hardly tell apart from another one. Port of
// geometry_warnings() in analysis.py: information for the user, no rule uses it.
struct GeometryWarning {
    enum Kind : uint8_t {
        kWhole,  // the order lies at a whole shaft order, where looseness has its lines too
        kRaces,  // the race orders differ by a whole number: each is a shaft sideband of the other
    };
    Kind kind;
    int8_t component;
    bool doubled;  // twice the order of the rolling element
    double order;
    double near;  // the order it can be mistaken for
};
inline constexpr size_t kMaxGeometryWarnings = 5;

// Returns the number of warnings, 0 also for an impossible geometry.
size_t geometry_warnings(const Geometry &geometry,
                         std::array<GeometryWarning, kMaxGeometryWarnings> &warnings);

// samples: one axis in g at 10 kHz. It may be the start of work.envelope, then it is
// overwritten and needs no second buffer. pulses: rising times in seconds, 0 at sample 0.
Result analyse(std::span<const float> samples, std::span<const double> pulses, const Config &config,
               const Work &work);

// The entry for the node: analyse() only when the raw samples passed the signal check
// (signal_check::Report::problems of the same axis and window). Otherwise the result is invalid,
// names the problems and carries the orders without a score.
Result diagnose(uint8_t signal_problems, std::span<const float> samples,
                std::span<const double> pulses, const Config &config, const Work &work);

// Scores and pattern rules alone, from an envelope order spectrum with the lines at
// i / revolutions. Fills everything in components except hz. scratch needs
// 3 * revolutions + 2 values.
void indicators(std::span<const float> envelope, uint32_t revolutions,
                const std::array<double, kComponents> &orders, bool repaired,
                std::span<float> scratch, std::array<ComponentResult, kComponents> &components);

// In-place FFT of n real values, n a power of two from kMinFft to kMaxFft. Leaves the bins
// 0 to n/2 as re, im, so data holds n + 2 values.
void real_fft(std::span<float> data, size_t n, std::span<const float> table);

}  // namespace bearing
