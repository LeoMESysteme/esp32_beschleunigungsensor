#include "setting_commands.hpp"

#include <cmath>
#include <cstdlib>

namespace setting_commands {
namespace {

// Conversions such as 0.1 h or 1.5 MHz leave a tiny rounding error on whole numbers.
double snap(double value)
{
    const double whole = std::round(value);
    return std::fabs(value - whole) < 1e-6 ? whole : value;
}

// The first word of the text. The text keeps the rest without leading spaces.
std::string_view word(std::string_view &text)
{
    const size_t space = text.find(' ');
    const std::string_view first = text.substr(0, space);
    text.remove_prefix(space == std::string_view::npos ? text.size() : space);
    while (text.starts_with(' ')) {
        text.remove_prefix(1);
    }
    return first;
}

bool scaled(std::string_view text, double factor, const char *key, setup::Change &change)
{
    double value = 0;
    const bool parsed = number(text, value);
    // The key also without a number: the data port names it in its ERROR frame.
    change = {key, snap(value * factor)};
    return parsed;
}

// Seconds with an optional s, m, h or d suffix.
bool duration(std::string_view text, const char *key, setup::Change &change)
{
    double unit = 1;
    if (!text.empty()) {
        const char suffix = text.back();
        unit = suffix == 'm' ? 60 : suffix == 'h' ? 3600 : suffix == 'd' ? 86400 : 1;
        if (unit != 1 || suffix == 's') {
            text.remove_suffix(1);
        }
    }
    return scaled(text, unit, key, change);
}

bool on_off(std::string_view text, const char *key, setup::Change &change)
{
    change = {key, text == "on"};
    return text == "on" || text == "off";
}

}  // namespace

bool number(std::string_view text, double &value)
{
    char buffer[32];
    if (text.empty() || text.size() >= sizeof(buffer)) {
        return false;
    }
    text.copy(buffer, text.size());
    buffer[text.size()] = '\0';
    char *end = nullptr;
    value = std::strtod(buffer, &end);
    return end == buffer + text.size();
}

bool range(std::string_view arguments, setup::Change &change)
{
    return scaled(arguments, 1, "range_g", change);
}

bool spectrum(std::string_view arguments, setup::Change &change)
{
    return scaled(arguments, 1, "spectrum.interval_s", change);
}

bool resampler(std::string_view arguments, setup::Change &change)
{
    change = {"processing.resampler", arguments};
    return arguments == "plain" || arguments == "dsp";
}

bool spi(std::string_view arguments, setup::Change &change)
{
    if (arguments == "poll" || arguments == "dma") {
        change = {"sensor.spi_burst", arguments};
        return true;
    }
    return word(arguments) == "clock" && scaled(arguments, 1e6, "sensor.spi_clock_hz", change);
}

bool trigger(std::string_view arguments, setup::Change &change)
{
    const std::string_view name = word(arguments);
    if (name == "on" || name == "off") {
        return arguments.empty() && on_off(name, "monitor.enabled", change);
    }
    if (name == "drop") {
        return on_off(arguments, "monitor.drop", change);
    }
    if (name == "mode") {
        change = {"monitor.mode", arguments};
        return arguments == "fixed" || arguments == "continuous";
    }
    if (name == "floor") {
        const std::string_view feature = word(arguments);
        const char *key = feature == "rms"    ? "monitor.floor_rms"
                          : feature == "peak" ? "monitor.floor_peak"
                          : feature == "kurt" ? "monitor.floor_kurtosis"
                                              : nullptr;
        return key != nullptr && scaled(arguments, 1, key, change);
    }
    if (name == "learn") {
        return duration(arguments, "monitor.learn_s", change);
    }
    if (name == "horizon") {
        return duration(arguments, "monitor.horizon_s", change);
    }
    if (name == "impact") {
        if (arguments == "off") {
            change = {"monitor.impact_z", 0.0};
            return true;
        }
        return scaled(arguments, 1, "monitor.impact_z", change);
    }
    if (name == "quantile") {
        double percent = 0;
        change = {"monitor.quantile", 0.0};
        const bool parsed = number(arguments, percent);
        change.value = percent / 100;
        return parsed;
    }
    const char *key = name == "k"        ? "monitor.k"
                      : name == "pre"    ? "monitor.pre_s"
                      : name == "post"   ? "monitor.post_s"
                      : name == "max"    ? "monitor.max_s"
                      : name == "rhythm" ? "monitor.rhythm_threshold"
                                         : nullptr;
    return key != nullptr && scaled(arguments, 1, key, change);
}

Data data_port(std::string_view line, setup::Change &change)
{
    const std::string_view name = word(line);
    if (name == "MODE") {
        change = {"monitor.mode", line == "FIXED" ? "fixed" : "continuous"};
        return line == "FIXED" || line == "CONTINUOUS" ? Data::change : Data::invalid;
    }
    const char *key = name == "LEARN"     ? "monitor.learn_s"
                      : name == "HORIZON" ? "monitor.horizon_s"
                      : name == "K"       ? "monitor.k"
                                          : nullptr;
    if (key == nullptr) {
        return Data::other;
    }
    return scaled(line, 1, key, change) ? Data::change : Data::invalid;
}

}  // namespace setting_commands
