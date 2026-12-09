#include "shell_commands.hpp"

#include <algorithm>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>

#include "data_stream.hpp"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "gsvmulti_stream.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "sensor_diag.hpp"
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

const char *phase_name(monitor::Phase phase)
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

// Parses a non-negative number. Returns false for anything else.
bool number(std::string_view text, float &value)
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
                 "  events           Monitoring phase, baseline progress and events\r\n"
                 "  baseline         Median, MAD and thresholds per axis and feature\r\n"
                 "  baseline reset   Forget the baseline and learn again\r\n"
                 "  trigger rhythm <v>  Set impact detector threshold (0 = off)\r\n"
                 "  trigger accept      Confirm the current good-run rhythm\r\n"
                 "  trigger ...      on|off, k <x>, floor rms|peak|kurt <x>,\r\n"
                 "                   learn|pre|post|max <s>\r\n"  //
                 "  resampler plain|dsp  Resampler loop or ESP-DSP, next capture\r\n"
                 "  spi              SPI clock and burst mode, next and last capture\r\n"
                 "  spi clock <MHz>  1 to 10 MHz for the next capture\r\n"
                 "  spi poll|dma|nodma  Burst by polling, by DMA with interrupt, or polling\r\n"
                 "                   on a bus without DMA, next capture\r\n"
                 "  spi drive 0..3   Pad drive of SCK, MOSI and CS, default 2, next capture\r\n"
                 "  spi cs d3|d4     CS on pad D3 (GPIO4, default) or D4 (GPIO5), next capture\r\n"
                 "  spi mode 0|3     SPI mode 0 (default) or 3 (SCK idles high), next capture\r\n"
                 "  sensor int1 on|off  FIFO watermark on INT1 (default) or INT1 off and\r\n"
                 "                   timed reads every 4 ms, applied with a sensor reset\r\n"
                 "  sensor wtm <n>   FIFO watermark 1..511 (default 64), with a sensor reset\r\n"
                 "  spi quiet 0..7   Quiet bursts: 1 process after the burst, 2 suspend the\r\n"
                 "                   TinyUSB task, 4 hold core 0. Takes effect at once\r\n"
                 "  spi regs         Read all sensor registers and compare them\r\n"
                 "  spi check        Register read check at the next capture clock\r\n"
                 "  sensor diag      Last session, error, tag fault, check and dumps\r\n"
                 "  sensor dump <p>  Stored register dump, see sensor diag for points\r\n"
                 "  sensor burst bad|good  Hex dump of the bad or the previous good burst\r\n"
                 "  sensor reset     SW_RESET, configure at 1 MHz, read back and check\r\n"
                 "  sensor sentinel on|off  CTRL10_C marker that tells a reset from zero\r\n"
                 "                   writes, applied with a sensor reset\r\n"
                 "  sensor selftest  Stored result of the self-test without a host\r\n"
                 "  sensor selftest <runs> <s>  Arm it for the next boot, LED blinks while\r\n"
                 "                   it runs\r\n"
                 "  mode             Show the data port protocol\r\n"  //
                 "  mode raw         Full-rate binary capture " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  mode monitor     Binary monitoring " DIM "(data port closed)" RESET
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
    if (input == "mode monitor") {
        return result(data_stream::control(data_stream::Command::monitor));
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
    if (input == "events" || input == "trigger") {
        return events();
    }
    if (input == "baseline") {
        return baseline();
    }
    if (input == "baseline reset") {
        monitor::request_baseline_reset();
        return result("ok baseline reset at the next window");
    }
    if (input.starts_with("trigger ")) {
        return trigger(trim(input.substr(8)));
    }
    if (input == "spectrum") {
        return spectrum();
    }
    if (input.starts_with("spectrum ")) {
        return set_spectrum(trim(input.substr(9)));
    }
    if (input == "resampler plain" || input == "resampler dsp") {
        processing::set_resampler_dsp(input == "resampler dsp");
        return result("ok resampler, takes effect at the next capture");
    }
    if (input == "spi") {
        return spi_status();
    }
    if (input == "spi regs") {
        return spi_regs();
    }
    if (input == "spi check") {
        return spi_check();
    }
    if (input.starts_with("sensor ")) {
        return sensor(trim(input.substr(7)));
    }
    if (input.starts_with("spi ")) {
        return spi(trim(input.substr(4)));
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
    char load[64] = "no figures, start a capture";
    if (stats.has_load) {
        std::snprintf(load, sizeof(load), "%.1f %% busy, SPI %.1f %% (%.0f us per block)",
                      stats.core1_busy_percent, stats.spi_percent, stats.spi_us_per_block);
    }
    return reply(
        DIM "  Sensor " RESET "  %sid 0x%02X" RESET "\r\n"                       //
        DIM "  State  " RESET "  %s%s" RESET "\r\n"                              //
        DIM "  Rate   " RESET "  %" PRIu32 " Hz nominal, %.2f Hz estimated\r\n"  //
        DIM "  Samples" RESET "  %" PRIu64 "\r\n"                                //
        DIM "  Buffer " RESET "  %" PRIu32 "/%u blocks, peak %" PRIu32 "\r\n"    //
        DIM "  Errors " RESET "  %sfifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32
            ", dropped %" PRIu32 RESET "\r\n"                                            //
        DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n"       //
        DIM "  Memory " RESET "  %u KB free, largest block %u KB, PSRAM %u KB free\r\n"  //
        DIM "  Core 1 " RESET "  %s\r\n",
        sensor_ok ? GREEN : RED, stats.sensor_id, state_colour(state), state_name(state),
        capture::nominal_rate_hz, estimate, stats.samples, capture::queued_blocks(),
        static_cast<unsigned>(capture::ring_blocks), stats.ring_high_water_blocks,
        errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors, stats.tag_errors,
        stats.dropped_blocks, data_stream::mode_name(), gsvmulti::active() ? "on" : "off",
        gsvmulti::missed_ticks(),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024), load);
}

std::string_view Session::spi(std::string_view arguments)
{
    if (arguments.size() == 7 && arguments.starts_with("quiet ") && arguments[6] >= '0' &&
        arguments[6] <= '7') {
        capture::set_quiet(static_cast<uint8_t>(arguments[6] - '0'));
        return result("ok quiet mode set, counters reset");
    }
    auto settings = capture::spi_settings();
    float value = 0.0f;
    if (arguments == "poll") {
        settings.mode = capture::BurstMode::poll;
    } else if (arguments == "dma") {
        settings.mode = capture::BurstMode::dma;
    } else if (arguments == "nodma") {
        settings.mode = capture::BurstMode::nodma;
    } else if (arguments.size() == 7 && arguments.starts_with("drive ") && arguments[6] >= '0' &&
               arguments[6] <= '3') {
        settings.drive = arguments[6] - '0';
    } else if (arguments == "cs d3" || arguments == "cs d4") {
        settings.cs_gpio = arguments == "cs d3" ? 4 : 5;
    } else if (arguments == "mode 0" || arguments == "mode 3") {
        settings.spi_mode = arguments == "mode 0" ? 0 : 3;
    } else if (arguments.starts_with("clock ") && number(trim(arguments.substr(6)), value) &&
               value >= 1.0f && value <= 10.0f) {
        settings.clock_hz = static_cast<int>(value * 1e6f + 0.5f);
    } else {
        return result(
            "error use spi clock 1..10 (MHz), spi poll|dma|nodma, spi drive 0..3, spi cs d3|d4, "
            "spi mode 0|3, "
            "spi regs or spi check");
    }
    if (!capture::set_spi(settings.clock_hz, settings.mode, settings.drive, settings.cs_gpio,
                          settings.spi_mode)) {
        return result("busy stop the capture first");
    }
    return result("ok spi, takes effect at the next capture");
}

std::string_view Session::spi_status()
{
    const auto settings = capture::spi_settings();
    const auto stats = capture::snapshot();
    const auto quiet = capture::quiet_stats();
    return reply(DIM "  Next   " RESET "  %.1f MHz, %s, drive %d, CS GPIO%d, mode %d\r\n"  //
                 DIM "  Last   " RESET "  %d kHz actual, %s, register check %s%" PRIu32
                     " mismatches" RESET "\r\n"  //
                 DIM "  Quiet  " RESET "  mode %u, bursts %" PRIu32 ", core 0 late %" PRIu32
                     ", longest hold %" PRIu32 " us\r\n",
                 settings.clock_hz / 1e6, capture::burst_mode_name(settings.mode), settings.drive,
                 settings.cs_gpio, settings.spi_mode, stats.spi_clock_khz,
                 capture::burst_mode_name(stats.spi_mode),
                 stats.clock_check_mismatches ? RED : GREEN, stats.clock_check_mismatches,
                 quiet.mask, quiet.bursts, quiet.core0_late, quiet.longest_hold_us);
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
            " dropped\r\n" DIM "  DSP    " RESET "  %.1f ms per window, %.1f %% of core 1\r\n" DIM
            "  Split  " RESET
            "  resampler %.1f (%s), statistics %.1f, spectrum %.1f, monitor %.1f ms"
            "\r\n" BOLD "  Axis        mean m/s2    rms m/s2   peak m/s2   kurtosis" RESET "\r\n",
        seconds, processing::output_rate_hz, processing::window_samples, window.dropped,
        window.busy_us / 1e3, load, window.part_us[0] / 1e3,
        processing::resampler_dsp() ? "dsp" : "plain", window.part_us[1] / 1e3,
        window.part_us[2] / 1e3, window.part_us[3] / 1e3);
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

std::string_view Session::events()
{
    const monitor::Status state = monitor::status();
    const monitor::Settings settings = monitor::settings();
    return reply(
        DIM "  Phase   " RESET " %s%s" RESET "\r\n"  //
        DIM "  Baseline" RESET " %" PRIu32 " windows learned, %u minutes, learn %" PRIu32
            " s\r\n"  //
        DIM "  Events  " RESET " %" PRIu32 " since boot, active %" PRIu32 ", %" PRIu32
            " frames dropped\r\n"                                                     //
        DIM "  Trigger " RESET " k %.1f, floor rms %.3f peak %.3f kurtosis %.1f\r\n"  //
        DIM "  Raw     " RESET " pre %" PRIu32 " s, post %" PRIu32 " s, max %" PRIu32 " s\r\n" DIM
            "  Rhythm  " RESET " %s, threshold %.3f, learned %u, period %.2f ms +/- %.2f ms\r\n" DIM
            "  Impacts " RESET " normal %" PRIu32 ", extra %" PRIu32 ", missing %" PRIu32
            ", strength notes %" PRIu32 ", strength alarms %" PRIu32 "\r\n" DIM "  Extra   " RESET
            " %s, incidents %" PRIu32 ", last sample %" PRIu64 "\r\n",
        state.phase == monitor::Phase::event ? YELLOW : "", phase_name(state.phase),
        state.learned_windows, static_cast<unsigned>(state.minutes), settings.learn_s, state.events,
        state.active_id, state.dropped_frames, settings.k, settings.floor[0], settings.floor[1],
        settings.floor[2], settings.pre_s, settings.post_s, settings.max_s,
        !settings.enabled || settings.rhythm_threshold == 0 ? "off"
        : state.rhythm.accepted                             ? "armed"
        : state.rhythm.acceptance_rejected                  ? "training rejected"
                                                            : "training",
        settings.rhythm_threshold, static_cast<unsigned>(state.rhythm.learning_impacts),
        state.rhythm.period_ms, state.rhythm.tolerance_ms, state.rhythm.normal, state.rhythm.extra,
        state.rhythm.missing, state.rhythm.strength_observations, state.rhythm.strength_alarms,
        state.rhythm.extra_open ? "open" : "closed", state.rhythm.extra_incidents,
        state.rhythm.last_extra);
}

std::string_view Session::baseline()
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
        length += std::snprintf(
            text_.data() + length, text_.size() - length,
            "  %c %-4s %12.5f %10.5f %10.5f %10.5f %10.5f\r\n", "xyz"[channel / monitor::features],
            FEATURES[channel % monitor::features], c.median, c.mad, c.on, c.off, c.last);
    }
    return reply("%s", text_.data());
}

std::string_view Session::trigger(std::string_view arguments)
{
    monitor::Settings settings = monitor::settings();
    const size_t space = arguments.find(' ');
    const std::string_view name = arguments.substr(0, space);
    const std::string_view rest =
        space == std::string_view::npos ? std::string_view{} : trim(arguments.substr(space));
    float value = 0.0f;
    bool parsed = true;
    if (name == "accept" && rest.empty()) {
        if (!settings.enabled || settings.rhythm_threshold == 0) {
            return result("error enable trigger rhythm first");
        }
        const auto rhythm = monitor::status().rhythm;
        if (rhythm.accepted) {
            return result("error rhythm already armed. Reset the baseline before relearning");
        }
        if (rhythm.learning_impacts < 10) {
            return result("error at least 10 training impacts are needed");
        }
        monitor::request_rhythm_accept();
        return result("ok rhythm acceptance queued. Check events for armed");
    }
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
    } else if (name == "rhythm") {
        parsed = number(rest, value);
        if (parsed) {
            settings.rhythm_threshold = value;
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
        return result(
            "error use trigger on|off, k 1..100, floor rms|peak|kurt <v>, learn, pre, post, "
            "max <s>, rhythm <0..100>, accept");
    }
    return result("ok trigger, takes effect at the next window");
}

// Diagnostics ---------------------------------------------------------------------------------

namespace {

const char *request_error(esp_err_t error)
{
    switch (error) {
        case ESP_ERR_INVALID_STATE:
            return "busy stop the capture first";
        case ESP_ERR_TIMEOUT:
            return "error the capture task did not answer";
        default:
            return nullptr;
    }
}

double seconds(uint64_t us)
{
    return static_cast<double>(us) / 1e6;
}

// Appends formatted text to `text` at `length`. Keeps `length` within the buffer.
template <typename... Args>
void append(TextBuffer &text, int &length, const char *format, Args... args)
{
    if (length < 0 || static_cast<size_t>(length) >= text.size()) {
        return;
    }
    const int added = std::snprintf(text.data() + length, text.size() - length, format, args...);
    if (added > 0) {
        length = std::min<int>(length + added, static_cast<int>(text.size()) - 1);
    }
}

void append_dump_summary(TextBuffer &text, int &length, const capture::DumpRecord &record)
{
    const auto summary = iis3dwb::summarize(record.dump, record.fifo_on);
    const auto verdict = capture::classify_dump(record.dump, record.fifo_on);
    append(text, length,
           "session %" PRIu32 " at %.3f s, %s, %u mismatches, %u at reset value, %s\r\n",
           record.session, seconds(record.time_us), esp_err_to_name(record.dump.error),
           summary.mismatches, summary.at_reset_value, capture::error_class_name(verdict));
}

void append_check(TextBuffer &text, int &length, const iis3dwb::CheckReport &check)
{
    append(text, length,
           "%d kHz actual, %" PRIu32 " rounds in %.1f ms, " BOLD "%" PRIu32 " mismatches" RESET
           ", driver %s\r\n",
           check.actual_khz, check.rounds, check.duration_us / 1e3, check.mismatches,
           esp_err_to_name(check.driver_error));
    if (check.driver_error != ESP_OK) {
        append(text, length, "             driver error in round %" PRIu32 "\r\n",
               check.driver_error_round);
    }
    for (const auto &reg : check.reg) {
        const char *name = "?";
        for (const auto &spec : iis3dwb::registers()) {
            if (spec.address == reg.address) {
                name = spec.name;
            }
        }
        append(text, length,
               "             %-10s 0x%02X expect 0x%02X: %s%4" PRIu32 " bad" RESET ", read", name,
               reg.address, reg.expected, reg.mismatches ? RED : GREEN, reg.mismatches);
        for (const auto &seen : reg.values) {
            if (seen.count) {
                append(text, length, " 0x%02X x%" PRIu32, seen.value, seen.count);
            }
        }
        if (reg.other_values) {
            append(text, length, " other x%" PRIu32, reg.other_values);
        }
        append(text, length, "\r\n");
    }
    for (const auto *bad : {&check.first_bad, &check.last_bad}) {
        if (bad->valid) {
            append(text, length,
                   "             %s bad read: round %" PRIu32 ", register 0x%02X = 0x%02X\r\n",
                   bad == &check.first_bad ? "first" : "last ", bad->round, bad->address,
                   bad->value);
        }
    }
}

}  // namespace

std::string_view Session::print_dump(capture::DumpPoint point)
{
    const capture::DiagnosticsView diag;
    const auto &record = diag->dumps[static_cast<size_t>(point)];
    if (!record.valid) {
        return result("error no dump at this point yet");
    }
    int length = 0;
    append(text_, length, DIM "  Dump    " RESET " %s, ", capture::dump_point_name(point));
    append_dump_summary(text_, length, record);
    append(text_, length, BOLD "  Register      Addr  Read  Expect  Reset  Result" RESET "\r\n");
    const auto &specs = iis3dwb::registers();
    for (size_t i = 0; i < specs.size(); ++i) {
        const auto &spec = specs[i];
        const uint8_t value = record.dump.value[i];
        const uint8_t expected = iis3dwb::expected_value(i, record.fifo_on);
        const char *verdict = GREEN "ok" RESET;
        if (spec.kind == iis3dwb::RegisterKind::status) {
            verdict = DIM "status" RESET;
        } else if (!iis3dwb::register_matches(i, value, record.fifo_on)) {
            verdict = ((value ^ spec.reset) & spec.mask) == 0 ? RED "MISMATCH, reset value" RESET
                                                              : RED "MISMATCH" RESET;
        }
        if (spec.kind == iis3dwb::RegisterKind::status) {
            append(text_, length, "  %-12s  0x%02X  0x%02X     --     --  %s\r\n", spec.name,
                   spec.address, value, verdict);
        } else if (spec.kind == iis3dwb::RegisterKind::trim) {
            append(text_, length, "  %-12s  0x%02X  0x%02X   0x%02X  trim   %s\r\n", spec.name,
                   spec.address, value, expected, verdict);
        } else {
            append(text_, length, "  %-12s  0x%02X  0x%02X   0x%02X   0x%02X  %s%s\r\n", spec.name,
                   spec.address, value, expected, spec.reset, verdict,
                   spec.mask != 0xFF ? DIM " (masked)" RESET : "");
        }
    }
    return reply("%s", text_.data());
}

std::string_view Session::spi_regs()
{
    const esp_err_t error = capture::request_diagnostics(capture::DiagRequest::dump);
    if (const char *refused = request_error(error)) {
        return result(refused);
    }
    return print_dump(capture::DumpPoint::manual);
}

std::string_view Session::spi_check()
{
    const esp_err_t error = capture::request_diagnostics(capture::DiagRequest::check);
    if (const char *refused = request_error(error)) {
        return result(refused);
    }
    const capture::DiagnosticsView diag;
    int length = 0;
    append(text_, length, DIM "  Check   " RESET " ");
    append_check(text_, length, diag->check);
    return reply("%s", text_.data());
}

std::string_view Session::sensor_reset()
{
    const esp_err_t error = capture::request_diagnostics(capture::DiagRequest::reset);
    if (const char *refused = request_error(error)) {
        return result(refused);
    }
    const capture::DiagnosticsView diag;
    int length = 0;
    append(text_, length, "%s%s sensor reset: %s" RESET "\r\n", error == ESP_OK ? GREEN : RED,
           error == ESP_OK ? "ok" : "error", esp_err_to_name(error));
    const auto &after_reset = diag->dumps[static_cast<size_t>(capture::DumpPoint::after_reset)];
    if (after_reset.valid) {
        // Right after SW_RESET every configured register must hold its reset value.
        uint32_t not_reset = 0;
        const auto &specs = iis3dwb::registers();
        for (size_t i = 0; i < specs.size(); ++i) {
            const auto &spec = specs[i];
            if (spec.kind == iis3dwb::RegisterKind::config &&
                ((after_reset.dump.value[i] ^ spec.reset) & spec.mask) != 0) {
                ++not_reset;
            }
        }
        append(text_, length,
               DIM "  After SW_RESET " RESET " %" PRIu32
                   " configured registers not at reset value\r\n",
               not_reset);
    }
    const auto &after_init = diag->dumps[static_cast<size_t>(capture::DumpPoint::after_init)];
    if (after_init.valid) {
        append(text_, length, DIM "  After configure" RESET " ");
        append_dump_summary(text_, length, after_init);
    }
    const auto &write = diag->write_error;
    if (write.valid) {
        append(text_, length,
               DIM "  Write error    " RESET " 0x%02X wrote 0x%02X read 0x%02X, %s\r\n",
               write.address, write.written, write.read, esp_err_to_name(write.error));
    }
    if (diag->check_valid) {
        append(text_, length, DIM "  Check          " RESET " ");
        append_check(text_, length, diag->check);
    }
    return reply("%s", text_.data());
}

std::string_view Session::sensor_diag()
{
    const capture::DiagnosticsView diag;
    const auto state = capture::state();
    int length = 0;
    append(text_, length,
           DIM "  State    " RESET " %s%s" RESET ", %" PRIu32 " sessions, %" PRIu32
               " sensor resets, init %s, uptime %.3f s\r\n",
           state_colour(state), state_name(state), diag->sessions, diag->resets,
           esp_err_to_name(diag->init_error), seconds(esp_timer_get_time()));
    const auto &session = diag->last_session;
    if (session.valid) {
        const double ran_ms = session.start_us ? (session.end_us - session.start_us) / 1e3 : 0.0;
        append(text_, length,
               DIM "  Session  " RESET " #%" PRIu32 " %s at %d kHz, ran %.1f ms, %" PRIu64
                   " samples (%" PRIu64 " bursts), last FIFO level %u\r\n" DIM "           " RESET
                   " errors fifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32 ": %s\r\n",
               session.number, capture::burst_mode_name(session.mode), session.clock_khz, ran_ms,
               session.samples, session.samples / capture::samples_per_block,
               session.last_fifo_entries, session.fifo_overruns, session.spi_errors,
               session.tag_errors, session.diagnostic[0] ? session.diagnostic.data() : "-");
    }
    const auto &error = diag->last_error;
    if (error.valid) {
        append(text_, length,
               DIM "  Error    " RESET " " RED "%s" RESET ", dump after it %s, %s, session %" PRIu32
                   " at %.3f s\r\n" DIM "           " RESET " %s\r\n",
               capture::error_class_name(error.kind), capture::error_class_name(error.dump_verdict),
               esp_err_to_name(error.error), error.session, seconds(error.time_us),
               error.text.data());
    } else {
        append(text_, length, DIM "  Error    " RESET " none recorded\r\n");
    }
    const auto &fault = diag->tag_fault;
    if (fault.valid) {
        const bool all_zero = fault.zero_bytes_from_offset == fault.bytes_from_offset;
        const bool all_ff = fault.ff_bytes_from_offset == fault.bytes_from_offset;
        append(text_, length,
               DIM "  Tag fault" RESET " session %" PRIu32
                   " %s, %.3f ms after FIFO enable, %" PRIu64 " good samples before\r\n" DIM
                   "           " RESET
                   " buffer %u, FIFO level %u before the burst, entry %u, byte offset %u\r\n" DIM
                   "           " RESET " tag 0x%02X slot %d, expected slot %d\r\n" DIM
                   "           " RESET " from the offset: %u bytes, %u x 0x00, %u x 0xFF%s\r\n",
               fault.session, capture::burst_mode_name(fault.mode), fault.since_start_us / 1e3,
               fault.samples_before, fault.buffer_slot, fault.fifo_entries, fault.entry,
               fault.offset, fault.tag, fault.slot, fault.expected_slot, fault.bytes_from_offset,
               fault.zero_bytes_from_offset, fault.ff_bytes_from_offset,
               all_zero ? ", " BOLD "all 0x00" RESET
               : all_ff ? ", " BOLD "all 0xFF" RESET
                        : "");
    }
    if (diag->check_valid) {
        append(text_, length, DIM "  Check    " RESET " at %.3f s: ", seconds(diag->check_us));
        append_check(text_, length, diag->check);
    }
    const auto &write = diag->write_error;
    if (write.valid) {
        append(text_, length, DIM "  Write    " RESET " 0x%02X wrote 0x%02X read 0x%02X, %s\r\n",
               write.address, write.written, write.read, esp_err_to_name(write.error));
    }
    for (size_t point = 0; point < diag->dumps.size(); ++point) {
        const auto &record = diag->dumps[point];
        if (record.valid) {
            append(text_, length, DIM "  Dump     " RESET " %-18s ",
                   capture::dump_point_name(static_cast<capture::DumpPoint>(point)));
            append_dump_summary(text_, length, record);
        }
    }
    return reply("%s", text_.data());
}

std::string_view Session::sensor_burst(bool bad)
{
    const capture::DiagnosticsView diag;
    const auto &fault = diag->tag_fault;
    if (!fault.valid || (!bad && !fault.has_previous)) {
        return result("error no tag fault recorded");
    }
    const iis3dwb::Burst &burst = bad ? fault.bad : fault.previous;
    int length = 0;
    append(text_, length,
           DIM "  %s burst of session %" PRIu32 ", entry: tag x_l x_h y_l y_h z_l z_h" RESET "\r\n",
           bad ? "Bad" : "Previous good", fault.session);
    for (size_t entry = 0; entry < capture::samples_per_block; ++entry) {
        const uint8_t *e = burst.data() + entry * iis3dwb::fifo_entry_bytes;
        const bool marked = bad && entry == fault.entry;
        append(text_, length, "  %s%2u +%03u: %02X  %02X %02X %02X %02X %02X %02X%s" RESET "\r\n",
               marked ? RED : "", static_cast<unsigned>(entry),
               static_cast<unsigned>(entry * iis3dwb::fifo_entry_bytes), e[0], e[1], e[2], e[3],
               e[4], e[5], e[6], marked ? "  <- first bad tag" : "");
    }
    return reply("%s", text_.data());
}

// Shows the stored self-test result, or arms a new self-test for the next boot.
std::string_view Session::sensor_selftest(std::string_view arguments)
{
    if (!arguments.empty()) {
        const size_t space = arguments.find(' ');
        float runs = 0;
        float seconds_per_run = 0;
        if (space == std::string_view::npos || !number(arguments.substr(0, space), runs) ||
            !number(trim(arguments.substr(space + 1)), seconds_per_run)) {
            return result("error use sensor selftest <runs 1-20> <seconds 1-600>");
        }
        const esp_err_t error =
            capture::arm_selftest(static_cast<int>(runs), static_cast<int>(seconds_per_run));
        if (error == ESP_ERR_INVALID_ARG) {
            return result("error use sensor selftest <runs 1-20> <seconds 1-600>");
        }
        if (error != ESP_OK) {
            return reply("error self-test not armed: %s\r\n", esp_err_to_name(error));
        }
        return result("ok self-test armed, runs after the next power-up or reset");
    }
    capture::SelfTestResult stored{};
    const esp_err_t error = capture::read_selftest(stored);
    if (error != ESP_OK) {
        return reply("error self-test result not readable: %s\r\n", esp_err_to_name(error));
    }
    if (stored.runs_planned == 0) {
        return result("ok no self-test stored, arm one with sensor selftest <runs> <seconds>");
    }
    int length = 0;
    append(text_, length, BOLD "Self-test" RESET " %s, %u of %u sessions of %u s, CS GPIO%u\r\n",
           stored.armed ? "armed for the next boot" : "stored", stored.runs_done,
           stored.runs_planned, stored.seconds, stored.cs_gpio);
    const size_t done = std::min<size_t>(stored.runs_done, capture::selftest_max_runs);
    for (size_t run = 0; run < done; ++run) {
        const capture::SelfTestRun &entry = stored.runs[run];
        if (!entry.reset_ok) {
            append(text_, length, "  run %2u  sensor reset failed, no session\r\n",
                   static_cast<unsigned>(run + 1));
            continue;
        }
        const auto kind = static_cast<capture::ErrorClass>(entry.error);
        append(text_, length, "  run %2u  %9.3f s  %8" PRIu32 " samples  ",
               static_cast<unsigned>(run + 1),
               static_cast<double>(entry.samples) / capture::nominal_rate_hz, entry.samples);
        if (kind == capture::ErrorClass::none) {
            append(text_, length, "ran to the end\r\n");
        } else {
            append(text_, length, "%s, dump %s\r\n", capture::error_class_name(kind),
                   capture::error_class_name(static_cast<capture::ErrorClass>(entry.verdict)));
        }
    }
    return reply("%.*s", length, text_.data());
}

std::string_view Session::sensor(std::string_view arguments)
{
    if (arguments == "diag") {
        return sensor_diag();
    }
    if (arguments == "reset") {
        return sensor_reset();
    }
    if (arguments == "sentinel on" || arguments == "sentinel off") {
        // Applied by a sensor reset, which runs in the capture task.
        const auto state = capture::state();
        if (state == capture::State::starting || state == capture::State::recording) {
            return result("busy stop the capture first");
        }
        iis3dwb::set_sentinel(arguments == "sentinel on");
        return sensor_reset();
    }
    if (arguments == "i2c on" || arguments == "i2c off") {
        const auto state = capture::state();
        if (state == capture::State::starting || state == capture::State::recording) {
            return result("busy stop the capture first");
        }
        iis3dwb::set_i2c_disabled(arguments == "i2c off");
        return sensor_reset();
    }
    if (arguments == "int1 on" || arguments == "int1 off" || arguments.starts_with("wtm ")) {
        const auto state = capture::state();
        if (state == capture::State::starting || state == capture::State::recording) {
            return result("busy stop the capture first");
        }
        if (arguments.starts_with("wtm ")) {
            float entries = 0.0f;
            if (!number(trim(arguments.substr(4)), entries) || entries < 1.0f || entries > 511.0f) {
                return result("error use sensor wtm 1..511");
            }
            iis3dwb::set_watermark(static_cast<uint16_t>(entries));
        } else {
            iis3dwb::set_int1_enabled(arguments == "int1 on");
        }
        return sensor_reset();
    }
    if (arguments == "burst bad" || arguments == "burst good") {
        return sensor_burst(arguments == "burst bad");
    }
    if (arguments == "selftest" || arguments.starts_with("selftest ")) {
        return sensor_selftest(trim(arguments.substr(8)));
    }
    if (arguments.starts_with("dump ")) {
        const std::string_view name = trim(arguments.substr(5));
        for (size_t point = 0; point < static_cast<size_t>(capture::DumpPoint::count); ++point) {
            const auto dump_point = static_cast<capture::DumpPoint>(point);
            if (name == capture::dump_point_name(dump_point)) {
                return print_dump(dump_point);
            }
        }
    }
    return result(
        "error use sensor diag|reset|sentinel on|off|burst bad|good|selftest [<runs> "
        "<s>]|dump <point>. Points: "
        "before_init, "
        "after_init, before_fifo_enable, after_fifo_enable, after_error, after_fifo_disable, "
        "manual, after_reset");
}

}  // namespace shell
