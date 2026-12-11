#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "xyz_capture.hpp"

// Resamples the 26.667 kHz sensor stream to 10 kHz, computes statistics per window and a
// Welch amplitude spectrum per averaging period.
// scripts/window_stats.py is the reference model and must stay in step with this code.
namespace processing {

inline constexpr uint32_t interp = 3;
inline constexpr uint32_t decim = 8;
inline constexpr uint32_t output_rate_hz = 10000;
inline constexpr uint32_t window_samples = 10000;

// Welch spectrum: periodic Hann segments of fft_size samples, advanced by fft_hop.
inline constexpr size_t fft_size = 4096;
inline constexpr size_t fft_hop = fft_size / 2;
inline constexpr size_t spectrum_bins = fft_size / 2 + 1;
inline constexpr uint32_t max_spectrum_interval_s = 3600;
inline constexpr uint32_t default_spectrum_interval_s = 1;

struct AxisStats {
    float mean;
    float min;
    float max;
    float rms;
    float peak;
    float kurtosis;  // NaN for a window without variance
};

// Parts of the processing time, measured with the CPU cycle counter.
enum class Part : size_t { resampler, statistics, spectrum, monitor };
inline constexpr size_t parts = 4;

struct WindowStats {
    uint64_t first_index;                 // index of the first 10 kHz sample in the window
    uint64_t done_us;                     // uptime when the window was complete
    uint32_t busy_us;                     // processing time spent on this window
    uint32_t dropped;                     // windows lost because the queue was full, since reset()
    std::array<uint32_t, parts> part_us;  // busy_us split by Part, without per-block overhead
    std::array<AxisStats, 3> axis;
};

// Peak amplitude in m/s^2 per bin: a sine of amplitude a shows as a.
struct Spectrum {
    uint64_t first_index;     // first 10 kHz sample of the averaging period
    uint64_t done_us;         // uptime when the period was complete
    uint32_t period_samples;  // length of the averaging period
    uint32_t dropped;         // spectra lost because the consumer was busy, since reset()
    uint16_t segments;        // averaged segments, those ending inside the period
    std::array<std::array<float, spectrum_bins>, 3> amplitude;
};

// The configuration that applies to the frames being produced. `number` changes whenever a
// setting takes effect, so consumers can announce the new configuration.
struct Config {
    uint32_t number;
    uint32_t spectrum_interval_s;  // 0 = spectrum off
};

// Strongest bin of each axis in the most recent spectrum, ignoring the two lowest bins.
struct SpectrumSummary {
    uint64_t first_index;
    uint32_t period_samples;
    uint32_t dropped;
    uint16_t segments;
    std::array<float, 3> peak_hz;
    std::array<float, 3> peak_amplitude;
};

// Capture task only. m_s2_per_count is the sensor gain of the new session.
void reset(bool enable_spectrum, float m_s2_per_count);
void feed(const capture::Block &block);
// Ends an open event when the capture stops.
void finish_session();

// Any task.
// Resampler dot product with ESP-DSP (default) or the plain loop. Takes effect at the next
// session start.
void set_resampler_dsp(bool dsp);
bool resampler_dsp();
bool latest(WindowStats &out);
bool latest(SpectrumSummary &out);
Config active_config();
// Sensor gain of the current or last session in m/s^2 per count.
float m_s2_per_count();
uint32_t requested_spectrum_interval();
// 0 turns the spectrum off. Takes effect at the next window boundary or session start.
bool set_spectrum_interval(uint32_t seconds);

// One consumer task.
const WindowStats *front();
void pop();
const Spectrum *spectrum_front();
void spectrum_pop();

}  // namespace processing
