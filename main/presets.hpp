#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

#include "monitor.hpp"

// Named starting configurations for a mounting position. A preset sets the sensor range, the
// trigger and learning settings and the spectrum interval in one step. The values are starting
// points: tune them from recordings at the real position. docs/firmware/einsatzprofile.md
// explains each preset and where its numbers come from.
namespace presets {

struct Preset {
    const char *name;
    const char *summary;
    const char *warning;  // shown when the preset is applied, nullptr for none
    uint8_t range_g;
    monitor::Settings monitor;
    uint32_t spectrum_interval_s;
};

std::span<const Preset> all();
// nullptr when there is no preset of that name.
const Preset *find(const char *name, size_t length);
// True when these settings equal the preset.
bool matches(const Preset &preset, uint8_t range_g, uint32_t spectrum_interval_s,
             const monitor::Settings &settings);
// True when the requested settings equal the preset.
bool matches(const Preset &preset);
// Requests the preset's settings. The range and the spectrum interval take effect at the next
// capture, the monitor settings at the next window. Returns false when a setting was refused.
bool apply(const Preset &preset);

}  // namespace presets
