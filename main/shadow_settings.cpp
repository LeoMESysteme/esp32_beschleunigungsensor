#include "shadow_settings.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <span>

namespace shadow {
namespace {

// Splits at blanks. Returns the number of words, or one more than fit.
size_t split(std::string_view text, std::span<std::string_view> words)
{
    size_t count = 0;
    while (true) {
        const size_t start = text.find_first_not_of(" \t");
        if (start == std::string_view::npos) {
            return count;
        }
        if (count == words.size()) {
            return count + 1;
        }
        text.remove_prefix(start);
        const size_t end = std::min(text.find_first_of(" \t"), text.size());
        words[count++] = text.substr(0, end);
        text.remove_prefix(end);
    }
}

bool number(std::string_view text, double &value)
{
    std::array<char, 24> buffer{};
    if (text.empty() || text.size() >= buffer.size()) {
        return false;
    }
    std::memcpy(buffer.data(), text.data(), text.size());
    char *end = nullptr;
    value = std::strtod(buffer.data(), &end);
    return end == buffer.data() + text.size() && std::isfinite(value);
}

bool whole(std::string_view text, double low, double high, double &value)
{
    return number(text, value) && value == std::floor(value) && value >= low && value <= high;
}

}  // namespace

uint32_t test_pulse_hz(const Settings &settings)
{
    const uint64_t per_minute = static_cast<uint64_t>(settings.test_rpm) *
                                static_cast<uint64_t>(settings.bearing.pulses_per_rev);
    const uint64_t hz = per_minute / 60;
    return per_minute % 60 == 0 && hz >= min_test_hz && hz <= max_test_hz
               ? static_cast<uint32_t>(hz)
               : 0;
}

const char *parse(std::string_view arguments, Settings &settings)
{
    std::array<std::string_view, 6> words{};
    const size_t count = split(arguments, words);
    const std::string_view name = words[0];
    Settings next = settings;
    std::array<double, 4> v{};

    if (name == "on" && count == 1) {
        std::array<double, bearing::kComponents> orders{};
        if (!bearing::fault_orders(next.bearing.geometry, orders)) {
            return "error name the bearing first: bearing geometry <balls> <ball mm> <pitch mm> "
                   "<angle>";
        }
        next.enabled = true;
    } else if (name == "off" && count == 1) {
        next.enabled = false;
        next.bearing_number += next.test_rpm != 0 ? 1 : 0;  // findings with test pulses
        next.test_rpm = 0;
    } else if (name == "geometry") {
        std::array<double, bearing::kComponents> orders{};
        bool ok = count == 5 && whole(words[1], 3, 64, v[0]);
        for (size_t i = 1; i < v.size(); ++i) {
            ok = ok && number(words[i + 1], v[i]);
        }
        next.bearing.geometry = {static_cast<int>(v[0]), v[1], v[2], v[3]};
        if (!ok || !bearing::fault_orders(next.bearing.geometry, orders)) {
            return "error use bearing geometry <balls 3..64> <ball mm> <pitch mm> <angle deg>";
        }
        ++next.bearing_number;
    } else if (name == "pulses") {
        const bool edge = count == 3 && (words[2] == "rising" || words[2] == "falling");
        if (!(count == 2 || edge) || !whole(words[1], 1, 256, v[0])) {
            return "error use bearing pulses <1..256 per revolution> [rising|falling]";
        }
        next.bearing.pulses_per_rev = static_cast<int>(v[0]);
        next.falling_edge = edge ? words[2] == "falling" : next.falling_edge;
        if (next.test_rpm != 0 && test_pulse_hz(next) == 0) {
            next.test_rpm = 0;  // the old test speed does not fit any more
        }
        ++next.bearing_number;
    } else if (name == "axes") {
        uint8_t mask = 0;
        bool ok = count == 2;
        for (const char axis : words[1]) {
            const uint8_t bit = axis == 'x' ? 1 : axis == 'y' ? 2 : axis == 'z' ? 4 : 0;
            ok = ok && bit != 0 && (mask & bit) == 0;
            mask |= bit;
        }
        if (!ok || mask == 0) {
            return "error use bearing axes x, y, z or several, for example xyz";
        }
        next.axes = mask;
        ++next.bearing_number;
    } else if (name == "interval") {
        if (count != 2 || !whole(words[1], 0, max_interval_s, v[0])) {
            return "error use bearing interval <0..86400 s>, 0 measures back to back";
        }
        next.interval_s = static_cast<uint32_t>(v[0]);
    } else if (name == "speed") {
        if (count != 3 || !number(words[1], v[0]) || !number(words[2], v[1]) || v[0] < 0.0 ||
            v[1] < 0.0 || v[1] > 100'000.0 || (v[1] > 0.0 && v[1] <= v[0])) {
            return "error use bearing speed <min rpm> <max rpm>, 0 for no limit";
        }
        next.bearing.min_rpm = v[0];
        next.bearing.max_rpm = v[1];
    } else if (name == "band") {
        if (count != 3 || !whole(words[1], 500, 4500, v[0]) || !whole(words[2], 500, 4500, v[1]) ||
            v[1] - v[0] < 100.0) {
            return "error use bearing band <low Hz> <high Hz>, 500 to 4500 and 100 apart";
        }
        next.bearing.band_low_hz = v[0];
        next.bearing.band_high_hz = v[1];
        ++next.bearing_number;
    } else if (name == "test") {
        const bool off = count == 2 && words[1] == "off";
        if (!off && (count != 2 || !whole(words[1], 1, 100'000, v[0]))) {
            return "error use bearing test <rpm> or bearing test off";
        }
        next.test_rpm = off ? 0 : static_cast<uint32_t>(v[0]);
        if (!off && test_pulse_hz(next) == 0) {
            return "error the test needs a whole number of 5 to 1500 pulses per second";
        }
        ++next.bearing_number;
    } else {
        return "error use bearing on, off, geometry, pulses, axes, interval, speed, band or test";
    }
    settings = next;
    return nullptr;
}

}  // namespace shadow
