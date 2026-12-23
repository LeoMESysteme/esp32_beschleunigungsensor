#pragma once

#include <cstdint>
#include <string_view>

#include "bearing.hpp"

// Settings of the bearing diagnosis in the background and the shell text that changes them.
// Portable, tested on the PC. They are not saved: after a restart the diagnosis is off.
namespace shadow {

struct Settings {
    bool enabled = false;
    // No bearing until the user names one: a wrong geometry gives wrong findings.
    bearing::Config bearing{.geometry = {0, 0.0, 0.0, 0.0}, .pulses_per_rev = 1};
    bool falling_edge = false;
    uint8_t axes = 0b100;         // bit 0 X, 1 Y, 2 Z
    uint32_t interval_s = 60;     // from one window start to the next, 0 back to back
    uint32_t test_rpm = 0;        // test pulses on the speed pin, 0 off
    uint32_t bearing_number = 0;  // counts changes that make earlier findings useless
};

inline constexpr uint32_t max_interval_s = 86'400;
// Limits of the test pulse generator, in pulses per second.
inline constexpr uint32_t min_test_hz = 5;
inline constexpr uint32_t max_test_hz = 2'000;

// Test pulses per second, 0 when the speed does not give a whole number inside the limits.
uint32_t test_pulse_hz(const Settings &settings);

// The words after `bearing`. Returns nullptr and changes `settings`, or the reason as a complete
// "error ..." reply and changes nothing.
const char *parse(std::string_view arguments, Settings &settings);

}  // namespace shadow
