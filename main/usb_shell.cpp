#include "usb_shell.hpp"

#include <array>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <string_view>

#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "monitor.hpp"
#include "processing.hpp"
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
            connected_at_ = 0;
            escape_ = Escape::none;
            colour_ = false;
            tud_cdc_n_write_clear(PORT);
            return false;
        }
        if (!connected_) {
            // Windows terminals and pyserial raise DTR before they purge the receive buffer.
            // A greeting sent in that gap is lost, so wait until the port has settled.
            const TickType_t now = xTaskGetTickCount();
            if (connected_at_ == 0) {
                connected_at_ = now == 0 ? 1 : now;
            }
            if (now - connected_at_ < GREETING_DELAY) {
                return false;
            }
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
        reply_size_ = colour_ ? size : strip_colours(size);
        offset_ = 0;
    }

    // Removes SGR sequences (ESC [ ... m). Plain text is the default, because terminals such
    // as miniterm without --filter direct print the codes instead of colours.
    size_t strip_colours(size_t size)
    {
        size_t out = 0;
        for (size_t in = 0; in < size; ++in) {
            if (reply_[in] == '\x1b' && in + 1 < size && reply_[in + 1] == '[') {
                in += 2;
                while (in < size && reply_[in] != 'm') {
                    ++in;
                }
                continue;
            }
            reply_[out++] = reply_[in];
        }
        return out;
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
                  ", dropped %" PRIu32 RESET "\r\n"                                       //
              DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n"  //
              DIM "  Memory " RESET "  %u KB free, largest block %u KB, PSRAM %u KB free\r\n",
              sensor_ok ? GREEN : RED, stats.sensor_id, state_colour(state), state_name(state),
              capture::nominal_rate_hz, estimate, stats.samples, capture::queued_blocks(),
              static_cast<unsigned>(capture::ring_blocks), stats.ring_high_water_blocks,
              errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors, stats.tag_errors,
              stats.dropped_blocks, usb_data::mode_name(), gsvmulti::active() ? "on" : "off",
              gsvmulti::missed_ticks(),
              static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024),
              static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024),
              static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024));
    }

    void window_stats()
    {
        processing::WindowStats window{};
        if (!processing::latest(window)) {
            result("error no complete window yet, start a capture");
            return;
        }
        const double seconds = static_cast<double>(window.first_index) / processing::output_rate_hz;
        const double load = window.busy_us * 100.0 * processing::output_rate_hz /
                            (1e6 * processing::window_samples);
        int length = std::snprintf(
            text_.data(), text_.size(),
            DIM "  Window " RESET "  from %.0f s at %" PRIu32 " Hz, %" PRIu32 " samples, %" PRIu32
                " dropped\r\n" DIM "  DSP    " RESET
                "  %.1f ms per window, %.1f %% of core 1\r\n" BOLD
                "  Axis        mean m/s2    rms m/s2   peak m/s2   kurtosis" RESET "\r\n",
            seconds, processing::output_rate_hz, processing::window_samples, window.dropped,
            window.busy_us / 1e3, load);
        for (size_t axis = 0; axis < window.axis.size(); ++axis) {
            if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
                break;
            }
            const auto &a = window.axis[axis];
            length += std::snprintf(text_.data() + length, text_.size() - length,
                                    "  %c     %+12.5f %11.5f %11.5f %10.3f\r\n", "xyz"[axis],
                                    a.mean, a.rms, a.peak, a.kurtosis);
        }
        reply("%s", text_.data());
    }

    void spectrum()
    {
        const processing::Config config = processing::active_config();
        const uint32_t wanted = processing::requested_spectrum_interval();
        int length = std::snprintf(
            text_.data(), text_.size(),
            DIM "  Interval" RESET " %" PRIu32 " s%s, config %" PRIu32 "\r\n",
            config.spectrum_interval_s,
            wanted != config.spectrum_interval_s ? " (change pending)" : "", config.number);
        processing::SpectrumSummary summary{};
        if (!processing::latest(summary)) {
            reply("%s  no spectrum yet, start a capture\r\n", text_.data());
            return;
        }
        length += std::snprintf(
            text_.data() + length, text_.size() - length,
            DIM "  Period  " RESET " from %.0f s, %.0f s, %u segments, %" PRIu32 " dropped\r\n" BOLD
                "  Axis   strongest Hz   amplitude m/s2" RESET "\r\n",
            static_cast<double>(summary.first_index) / processing::output_rate_hz,
            static_cast<double>(summary.period_samples) / processing::output_rate_hz,
            static_cast<unsigned>(summary.segments), summary.dropped);
        for (size_t axis = 0; axis < summary.peak_hz.size(); ++axis) {
            if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
                break;
            }
            length += std::snprintf(text_.data() + length, text_.size() - length,
                                    "  %c     %12.1f %16.5f\r\n", "xyz"[axis],
                                    summary.peak_hz[axis], summary.peak_amplitude[axis]);
        }
        reply("%s", text_.data());
    }

    void set_spectrum(std::string_view argument)
    {
        uint32_t seconds = 0;
        if (argument.empty() || argument.size() > 4) {
            result("error use spectrum 0..3600");
            return;
        }
        for (const char ch : argument) {
            if (ch < '0' || ch > '9') {
                result("error use spectrum 0..3600");
                return;
            }
            seconds = seconds * 10 + static_cast<uint32_t>(ch - '0');
        }
        if (!processing::set_spectrum_interval(seconds)) {
            result("error use spectrum 0..3600");
            return;
        }
        std::snprintf(text_.data(), text_.size(), "ok spectrum %" PRIu32 " s%s", seconds,
                      seconds == 0 ? " (off)" : "");
        result(text_.data());
    }

    static const char *phase_name(monitor::Phase phase)
    {
        switch (phase) {
            case monitor::Phase::off:
                return "off";
            case monitor::Phase::learning:
                return "learning";
            case monitor::Phase::armed:
                return "armed";
            case monitor::Phase::event:
                return "event";
        }
        return "unknown";
    }

    void events()
    {
        const monitor::Status state = monitor::status();
        const monitor::Settings settings = monitor::settings();
        reply(
            DIM "  Phase   " RESET " %s%s" RESET "\r\n"  //
            DIM "  Baseline" RESET " %" PRIu32 " windows learned, %u minutes, learn %" PRIu32
                " s\r\n"  //
            DIM "  Events  " RESET " %" PRIu32 " since boot, active %" PRIu32 ", %" PRIu32
                " frames dropped\r\n"                                                     //
            DIM "  Trigger " RESET " k %.1f, floor rms %.3f peak %.3f kurtosis %.1f\r\n"  //
            DIM "  Raw     " RESET " pre %" PRIu32 " s, post %" PRIu32 " s, max %" PRIu32 " s\r\n",
            state.phase == monitor::Phase::event ? YELLOW : "", phase_name(state.phase),
            state.learned_windows, static_cast<unsigned>(state.minutes), settings.learn_s,
            state.events, state.active_id, state.dropped_frames, settings.k, settings.floor[0],
            settings.floor[1], settings.floor[2], settings.pre_s, settings.post_s, settings.max_s);
    }

    void baseline()
    {
        const monitor::Status state = monitor::status();
        static constexpr const char *FEATURES[] = {"rms", "peak", "kurt"};
        int length = std::snprintf(text_.data(), text_.size(),
                                   BOLD
                                   "  Channel       median        mad    trigger        end"
                                   "       last" RESET "\r\n");
        for (size_t channel = 0; channel < monitor::channels; ++channel) {
            if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
                break;
            }
            const auto &c = state.channel[channel];
            length += std::snprintf(text_.data() + length, text_.size() - length,
                                    "  %c %-4s %12.5f %10.5f %10.5f %10.5f %10.5f\r\n",
                                    "xyz"[channel / monitor::features],
                                    FEATURES[channel % monitor::features], c.median, c.mad, c.on,
                                    c.off, c.last);
        }
        reply("%s", text_.data());
    }

    // Parses a non-negative number. Returns false for anything else.
    static bool number(std::string_view text, float &value)
    {
        char buffer[16];
        if (text.empty() || text.size() >= sizeof(buffer)) {
            return false;
        }
        text.copy(buffer, text.size());
        buffer[text.size()] = '\0';
        char *end = nullptr;
        value = std::strtof(buffer, &end);
        return end == buffer + text.size() && value >= 0.0f && value < 1e9f;
    }

    void trigger(std::string_view arguments)
    {
        monitor::Settings settings = monitor::settings();
        const size_t space = arguments.find(' ');
        const std::string_view name = arguments.substr(0, space);
        const std::string_view rest =
            space == std::string_view::npos ? std::string_view{} : trim(arguments.substr(space));
        float value = 0.0f;
        bool parsed = true;
        if (name == "on" || name == "off") {
            settings.enabled = name == "on";
        } else if (name == "floor") {
            const size_t gap = rest.find(' ');
            const std::string_view feature = rest.substr(0, gap);
            const size_t index = feature == "rms"    ? 0
                                 : feature == "peak" ? 1
                                 : feature == "kurt" ? 2
                                                     : 3;
            parsed =
                index < 3 && gap != std::string_view::npos && number(trim(rest.substr(gap)), value);
            if (parsed) {
                settings.floor[index] = value;
            }
        } else if (number(rest, value)) {
            const auto seconds = static_cast<uint32_t>(value);
            if (name == "k") {
                settings.k = value;
            } else if (name == "learn") {
                settings.learn_s = seconds;
            } else if (name == "pre") {
                settings.pre_s = seconds;
            } else if (name == "post") {
                settings.post_s = seconds;
            } else if (name == "max") {
                settings.max_s = seconds;
            } else {
                parsed = false;
            }
        } else {
            parsed = false;
        }
        if (!parsed || !monitor::set_settings(settings)) {
            result(
                "error use trigger on|off, k 1..100, floor rms|peak|kurt <v>, learn, pre, post, "
                "max <s>");
            return;
        }
        result("ok trigger, takes effect at the next window");
    }

    void command(std::string_view input)
    {
        if (input.empty()) {
            reply("");
        } else if (input == "help") {
            reply(BOLD
                  "  Command          Action" RESET
                  "\r\n"                                                                   //
                  "  status           Sensor, capture state, rate, buffer and errors\r\n"  //
                  "  sample           Latest X, Y and Z in mg\r\n"                         //
                  "  stats            Last 1 s window at 10 kHz and DSP load\r\n"          //
                  "  spectrum         Spectrum interval and strongest frequency per axis\r\n"
                  "  spectrum <s>     Average spectra over s seconds, 0 = off\r\n"  //
                  "  events           Monitoring phase, baseline progress and events\r\n"
                  "  baseline         Median, MAD and thresholds per axis and feature\r\n"
                  "  baseline reset   Forget the baseline and learn again\r\n"
                  "  trigger ...      on|off, k <x>, floor rms|peak|kurt <x>,\r\n"
                  "                   learn|pre|post|max <s>\r\n"       //
                  "  mode             Show the data port protocol\r\n"  //
                  "  mode raw         Full-rate binary capture " DIM "(data port closed)" RESET
                  "\r\n"  //
                  "  mode gsvmulti    10 Hz text for GSVmulti " DIM "(data port closed)" RESET
                  "\r\n"  //
                  "  stream on|off    Start or stop GSVmulti output " DIM "(data port open)" RESET
                  "\r\n"
                  "  color on|off     ANSI colours for this connection " DIM "(default off)" RESET
                  "\r\n");
        } else if (input == "color on" || input == "color off") {
            colour_ = input == "color on";
            result(colour_ ? "ok color on" : "ok color off");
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
        } else if (input == "stats") {
            window_stats();
        } else if (input == "events") {
            events();
        } else if (input == "baseline") {
            baseline();
        } else if (input == "baseline reset") {
            monitor::request_baseline_reset();
            result("ok baseline reset at the next window");
        } else if (input == "trigger") {
            events();
        } else if (input.starts_with("trigger ")) {
            trigger(trim(input.substr(8)));
        } else if (input == "spectrum") {
            spectrum();
        } else if (input.starts_with("spectrum ")) {
            set_spectrum(trim(input.substr(9)));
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
            if (skip_escape(byte)) {
                continue;
            }
            if (byte == '\n' || byte == '\r') {
                if (line_size_ > line_.size()) {
                    result("error command too long");
                } else {
                    command(trim(std::string_view(line_.data(), line_size_)));
                }
                line_size_ = 0;
                if (reply_size_ != offset_) {
                    return;
                }
            } else if (byte == '\b' || byte == 0x7F) {
                // Backspace and DEL edit the line, as in a terminal with local echo.
                if (line_size_ != 0 && line_size_ <= line_.size()) {
                    --line_size_;
                }
            } else if (byte < 0x20 && byte != '\t') {
                continue;
            } else if (line_size_ < line_.size()) {
                line_[line_size_++] = static_cast<char>(byte);
            } else {
                line_size_ = line_.size() + 1;
            }
        }
    }

    // Drops terminal escape sequences such as arrow keys: ESC, then ESC [ or ESC O
    // followed by parameter bytes up to a final byte from @ to ~.
    bool skip_escape(uint8_t byte)
    {
        switch (escape_) {
            case Escape::none:
                if (byte != 0x1B) {
                    return false;
                }
                escape_ = Escape::start;
                return true;
            case Escape::start:
                escape_ = byte == '[' || byte == 'O' ? Escape::sequence : Escape::none;
                return true;
            case Escape::sequence:
                if (byte >= 0x40 && byte <= 0x7E) {
                    escape_ = Escape::none;
                }
                return true;
        }
        return false;
    }

    static std::string_view trim(std::string_view text)
    {
        while (!text.empty() && (text.front() == ' ' || text.front() == '\t')) {
            text.remove_prefix(1);
        }
        while (!text.empty() && (text.back() == ' ' || text.back() == '\t')) {
            text.remove_suffix(1);
        }
        return text;
    }

    enum class Escape : uint8_t { none, start, sequence };

    std::array<char, 48> line_{};
    std::array<char, 2048> reply_{};
    Escape escape_ = Escape::none;
    std::array<char, 1536> text_{};
    static constexpr TickType_t GREETING_DELAY = pdMS_TO_TICKS(50);
    TickType_t connected_at_ = 0;
    size_t line_size_ = 0;
    size_t reply_size_ = 0;
    size_t offset_ = 0;
    uint8_t previous_ = 0;
    bool connected_ = false;
    bool colour_ = false;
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
