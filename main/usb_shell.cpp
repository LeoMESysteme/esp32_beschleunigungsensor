#include "usb_shell.hpp"

#include <array>
#include <cinttypes>
#include <cstdio>
#include <string_view>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "tinyusb_cdc_acm.h"
#include "tusb.h"
#include "usb_data.hpp"
#include "xyz_capture.hpp"

namespace usb_shell {
namespace {

constexpr auto PORT = TINYUSB_CDC_ACM_1;

// ANSI colours. Windows Terminal, PuTTY and miniterm render them. Scripts strip them.
#define RESET "\x1b[0m"
#define BOLD "\x1b[1m"
#define DIM "\x1b[2m"
#define RED "\x1b[31m"
#define GREEN "\x1b[32m"
#define YELLOW "\x1b[33m"
#define CYAN "\x1b[36m"

constexpr char PROMPT[] = CYAN "iis3dwb>" RESET " ";

const char *state_name(capture::State state)
{
    switch (state) {
        case capture::State::initialising:
            return "initialising";
        case capture::State::unavailable:
            return "unavailable";
        case capture::State::idle:
            return "idle";
        case capture::State::starting:
            return "starting";
        case capture::State::recording:
            return "recording";
        case capture::State::finished:
            return "finished";
    }
    return "unknown";
}

const char *state_colour(capture::State state)
{
    switch (state) {
        case capture::State::recording:
            return GREEN;
        case capture::State::unavailable:
            return RED;
        case capture::State::idle:
        case capture::State::finished:
            return "";
        default:
            return YELLOW;
    }
}

// Control replies start with "ok", "busy" or "error".
const char *result_colour(std::string_view result)
{
    if (result.starts_with("ok")) {
        return GREEN;
    }
    return result.starts_with("busy") ? YELLOW : RED;
}

class Shell {
public:
    bool service()
    {
        if (!tud_cdc_n_connected(PORT)) {
            offset_ = reply_size_ = line_size_ = 0;
            connected_ = false;
            tud_cdc_n_write_clear(PORT);
            return false;
        }
        if (!connected_) {
            connected_ = true;
            reply("\r\n" BOLD "IIS3DWB vibration logger" RESET DIM
                  " - XIAO ESP32S3, data on the other USB port" RESET
                  "\r\n"
                  "Type " BOLD "help" RESET " for commands.\r\n");
        }
        if (offset_ == reply_size_) {
            read_command();
        }
        if (offset_ == reply_size_) {
            return false;
        }
        const size_t count = tinyusb_cdcacm_write_queue(
            PORT, reinterpret_cast<const uint8_t *>(reply_.data() + offset_),
            reply_size_ - offset_);
        offset_ += count;
        tinyusb_cdcacm_write_flush(PORT, 0);
        return count != 0;
    }

private:
    // Formats one reply and appends the prompt, so every reply ends with it.
    template <typename... Args>
    void reply(const char *format, Args... args)
    {
        const int length = std::snprintf(reply_.data(), reply_.size(), format, args...);
        size_t size = length > 0 && static_cast<size_t>(length) < reply_.size() ? length : 0;
        const int prompt = std::snprintf(reply_.data() + size, reply_.size() - size, "%s", PROMPT);
        size += prompt > 0 && static_cast<size_t>(prompt) < reply_.size() - size ? prompt : 0;
        reply_size_ = size;
        offset_ = 0;
    }

    void result(const char *text)
    {
        reply("%s%s" RESET "\r\n", result_colour(text), text);
    }

    void status()
    {
        const auto stats = capture::snapshot();
        const auto state = capture::state();
        const double estimate = capture::nominal_rate_hz * (1.0 + 0.0015 * stats.frequency_trim);
        const bool errors = stats.fifo_overruns != 0 || stats.spi_errors != 0 ||
                            stats.tag_errors != 0 || stats.dropped_blocks != 0;
        const bool sensor_ok = stats.sensor_id == 0x7B;
        reply(DIM "  Sensor " RESET "  %sid 0x%02X" RESET "\r\n"                       //
              DIM "  State  " RESET "  %s%s" RESET "\r\n"                              //
              DIM "  Rate   " RESET "  %" PRIu32 " Hz nominal, %.2f Hz estimated\r\n"  //
              DIM "  Samples" RESET "  %" PRIu64 "\r\n"                                //
              DIM "  Buffer " RESET "  %" PRIu32 "/%u blocks, peak %" PRIu32 "\r\n"    //
              DIM "  Errors " RESET "  %sfifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32
                  ", dropped %" PRIu32 RESET "\r\n"  //
              DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n",
              sensor_ok ? GREEN : RED, stats.sensor_id, state_colour(state), state_name(state),
              capture::nominal_rate_hz, estimate, stats.samples, capture::queued_blocks(),
              static_cast<unsigned>(capture::ring_blocks), stats.ring_high_water_blocks,
              errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors, stats.tag_errors,
              stats.dropped_blocks, usb_data::mode_name(), gsvmulti::active() ? "on" : "off",
              gsvmulti::missed_ticks());
    }

    void command(std::string_view input)
    {
        if (input.empty()) {
            reply("");
        } else if (input == "help") {
            reply(BOLD "  Command          Action" RESET
                       "\r\n"                                                                   //
                       "  status           Sensor, capture state, rate, buffer and errors\r\n"  //
                       "  sample           Latest X, Y and Z in mg\r\n"                         //
                       "  mode             Show the data port protocol\r\n"                     //
                       "  mode raw         Full-rate binary capture " DIM "(data port closed)" RESET
                       "\r\n"  //
                       "  mode gsvmulti    10 Hz text for GSVmulti " DIM "(data port closed)" RESET
                       "\r\n"  //
                       "  stream on|off    Start or stop GSVmulti output " DIM
                       "(data port open)" RESET "\r\n");
        } else if (input == "mode") {
            reply("mode " BOLD "%s" RESET "\r\n", usb_data::mode_name());
        } else if (input == "mode raw") {
            result(usb_data::control(usb_data::Command::raw));
        } else if (input == "mode gsvmulti") {
            result(usb_data::control(usb_data::Command::gsvmulti));
        } else if (input == "stream on") {
            result(usb_data::control(usb_data::Command::stream_on));
        } else if (input == "stream off") {
            result(usb_data::control(usb_data::Command::stream_off));
        } else if (input == "status") {
            status();
        } else if (input == "sample") {
            const auto stats = capture::snapshot();
            if (stats.has_sample) {
                reply("  x %+10.3f mg   y %+10.3f mg   z %+10.3f mg\r\n", stats.xyz[0] * 0.061,
                      stats.xyz[1] * 0.061, stats.xyz[2] * 0.061);
            } else {
                result("error no sample yet");
            }
        } else {
            result("error unknown command, type help");
        }
    }

    void read_command()
    {
        for (size_t read = 0; read < line_.size(); ++read) {
            uint8_t byte = 0;
            size_t length = 0;
            if (tinyusb_cdcacm_read(PORT, &byte, 1, &length) != ESP_OK || length == 0) {
                return;
            }
            const bool crlf = byte == '\n' && previous_ == '\r';
            previous_ = byte;
            if (crlf) {
                continue;
            }
            if (byte == '\n' || byte == '\r') {
                if (line_size_ > line_.size()) {
                    result("error command too long");
                } else {
                    command(std::string_view(line_.data(), line_size_));
                }
                line_size_ = 0;
                if (reply_size_ != offset_) {
                    return;
                }
            } else if (line_size_ < line_.size()) {
                line_[line_size_++] = static_cast<char>(byte);
            } else {
                line_size_ = line_.size() + 1;
            }
        }
    }

    std::array<char, 48> line_{};
    std::array<char, 1024> reply_{};
    size_t line_size_ = 0;
    size_t reply_size_ = 0;
    size_t offset_ = 0;
    uint8_t previous_ = 0;
    bool connected_ = false;
};

Shell shell;

}  // namespace

void run(void *)
{
    while (true) {
        if (!shell.service()) {
            vTaskDelay(pdMS_TO_TICKS(5));
        }
    }
}

}  // namespace usb_shell
