#include "impact_rhythm.hpp"

#include <algorithm>
#include <cmath>

namespace monitor {
namespace {

constexpr uint32_t quiet_samples = 80;
constexpr uint32_t max_burst_samples = 250;
constexpr uint32_t strength_samples = 20;  // 2 ms at 10 kHz
constexpr double samples_per_ms = impact_sample_rate / 1000.0;

double median(const double *sorted, size_t count)
{
    return (sorted[(count - 1) / 2] + sorted[count / 2]) * 0.5;
}

double upper_tail(const double *sorted, size_t count)
{
    return sorted[count - 1 - count / 50];  // nearest-rank 98th percentile
}

double adjust(double previous, double measured, double reference, double limit)
{
    return std::clamp(previous + 0.02 * (measured - previous), reference - limit,
                      reference + limit);
}

}  // namespace

bool ImpactDetector::push(const std::array<float, 3> &value, uint64_t sample, float threshold,
                          Impact &impact)
{
    Impact hit{sample == 0 ? 0 : sample - 1, 0.0f, 0};
    for (uint8_t axis = 0; axis < value.size(); ++axis) {
        const float strength = std::fabs(value[axis] - 2.0f * previous_[axis] + earlier_[axis]);
        if (strength > hit.strength) {
            hit.strength = strength;
            hit.axis = axis;
        }
    }
    earlier_ = previous_;
    previous_ = value;
    if (history_ < 2) {
        ++history_;
        return false;
    }

    const bool finished = pending_ && (sample - last_crossing_ > quiet_samples ||
                                       sample - first_crossing_ >= max_burst_samples);
    if (finished) {
        impact = candidate_;
        impact.strength = std::sqrt(strength_energy_ / strength_samples);
        pending_ = false;
    }
    if (hit.strength > threshold) {
        if (!pending_) {
            first_crossing_ = sample;
            candidate_ = hit;
            pending_ = true;
            strength_energy_ = 0.0f;
        } else if (hit.strength > candidate_.strength) {
            candidate_ = hit;
        }
        last_crossing_ = sample;
    }
    if (pending_ && sample - first_crossing_ < strength_samples) {
        strength_energy_ += hit.strength * hit.strength;
    }
    return finished;
}

bool ImpactRhythm::accept(uint64_t sample)
{
    const size_t count = status_.learning_impacts;
    if (status_.accepted) {
        return false;
    }
    status_.acceptance_rejected = true;
    if (count < 10) {
        return false;
    }
    const size_t oldest = count == training_capacity ? training_next_ : 0;
    const auto at = [&](size_t i) -> const Impact & {
        return training_[(oldest + i) % training_capacity];
    };
    std::array<double, training_capacity> work;
    const size_t gaps = count - 1;
    for (size_t i = 0; i < gaps; ++i) {
        work[i] = static_cast<double>(at(i + 1).sample - at(i).sample);
    }
    std::sort(work.data(), work.data() + gaps);
    const double center = median(work.data(), gaps);
    if (center < 100 * samples_per_ms || center > 300000 * samples_per_ms) {
        return false;
    }
    for (size_t i = 0; i < gaps; ++i) {
        work[i] = std::fabs(work[i] - center);
    }
    std::sort(work.data(), work.data() + gaps);
    const double spread = upper_tail(work.data(), gaps);
    if (spread > std::min(25 * samples_per_ms, 0.1 * center)) {
        return false;
    }
    const double width = std::max(12 * samples_per_ms, spread + 3 * samples_per_ms);
    last_clean_ = at(count - 1).sample;
    if (sample >= last_clean_ &&
        static_cast<double>(sample - last_clean_) > center + width + ImpactDetector::max_delay) {
        return false;
    }
    reference_period_ = period_ = center;
    reference_width_ = width_ = width;
    for (size_t i = 0; i < count; ++i) {
        work[i] = at(i).strength;
    }
    std::sort(work.data(), work.data() + count);
    reference_strength_ = strength_ = median(work.data(), count);
    for (size_t i = 0; i < count; ++i) {
        work[i] = std::fabs(work[i] - strength_);
    }
    std::sort(work.data(), work.data() + count);
    strength_width_ = std::max(0.12, upper_tail(work.data(), count) + 0.03);
    next_expected_ = static_cast<double>(last_clean_) + period_;
    status_.accepted = true;
    status_.acceptance_rejected = false;
    status_.period_ms = static_cast<float>(period_ / samples_per_ms);
    status_.tolerance_ms = static_cast<float>(width_ / samples_per_ms);
    return true;
}

void ImpactRhythm::advance(uint64_t sample)
{
    if (!status_.accepted) {
        return;
    }
    const double position = static_cast<double>(sample);
    while (position > next_expected_ + width_) {
        status_.last_missing = static_cast<uint64_t>(next_expected_ + 0.5);
        ++status_.missing;
        next_expected_ += period_;
        strength_streak_ = 0;
    }
    const double extra_timeout = std::max(10.0 * impact_sample_rate, 3.0 * period_);
    if (status_.extra_open && sample > status_.last_extra &&
        static_cast<double>(sample - status_.last_extra) > extra_timeout) {
        status_.extra_open = false;
    }
}

ImpactKind ImpactRhythm::observe(const Impact &impact)
{
    if (!status_.accepted) {
        training_[training_next_] = impact;
        training_next_ = (training_next_ + 1) % training_capacity;
        if (status_.learning_impacts < training_capacity) {
            ++status_.learning_impacts;
        }
        return ImpactKind::training;
    }

    advance(impact.sample);
    const double position = static_cast<double>(impact.sample);
    if (std::fabs(position - next_expected_) > width_) {
        ++status_.extra;
        if (!status_.extra_open) {
            status_.extra_open = true;
            ++status_.extra_incidents;
        }
        status_.last_extra = impact.sample;
        return ImpactKind::extra;
    }

    // A match near the edge must not drag the next timing window to that edge.
    const double phase_limit = 2 * samples_per_ms;
    const double matched_phase =
        next_expected_ + std::clamp(position - next_expected_, -phase_limit, phase_limit);
    const double strength_error = std::fabs(impact.strength - strength_);
    if (strength_error > strength_width_) {
        next_expected_ = matched_phase + period_;
        if (strength_error > 2 * strength_width_) {
            strength_streak_ = 0;
            ++status_.strength_alarms;
            return ImpactKind::strength_alarm;
        }
        strength_streak_ = std::min<uint8_t>(2, strength_streak_ + 1);
        if (strength_streak_ >= 2) {
            ++status_.strength_alarms;
            return ImpactKind::strength_alarm;
        }
        ++status_.strength_observations;
        return ImpactKind::strength_observation;
    }

    strength_streak_ = 0;
    ++status_.normal;
    const double elapsed = static_cast<double>(impact.sample - last_clean_);
    const double cycles = std::max(1.0, std::round(elapsed / period_));
    const double interval = elapsed / cycles;
    const double error = std::fabs(interval - period_);
    width_ = adjust(width_, reference_width_ + error, reference_width_, 4 * samples_per_ms);
    period_ = adjust(period_, interval, reference_period_, 2 * samples_per_ms);
    strength_ = adjust(strength_, impact.strength, reference_strength_, 0.08);
    last_clean_ = impact.sample;
    next_expected_ = matched_phase + period_;
    status_.period_ms = static_cast<float>(period_ / samples_per_ms);
    status_.tolerance_ms = static_cast<float>(width_ / samples_per_ms);
    return ImpactKind::expected;
}

}  // namespace monitor
