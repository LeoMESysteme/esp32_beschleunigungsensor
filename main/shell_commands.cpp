#include "shell_commands.hpp"

#include <cinttypes>
#include <cstdio>

#include "data_stream.hpp"
#include "esp_heap_caps.h"
#include "gsvmulti_stream.hpp"
#include "processing.hpp"
#include "xyz_capture.hpp"

namespace shell {
namespace {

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

std::string_view trim(std::string_view text)
{
    while (!text.empty() && (text.front() == ' ' || text.front() == '\t')) {
        text.remove_prefix(1);
    }
    while (!text.empty() && (text.back() == ' ' || text.back() == '\t')) {
        text.remove_suffix(1);
    }
    return text;
}

}  // namespace

void Session::reset()
{
    colour_ = false;
}

std::string_view Session::greeting()
{
    return reply("\r\n" BOLD "IIS3DWB vibration logger" RESET DIM
                 " - XIAO ESP32S3, data on the other USB port" RESET
                 "\r\n"
                 "Type " BOLD "help" RESET " for commands.\r\n");
}

std::string_view Session::too_long()
{
    return result("error command too long");
}

std::string_view Session::execute(std::string_view line)
{
    const std::string_view input = trim(line);
    if (input.empty()) {
        return reply("");
    }
    if (input == "help") {
        return reply(
            BOLD "  Command          Action" RESET
                 "\r\n"                                                                   //
                 "  status           Sensor, capture state, rate, buffer and errors\r\n"  //
                 "  sample           Latest X, Y and Z in mg\r\n"                         //
                 "  stats            Last 1 s window at 10 kHz and DSP load\r\n"          //
                 "  spectrum         Spectrum interval and strongest frequency per axis\r\n"
                 "  spectrum <s>     Average spectra over s seconds, 0 = off\r\n"  //
                 "  mode             Show the data port protocol\r\n"              //
                 "  mode raw         Full-rate binary capture " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  mode gsvmulti    10 Hz text for GSVmulti " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  stream on|off    Start or stop GSVmulti output " DIM "(data port open)" RESET
                 "\r\n"
                 "  color on|off     ANSI colours for this connection " DIM "(default off)" RESET
                 "\r\n");
    }
    if (input == "color on" || input == "color off") {
        colour_ = input == "color on";
        return result(colour_ ? "ok color on" : "ok color off");
    }
    if (input == "mode") {
        return reply("mode " BOLD "%s" RESET "\r\n", data_stream::mode_name());
    }
    if (input == "mode raw") {
        return result(data_stream::control(data_stream::Command::raw));
    }
    if (input == "mode gsvmulti") {
        return result(data_stream::control(data_stream::Command::gsvmulti));
    }
    if (input == "stream on") {
        return result(data_stream::control(data_stream::Command::stream_on));
    }
    if (input == "stream off") {
        return result(data_stream::control(data_stream::Command::stream_off));
    }
    if (input == "status") {
        return status();
    }
    if (input == "stats") {
        return window_stats();
    }
    if (input == "spectrum") {
        return spectrum();
    }
    if (input.starts_with("spectrum ")) {
        return set_spectrum(trim(input.substr(9)));
    }
    if (input == "sample") {
        const auto stats = capture::snapshot();
        if (!stats.has_sample) {
            return result("error no sample yet");
        }
        return reply("  x %+10.3f mg   y %+10.3f mg   z %+10.3f mg\r\n", stats.xyz[0] * 0.061,
                     stats.xyz[1] * 0.061, stats.xyz[2] * 0.061);
    }
    return result("error unknown command, type help");
}

// Formats one reply and appends the prompt, so every reply ends with it.
template <typename... Args>
std::string_view Session::reply(const char *format, Args... args)
{
    const int length = std::snprintf(reply_.data(), reply_.size(), format, args...);
    size_t size = length > 0 && static_cast<size_t>(length) < reply_.size() ? length : 0;
    const int prompt = std::snprintf(reply_.data() + size, reply_.size() - size, "%s", PROMPT);
    size += prompt > 0 && static_cast<size_t>(prompt) < reply_.size() - size ? prompt : 0;
    return {reply_.data(), colour_ ? size : strip_colours(size)};
}

// Removes SGR sequences (ESC [ ... m). Plain text is the default, because terminals such
// as miniterm without --filter direct print the codes instead of colours.
size_t Session::strip_colours(size_t size)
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

std::string_view Session::result(const char *text)
{
    return reply("%s%s" RESET "\r\n", result_colour(text), text);
}

std::string_view Session::status()
{
    const auto stats = capture::snapshot();
    const auto state = capture::state();
    const double estimate = capture::nominal_rate_hz * (1.0 + 0.0015 * stats.frequency_trim);
    const bool errors = stats.fifo_overruns != 0 || stats.spi_errors != 0 ||
                        stats.tag_errors != 0 || stats.dropped_blocks != 0;
    const bool sensor_ok = stats.sensor_id == 0x7B;
    return reply(DIM "  Sensor " RESET "  %sid 0x%02X" RESET "\r\n"                       //
                 DIM "  State  " RESET "  %s%s" RESET "\r\n"                              //
                 DIM "  Rate   " RESET "  %" PRIu32 " Hz nominal, %.2f Hz estimated\r\n"  //
                 DIM "  Samples" RESET "  %" PRIu64 "\r\n"                                //
                 DIM "  Buffer " RESET "  %" PRIu32 "/%u blocks, peak %" PRIu32 "\r\n"    //
                 DIM "  Errors " RESET "  %sfifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32
                     ", dropped %" PRIu32 RESET "\r\n"                                       //
                 DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n"  //
                 DIM "  Memory " RESET "  %u KB free, largest block %u KB\r\n",
                 sensor_ok ? GREEN : RED, stats.sensor_id, state_colour(state), state_name(state),
                 capture::nominal_rate_hz, estimate, stats.samples, capture::queued_blocks(),
                 static_cast<unsigned>(capture::ring_blocks), stats.ring_high_water_blocks,
                 errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors, stats.tag_errors,
                 stats.dropped_blocks, data_stream::mode_name(), gsvmulti::active() ? "on" : "off",
                 gsvmulti::missed_ticks(),
                 static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_8BIT) / 1024),
                 static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_8BIT) / 1024));
}

std::string_view Session::window_stats()
{
    processing::WindowStats window{};
    if (!processing::latest(window)) {
        return result("error no complete window yet, start a capture");
    }
    const double seconds = static_cast<double>(window.first_index) / processing::output_rate_hz;
    const double load =
        window.busy_us * 100.0 * processing::output_rate_hz / (1e6 * processing::window_samples);
    int length = std::snprintf(
        text_.data(), text_.size(),
        DIM "  Window " RESET "  from %.0f s at %" PRIu32 " Hz, %" PRIu32 " samples, %" PRIu32
            " dropped\r\n" DIM "  DSP    " RESET "  %.1f ms per window, %.1f %% of core 1\r\n" BOLD
            "  Axis        mean m/s2    rms m/s2   peak m/s2   kurtosis" RESET "\r\n",
        seconds, processing::output_rate_hz, processing::window_samples, window.dropped,
        window.busy_us / 1e3, load);
    for (size_t axis = 0; axis < window.axis.size(); ++axis) {
        if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
            break;
        }
        const auto &a = window.axis[axis];
        length += std::snprintf(text_.data() + length, text_.size() - length,
                                "  %c     %+12.5f %11.5f %11.5f %10.3f\r\n", "xyz"[axis], a.mean,
                                a.rms, a.peak, a.kurtosis);
    }
    return reply("%s", text_.data());
}

std::string_view Session::spectrum()
{
    const processing::Config config = processing::active_config();
    const uint32_t wanted = processing::requested_spectrum_interval();
    int length = std::snprintf(text_.data(), text_.size(),
                               DIM "  Interval" RESET " %" PRIu32 " s%s, config %" PRIu32 "\r\n",
                               config.spectrum_interval_s,
                               wanted != config.spectrum_interval_s ? " (change pending)" : "",
                               config.number);
    processing::SpectrumSummary summary{};
    if (!processing::latest(summary)) {
        return reply("%s  no spectrum yet, start a capture\r\n", text_.data());
    }
    length +=
        std::snprintf(text_.data() + length, text_.size() - length,
                      DIM "  Period  " RESET " from %.0f s, %.0f s, %u segments, %" PRIu32
                          " dropped\r\n" BOLD "  Axis   strongest Hz   amplitude m/s2" RESET "\r\n",
                      static_cast<double>(summary.first_index) / processing::output_rate_hz,
                      static_cast<double>(summary.period_samples) / processing::output_rate_hz,
                      static_cast<unsigned>(summary.segments), summary.dropped);
    for (size_t axis = 0; axis < summary.peak_hz.size(); ++axis) {
        if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
            break;
        }
        length += std::snprintf(text_.data() + length, text_.size() - length,
                                "  %c     %12.1f %16.5f\r\n", "xyz"[axis], summary.peak_hz[axis],
                                summary.peak_amplitude[axis]);
    }
    return reply("%s", text_.data());
}

std::string_view Session::set_spectrum(std::string_view argument)
{
    uint32_t seconds = 0;
    if (argument.empty() || argument.size() > 4) {
        return result("error use spectrum 0..3600");
    }
    for (const char ch : argument) {
        if (ch < '0' || ch > '9') {
            return result("error use spectrum 0..3600");
        }
        seconds = seconds * 10 + static_cast<uint32_t>(ch - '0');
    }
    if (!processing::set_spectrum_interval(seconds)) {
        return result("error use spectrum 0..3600");
    }
    std::snprintf(text_.data(), text_.size(), "ok spectrum %" PRIu32 " s%s", seconds,
                  seconds == 0 ? " (off)" : "");
    return result(text_.data());
}

}  // namespace shell
