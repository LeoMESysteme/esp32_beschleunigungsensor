#pragma once

#include <array>
#include <cstddef>
#include <string_view>

#include "sensor_diag.hpp"

// The shell's commands and replies for one connection, without any I/O, so any transport can
// host a shell. Every reply ends with the prompt. A reply stays valid until the next call.
namespace shell {

using TextBuffer = std::array<char, 3584>;

class Session {
public:
    // Forgets the settings of the previous connection, such as colours.
    void reset();
    std::string_view greeting();
    std::string_view execute(std::string_view line);
    std::string_view too_long();

private:
    template <typename... Args>
    std::string_view reply(const char *format, Args... args);
    size_t strip_colours(size_t size);
    std::string_view result(const char *text);
    std::string_view status();
    std::string_view window_stats();
    std::string_view spectrum();
    std::string_view set_spectrum(std::string_view argument);
    std::string_view events();
    std::string_view baseline();
    std::string_view trigger(std::string_view arguments);
    std::string_view spi(std::string_view arguments);
    std::string_view spi_status();
    std::string_view spi_usbgate(std::string_view arguments);
    std::string_view spi_regs();
    std::string_view spi_check();
    std::string_view sensor(std::string_view arguments);
    std::string_view sensor_diag();
    std::string_view sensor_reset();
    std::string_view sensor_burst(bool bad);
    std::string_view sensor_selftest(std::string_view arguments);
    std::string_view print_dump(capture::DumpPoint point);

    std::array<char, 4096> reply_{};
    TextBuffer text_{};
    bool colour_ = false;
};

}  // namespace shell
