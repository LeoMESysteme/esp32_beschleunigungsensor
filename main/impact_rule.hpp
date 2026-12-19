#pragma once

#include <cstddef>
#include <cstdint>

// Stage A rule B for recurring impacts: impact cluster lines and the sustained-rise test, per
// channel. Free of ESP-IDF calls, so that tests/impact_rule_test.cpp runs the real code. The
// reference is `cluster_z4_run_v2` in tools/research/impact_threshold/rules.py, and
// docs/firmware/impact-rule-firmware.md describes the port.
//
// split   = center + gate * spread; the cluster is the learned values above it
// active  = members >= min_members, members >= (1 - q) * count and split > 0
// A, B, C = quantiles 1 - share / 2, 1 - 0.1587 * share and 1 - 0.02275 * share
// f(x)    = x^2 - center^2 for RMS (excess energy), x for peak and kurtosis
// sigma   = max(ln(f(B) / f(A)), ln(f(C) / f(A)) / 2), z_n = z * (1 + (z^2 + 1) / members)
// trigger = max(stage A trigger, f^-1(f(A) * exp(z_n * sigma))), end with end_share * z_n
// body trigger and end: the stage A lines of the windows below the split (quantile
// q * (1 - share)). Without an active cluster all lines are the stage A lines.
namespace monitor::impact {

inline constexpr float gate = 6.0f;                 // split above the center, in spreads
inline constexpr uint32_t min_members = 8;          // smallest cluster
inline constexpr double end_share = 0.75;           // end line as a share of the trigger margin
inline constexpr uint8_t run_margin = 2;            // windows beyond the longest learned run
inline constexpr uint8_t run_limit = 255;           // run counters saturate here
inline constexpr float z_min = 2.0f, z_max = 8.0f;  // setting range, 0 = rule off
inline constexpr float end_floor_ratio = 0.8f;      // end lines stay above this share of the floor

// Learned-set statistics of the impact cluster of one channel. members is 0 when there is no
// active cluster; the other fields are then not used.
struct Cluster {
    uint32_t members;
    float a;        // cluster median
    float b;        // its +1 sigma quantile
    float c;        // its +2 sigma quantile
    float body_hi;  // quantile q * (1 - share): the upper quantile of the windows below the split
};

// Quantile levels of A, B, C and body hi for a cluster of `members` in `count` values.
struct Levels {
    double a;
    double b;
    double c;
    double body;
};

float split(float center, float spread);
bool active(uint32_t members, uint32_t count, float q, float split);
Levels levels(uint32_t members, uint32_t count, float q);

struct Lines {
    float on;        // trigger
    float off;       // end
    float body_on;   // body trigger, the line of the sustained-rise test
    float body_off;  // body end, ends a sustained-rise event
    float split;     // +infinity without an active cluster
};

// Lines of one channel. `stage_on` and `stage_off` are the stage A lines, `z` 0 turns the
// rule off. `feature` 0 is RMS.
Lines fit(float center, float spread, float stage_on, float stage_off, float k, float floor,
          float z, size_t feature, const Cluster &cluster);

// Windows in a row above the body trigger, and the longest such run that ended outside an
// event. Both saturate at run_limit.
struct Run {
    uint8_t run;
    uint8_t longest;
};

// Counts one window. Returns the length of the run that ended with this window, 0 for none.
uint8_t advance(Run &run, float value, float body_on);
// Whether the run is a sustained rise. Only a channel with an active cluster has the test, and
// only while its longest learned run leaves room for the margin.
bool sustained(const Run &run, bool active);

}  // namespace monitor::impact
