#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace envelope {

constexpr size_t narrow_bands = 4;
constexpr size_t max_peaks = 6;

struct NarrowBand {
    float low_hz = 0;
    float high_hz = 0;  // Upper edge is exclusive. A zero pair disables the band.
    float min_rms = 0;
};

struct Config {
    float carrier_low_hz = 2400;
    float carrier_high_hz = 3200;
    float min_peak_rms = 0.003F;
    std::array<NarrowBand, narrow_bands> narrow{};
    float repetitions_per_shaft_turn =
        0;  // Known independently. Zero leaves shaft speed unavailable.
};

struct Peak {
    float hz = 0;
    float rms = 0;
    uint16_t windows = 0;  // Consecutive windows, including this one.
};

struct BandResult {
    float rms = 0;
    Peak peak{};  // Strongest resolved line in the band above its configured band RMS floor.
};

enum class Evidence : uint8_t { none, single_line, harmonic_series, ambiguous };

struct Window {
    uint64_t first_sample = 0;
    uint64_t end_sample = 0;  // Exclusive, in the caller's 10 kHz sample clock.
    std::array<Peak, max_peaks> peaks{};
    size_t peak_count = 0;
    std::array<BandResult, narrow_bands> narrow{};
    Evidence evidence = Evidence::none;
    float peak_spacing_hz = 0;  // Difference of the two lowest persistent broad-search peaks.
    size_t harmonic_count = 0;  // Observed higher harmonics of the reported repetition estimate.
    float estimated_repetition_hz = 0;
    float estimated_shaft_rpm = 0;
};

class Analyzer {
public:
    using Receiver = void (*)(const Window &, void *);

    // Input is one axis of calibrated acceleration in m/s² at 10 kHz.
    // Configure outside the capture loop. An invalid configuration leaves the previous one in
    // place.
    bool configure(const Config &config);
    void reset();  // Call for an acquisition restart or quality failure without an index gap.

    // Synchronous delivery of each complete window. The receiver may copy the result.
    // A skip, rewind or non-finite sample clears filter, window and persistence state.
    void push(uint64_t first_sample, std::span<const float> samples, Receiver receiver,
              void *context);

private:
    static constexpr size_t input_rate = 10'000;
    static constexpr size_t decimation = 10;
    static constexpr size_t window_size = input_rate / decimation;
    static constexpr size_t fft_size = 1024;
    static constexpr size_t settle_samples = 1000;

    struct Biquad {
        float b0 = 0, b1 = 0, b2 = 0, a1 = 0, a2 = 0;
        float z1 = 0, z2 = 0;
        float step(float value);
    };

    void transform();
    void analyze(Window &result);
    Peak line_at(size_t bin) const;
    static void estimate_rates(Window &result, float repetitions_per_shaft_turn);

    Config config_{};
    std::array<Biquad, 2> carrier_{};
    std::array<Biquad, 7> in_phase_{}, quadrature_{};
    std::array<Biquad, 4> lowpass_{};
    std::array<float, window_size> hann_{};
    std::array<float, fft_size / 2> twiddle_real_{}, twiddle_imag_{};
    std::array<float, fft_size> real_{}, imag_{};
    std::array<Peak, max_peaks> previous_{};
    std::array<Peak, narrow_bands> previous_narrow_{};
    uint64_t next_sample_ = 0;
    float offset_ = 0;
    size_t settle_left_ = 0;
    size_t used_ = 0;
    size_t phase_ = 0;
    bool configured_ = false;
    bool started_ = false;
};

}  // namespace envelope
