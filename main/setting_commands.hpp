#pragma once

#include <string_view>

#include "setup_validation.hpp"

// Text commands that change one setting, translated into the same Change a setup request uses.
// They only convert units and names. The limits are checked in setup_validation.cpp.
//
// Every function returns false when the text is not such a command.
namespace setting_commands {

// A complete finite or infinite number, such as "3.5" or "1e3".
bool number(std::string_view text, double &value);

// Arguments of the shell commands range, spectrum, resampler, spi and trigger.
bool range(std::string_view arguments, setup::Change &change);
bool spectrum(std::string_view arguments, setup::Change &change);
bool resampler(std::string_view arguments, setup::Change &change);
bool spi(std::string_view arguments, setup::Change &change);
bool trigger(std::string_view arguments, setup::Change &change);

enum class Data { other, invalid, change };
// A line of the data port: LEARN, MODE, HORIZON or K with its value.
Data data_port(std::string_view line, setup::Change &change);

}  // namespace setting_commands
