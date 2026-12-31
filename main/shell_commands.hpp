#pragma once

#include <array>
#include <cstddef>
#include <string_view>

#include "data_stream.hpp"
#include "setup_validation.hpp"

// The shell's commands and replies for one connection, without any I/O, so any transport can
// host a shell. Every reply ends with the prompt. A reply stays valid until the next call.
namespace shell {

class Session {
public:
    // Forgets the settings of the previous connection, such as colours.
    void reset();
    std::string_view greeting();
    std::string_view execute(std::string_view line);
    std::string_view too_long();
    // Machine mode: a complete request of a frame, or the reason a frame was dropped.
    std::string_view frame(std::string_view request);
    std::string_view frame_refused(const char *error);

private:
    template <typename... Args>
    std::string_view reply(const char *format, Args... args);
    size_t strip_colours(size_t size);
    std::string_view result(const char *text);
    std::string_view change(const setup::Change &wanted, const char *done, double scale = 1,
                            const char *unit = nullptr, const char *held = nullptr);
    std::string_view saved(const char *done);
    std::string_view connection(data_stream::Command command);
    std::string_view status();
    std::string_view acquisition_status();
    std::string_view bearing_status();
    std::string_view autonomous(bool on);
    std::string_view window_stats();
    std::string_view spectrum();
    std::string_view set_spectrum(std::string_view argument);
    std::string_view events();
    std::string_view baseline();
    std::string_view trigger(std::string_view arguments);
    std::string_view spi(std::string_view arguments);
    std::string_view spi_status();
    std::string_view preset_list();
    std::string_view store_status();
    std::string_view setup_command(std::string_view argument);
    std::string_view wifi(std::string_view arguments);

    std::array<char, 2560> reply_{};
    std::array<char, 2304> text_{};  // `baseline` with the rule B table needs about 1.8 KB
    bool colour_ = false;
};

}  // namespace shell
