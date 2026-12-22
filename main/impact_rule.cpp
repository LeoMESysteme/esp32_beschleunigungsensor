#include "impact_rule.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

namespace monitor::impact {

float split(float center, float spread)
{
    return center + gate * spread;
}

bool active(uint32_t members, uint32_t count, float q, float split)
{
    return members >= min_members &&
           static_cast<double>(members) >= (1.0 - static_cast<double>(q)) * count && split > 0.0f;
}

Levels levels(uint32_t members, uint32_t count, float q)
{
    const double share = static_cast<double>(members) / count;
    return {1.0 - share / 2, 1.0 - 0.1587 * share, 1.0 - 0.02275 * share,
            static_cast<double>(q) * (1.0 - share)};
}

Lines fit(float center, float spread, float stage_on, float stage_off, float k, float floor,
          float z, size_t feature, const Cluster &cluster)
{
    Lines out{stage_on, stage_off, stage_on, stage_off, std::numeric_limits<float>::infinity()};
    if (!(z > 0.0f) || cluster.members == 0) {
        return out;
    }
    // An impact adds its energy to the background, so RMS is fitted on the excess energy.
    const bool energy = feature == 0;
    const double base = energy ? static_cast<double>(center) * center : 0.0;
    const auto f = [&](float x) {
        const double value = x;
        return energy ? value * value - base : value;
    };
    const auto inverse = [&](double y) {
        return static_cast<float>(energy ? std::sqrt(base + y) : y);
    };
    const double part = f(cluster.a);
    if (!(part > 0.0) || !(f(cluster.b) > 0.0) || !(f(cluster.c) > 0.0)) {
        return out;  // not reached for an active cluster: A > split > center >= 0
    }
    // A minority of much harder impacts hides from the +1 sigma quantile, so take the larger
    // of the two estimates.
    const double sigma = std::max(std::log(f(cluster.b) / part), std::log(f(cluster.c) / part) / 2);
    const double zz = z;
    const double reach = zz * (1.0 + (zz * zz + 1.0) / cluster.members) * sigma;
    out.on = std::max(stage_on, inverse(part * std::exp(reach)));
    out.off = std::max(stage_off, inverse(part * std::exp(end_share * reach)));
    out.body_on = std::max(cluster.body_hi + k * spread, floor);
    out.body_off = std::max(cluster.body_hi + 0.5f * k * spread, end_floor_ratio * floor);
    out.split = split(center, spread);
    return out;
}

uint8_t advance(Run &run, float value, float body_on)
{
    if (value > body_on) {
        run.run = static_cast<uint8_t>(std::min<int>(run.run + 1, run_limit));
        return 0;
    }
    const uint8_t ended = run.run;
    run.run = 0;
    return ended;
}

bool sustained(const Run &run, bool active)
{
    return active && run.longest + run_margin < run_limit && run.run >= run.longest + run_margin;
}

}  // namespace monitor::impact
