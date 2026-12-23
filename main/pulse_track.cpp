#include "pulse_track.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "resampler.hpp"

namespace pulse_track {
namespace {

constexpr double SAMPLES_PER_BLOCK = 64.0;
constexpr double NOMINAL_OUTPUT_HZ = 10'000.0;
constexpr double OUTPUTS_PER_INPUT =
    static_cast<double>(processing::interp) / static_cast<double>(processing::decim);
// Group delay of the linear-phase resampler in outputs.
constexpr double FILTER_DELAY =
    static_cast<double>(processing::resampler_taps.size() - 1) / 2.0 / processing::decim;

}  // namespace

void RateFit::begin(int64_t first_read_us)
{
    start_us_ = first_read_us;
    blocks_ = 0;
    sum_y_ = 0;
    sum_xy_ = 0;
}

void RateFit::add(int64_t read_us)
{
    const int64_t y = read_us - start_us_;
    sum_y_ += y;
    sum_xy_ += y * blocks_;
    ++blocks_;
}

double RateFit::slope_us_per_block() const
{
    // With x = 0..n-1: sum(x) = n(n-1)/2 and sum((x - mean)^2) = n(n^2-1)/12.
    const double n = blocks_;
    const double mean_x = (n - 1.0) / 2.0;
    const double covariance = static_cast<double>(sum_xy_) - mean_x * static_cast<double>(sum_y_);
    return covariance / (n * (n * n - 1.0) / 12.0);
}

double RateFit::sensor_rate_hz() const
{
    if (blocks_ < 2) {
        return 0.0;
    }
    const double slope = slope_us_per_block();
    return slope > 0.0 ? SAMPLES_PER_BLOCK * 1e6 / slope : 0.0;
}

double RateFit::sample_at(double time_us) const
{
    const double mean_y = static_cast<double>(sum_y_) / blocks_;
    const double block = (blocks_ - 1.0) / 2.0 +
                         (time_us - static_cast<double>(start_us_) - mean_y) / slope_us_per_block();
    // A block is complete with its last sample.
    return SAMPLES_PER_BLOCK * (block + 1.0) - 1.0;
}

size_t to_window(std::span<double> times, const RateFit &fit, uint64_t first_input,
                 uint64_t window_first, uint32_t outputs)
{
    if (fit.sensor_rate_hz() <= 0.0) {
        return 0;
    }
    const double duration = outputs / NOMINAL_OUTPUT_HZ;
    size_t kept = 0;
    for (const double time : times) {
        const double input = static_cast<double>(first_input) + fit.sample_at(time);
        const double seconds =
            (input * OUTPUTS_PER_INPUT + FILTER_DELAY - static_cast<double>(window_first)) /
            NOMINAL_OUTPUT_HZ;
        if (seconds >= 0.0 && seconds < duration) {
            times[kept++] = seconds;
        }
    }
    return kept;
}

double true_rpm(double nominal_rpm, double sensor_rate_hz)
{
    return nominal_rpm * sensor_rate_hz * OUTPUTS_PER_INPUT / NOMINAL_OUTPUT_HZ;
}

double nominal_rpm(double true_rpm, double sensor_rate_hz)
{
    return true_rpm * NOMINAL_OUTPUT_HZ / (sensor_rate_hz * OUTPUTS_PER_INPUT);
}

float speed_variation_pct(std::span<const double> pulses, int pulses_per_rev)
{
    const size_t step = static_cast<size_t>(std::max(pulses_per_rev, 1));
    if (pulses.size() < 2 * step + 1) {
        return std::numeric_limits<float>::quiet_NaN();
    }
    double shortest = std::numeric_limits<double>::infinity();
    double longest = 0.0;
    double total = 0.0;
    size_t count = 0;
    for (size_t i = 0; i + step < pulses.size(); ++i) {
        const double period = pulses[i + step] - pulses[i];
        shortest = std::min(shortest, period);
        longest = std::max(longest, period);
        total += period;
        ++count;
    }
    if (!(shortest > 0.0)) {
        return std::numeric_limits<float>::quiet_NaN();
    }
    const double mean = static_cast<double>(count) / total;
    return static_cast<float>(100.0 * (1.0 / shortest - 1.0 / longest) / mean);
}

}  // namespace pulse_track
