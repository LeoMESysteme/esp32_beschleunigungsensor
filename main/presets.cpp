#include "presets.hpp"

#include <array>
#include <cstring>

#include "processing.hpp"
#include "xyz_capture.hpp"

namespace presets {
namespace {

// Settings fields in order: enabled, k, floor {rms m/s^2, peak m/s^2, kurtosis}, learn_s, pre_s,
// post_s, max_s, rhythm threshold, drop, fixed, horizon_s, quantile.
//
// Rail ranges follow the EN 61373 mounting categories: car body, bogie, axle box, with shock
// test levels of about 5, 30 and 100 g. Verify these levels against the standard before a
// deployment. The rail presets turn drops off, because every stop at a station would otherwise
// be an event, and keep a 24 h continuous horizon, so the band covers a whole service day.
constexpr std::array<Preset, 4> PRESETS{{
    {"machine",
     "stationary machine, +/-2 g, default settings",
     nullptr,
     2,
     {true, 3.0f, {0.1f, 0.5f, 6.0f}, 3600, 2, 2, 30, 0.0f, true, false, 3600, 0.99f},
     1},
    {"rail-carbody",
     "rail vehicle car body or cabinet, +/-8 g, 2 h learning, 24 h horizon",
     nullptr,
     8,
     {true, 4.0f, {0.3f, 2.0f, 8.0f}, 7200, 5, 5, 60, 0.0f, false, false, 86400, 0.995f},
     10},
    {"rail-bogie",
     "rail vehicle bogie frame, +/-16 g, 2 h learning, 24 h horizon",
     "bogie shocks can exceed +/-16 g and clip",
     16,
     {true, 4.0f, {1.0f, 10.0f, 10.0f}, 7200, 3, 3, 60, 0.0f, false, false, 86400, 0.995f},
     5},
    {"rail-axlebox",
     "rail vehicle axle box, +/-16 g, trials only",
     "axle box shocks reach about 100 g; the IIS3DWB clips at 16 g, use a high-g sensor",
     16,
     {true, 5.0f, {3.0f, 50.0f, 12.0f}, 7200, 2, 2, 30, 0.0f, false, false, 86400, 0.999f},
     1},
}};

bool same(const monitor::Settings &a, const monitor::Settings &b)
{
    return a.enabled == b.enabled && a.k == b.k && a.floor == b.floor && a.learn_s == b.learn_s &&
           a.pre_s == b.pre_s && a.post_s == b.post_s && a.max_s == b.max_s &&
           a.rhythm_threshold == b.rhythm_threshold && a.drop == b.drop && a.fixed == b.fixed &&
           a.horizon_s == b.horizon_s && a.quantile == b.quantile;
}

}  // namespace

std::span<const Preset> all()
{
    return PRESETS;
}

const Preset *find(const char *name, size_t length)
{
    for (const Preset &preset : PRESETS) {
        if (std::strlen(preset.name) == length && std::memcmp(preset.name, name, length) == 0) {
            return &preset;
        }
    }
    return nullptr;
}

bool matches(const Preset &preset)
{
    return matches(preset, capture::requested_range(), processing::requested_spectrum_interval(),
                   monitor::settings());
}

bool matches(const Preset &preset, uint8_t range_g, uint32_t spectrum_interval_s,
             const monitor::Settings &settings)
{
    return range_g == preset.range_g && spectrum_interval_s == preset.spectrum_interval_s &&
           same(settings, preset.monitor);
}

bool apply(const Preset &preset)
{
    const bool range = capture::set_range(preset.range_g);
    const bool spectrum = processing::set_spectrum_interval(preset.spectrum_interval_s);
    const bool monitor = monitor::set_settings(preset.monitor);
    return range && spectrum && monitor;
}

}  // namespace presets
