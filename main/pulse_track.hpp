#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

// Puts speed pulses on the time axis of the resampled signal. Portable, tested on the PC.
//
// The sensor runs on its own oscillator, which can be more than 1 % off its nominal rate. The
// bearing core expects 10 kHz samples and pulse times on the same clock. Instead of resampling
// the signal to exactly 10 kHz, the pulses move to the clock of the signal: pulse time t becomes
// (output index at t) / 10000. Orders are events per revolution, so they do not depend on which
// clock counts both. Only the speed has to be scaled back (true_rpm).
namespace pulse_track {

// Straight line through the read times of the blocks of one window: sample index over time.
// A single read is up to one polling period late, so two blocks alone would be 0.05 % off.
class RateFit {
public:
    void begin(int64_t first_read_us);
    // Blocks in order, without gaps.
    void add(int64_t read_us);

    uint32_t blocks() const
    {
        return blocks_;
    }
    // Sensor samples per second. 0 with fewer than two blocks.
    double sensor_rate_hz() const;
    // Position of a time in the window, in sensor samples after its first one. The blocks are
    // read a few milliseconds after their last sample, the same for all of them on average. This
    // shifts pulses against the signal by a constant angle and changes no order.
    double sample_at(double time_us) const;

private:
    double slope_us_per_block() const;

    int64_t start_us_ = 0;
    uint32_t blocks_ = 0;
    // Sums over the block number x and the read time y since the start.
    int64_t sum_y_ = 0;
    int64_t sum_xy_ = 0;
};

// Times in µs become seconds of the nominal 10 kHz clock, 0 at output `window_first`. Input
// sample `first_input` was the first one of the fit. Works in place and keeps only the pulses
// inside the window of `outputs` samples. Returns how many are left.
size_t to_window(std::span<double> times, const RateFit &fit, uint64_t first_input,
                 uint64_t window_first, uint32_t outputs);

// Speed on the clock of the node from the speed the bearing core found on the nominal clock.
double true_rpm(double nominal_rpm, double sensor_rate_hz);
// The reverse, for configured limits.
double nominal_rpm(double true_rpm, double sensor_rate_hz);

// (max - min) / mean over the window in %, from whole revolutions, so uneven teeth do not count.
// NaN with fewer than two revolutions. Only for a track without missing pulses.
float speed_variation_pct(std::span<const double> pulses, int pulses_per_rev);

}  // namespace pulse_track
