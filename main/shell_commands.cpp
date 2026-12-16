#include "shell_commands.hpp"

#include <algorithm>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>

#include "data_stream.hpp"
#include "esp_attr.h"
#include "esp_heap_caps.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "iis3dwb.hpp"
#include "monitor.hpp"
#include "node_store.hpp"
#include "presets.hpp"
#include "processing.hpp"
#include "setup_service.hpp"
#include "soc/rtc_cntl_reg.h"
#include "soc/rtc_cntl_struct.h"
#include "tcp_port.hpp"
#include "tusb.h"
#include "wifi_arguments.hpp"
#include "wifi_station.hpp"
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

#define PLAIN_PROMPT "iis3dwb> "
constexpr char PROMPT[] = CYAN "iis3dwb>" RESET " ";

// One shell task uses it. In PSRAM, because a reply can be 8 KB.
EXT_RAM_BSS_ATTR constinit setup::Service setup_service;

// Restarts into the ROM download mode, so idf.py can flash without BOOT and RESET. The ROM
// flash port is the USB-Serial/JTAG controller, so the internal USB PHY goes back to it from
// the TinyUSB OTG controller before the restart.
void restart_into_download(void *)
{
    // Detach first. Without a disconnect the host never sees the device change and does not
    // enumerate the ROM port.
    tud_disconnect();
    vTaskDelay(pdMS_TO_TICKS(500));
    RTCCNTL.usb_conf.sw_hw_usb_phy_sel = 1;
    RTCCNTL.usb_conf.sw_usb_phy_sel = 0;
    REG_WRITE(RTC_CNTL_OPTION1_REG, RTC_CNTL_FORCE_DOWNLOAD_BOOT);
    esp_restart();
}

// Gives the shell time to send the reply before the USB device disappears.
esp_err_t schedule_download_restart()
{
    const esp_timer_create_args_t args{.callback = restart_into_download,
                                       .arg = nullptr,
                                       .dispatch_method = ESP_TIMER_TASK,
                                       .name = "download",
                                       .skip_unhandled_events = true};
    esp_timer_handle_t timer = nullptr;
    esp_err_t err = esp_timer_create(&args, &timer);
    if (err == ESP_OK) {
        err = esp_timer_start_once(timer, 300 * 1000);
    }
    return err;
}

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

// Duration with an optional s, m, h or d suffix. A plain number is seconds.
static bool duration(std::string_view text, uint32_t &seconds)
{
    uint32_t unit = 1;
    if (!text.empty()) {
        switch (text.back()) {
            case 's':
                unit = 1;
                break;
            case 'm':
                unit = 60;
                break;
            case 'h':
                unit = 3600;
                break;
            case 'd':
                unit = 86400;
                break;
            default:
                unit = 0;
        }
        if (unit != 0) {
            text.remove_suffix(1);
        } else {
            unit = 1;
        }
    }
    float value = 0.0f;
    if (!number(text, value) || value < 0.0f || value * unit > 30.0f * 86400.0f) {
        return false;
    }
    seconds = static_cast<uint32_t>(value * unit);
    return true;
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
                 "  events           Monitoring phase, learning progress and events\r\n"
                 "  baseline         Band and thresholds per axis and feature\r\n"
                 "  baseline reset   Forget the baseline and learn again\r\n"
                 "  trigger rhythm <v>  Set impact detector threshold (0 = off)\r\n"
                 "  trigger accept      Confirm the current good-run rhythm\r\n"
                 "  trigger ...      on|off, k <x>, floor rms|peak|kurt <x>, drop on|off,\r\n"
                 "                   mode fixed|continuous, learn|horizon <30s|10m|1h|7d>,\r\n"
                 "                   quantile <%>, pre|post|max <s>\r\n"  //
                 "  resampler plain|dsp  Resampler loop or ESP-DSP, next capture\r\n"
                 "  range [2|4|8|16] Sensor full scale in g, next capture\r\n"
                 "  preset [name]    List presets or apply one (machine, rail-...)\r\n"
                 "  setup describe|read|status  Abilities, settings or state of the node\r\n"
                 "  store            Saved settings and band in flash\r\n"
                 "  store forget     Erase them; defaults after the next restart\r\n"
                 "  spi              SPI clock and burst mode, next and last capture\r\n"
                 "  spi clock <MHz>  1 to 10 MHz for the next capture\r\n"
                 "  spi poll|dma     Burst by polling or by DMA with interrupt\r\n"
                 "  mode             Show the data port protocol\r\n"  //
                 "  mode raw         Full-rate binary capture " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  mode monitor     Binary monitoring " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  mode gsvmulti    10 Hz text for GSVmulti " DIM "(data port closed)" RESET
                 "\r\n"  //
                 "  stream on|off    Start or stop GSVmulti output " DIM "(data port open)" RESET
                 "\r\n"
                 "  output [usb|tcp] Show or select the data transport (data connection closed)\r\n"
                 "  wifi status      Station state, address and signal\r\n"
                 "  wifi set <ssid> <password>   Save credentials and connect\r\n"
                 "  wifi forget      Erase credentials and stop Wi-Fi\r\n"
                 "  color on|off     ANSI colours for this connection " DIM "(default off)" RESET
                 "\r\n"
                 "  download         Restart into ROM download mode for flashing\r\n");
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
    if (input == "download") {
        return result(schedule_download_restart() == ESP_OK
                          ? "ok restarting into ROM download mode, flash on the ROM port"
                          : "error cannot schedule the restart");
    }
    if (input == "output") {
        return reply("output %s\r\n", data_stream::output_name());
    }
    if (input == "output usb" || input == "output tcp") {
        return result(data_stream::control(input == "output tcp" ? data_stream::Command::tcp
                                                                 : data_stream::Command::usb));
    }
    if (input == "wifi" || input.starts_with("wifi ") || input.starts_with("wifi\t")) {
        return wifi(trim(input.substr(4)));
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
    if (input == "range") {
        return reply("  next +/-%u g, last capture +/-%u g\r\n",
                     static_cast<unsigned>(capture::requested_range()),
                     static_cast<unsigned>(capture::snapshot().range_g));
    }
    if (input.starts_with("range ")) {
        float value = 0.0f;
        if (!number(trim(input.substr(6)), value) || value != static_cast<int>(value) ||
            !iis3dwb::valid_range(static_cast<uint32_t>(value))) {
            return result("error use range 2|4|8|16 (g)");
        }
        capture::set_range(static_cast<uint8_t>(value));
        return result("ok range, takes effect at the next capture");
    }
    if (input == "preset") {
        return preset_list();
    }
    if (input.starts_with("preset ")) {
        const std::string_view name = trim(input.substr(7));
        const presets::Preset *preset = presets::find(name.data(), name.size());
        if (preset == nullptr) {
            return result("error unknown preset, type preset for the list");
        }
        if (!presets::apply(*preset)) {
            return result("error the preset was refused");
        }
        node_store::set_preset(preset->name);
        if (preset->warning != nullptr) {
            return reply("%sok preset %s; warning: %s" RESET "\r\n", result_colour("busy"),
                         preset->name, preset->warning);
        }
        return reply("%sok preset %s, range and spectrum at the next capture" RESET "\r\n",
                     result_colour("ok"), preset->name);
    }
    if (input == "setup" || input.starts_with("setup ")) {
        return setup_command(trim(input.substr(5)));
    }
    if (input == "store") {
        return store_status();
    }
    if (input == "store forget") {
        return result(node_store::forget() == ESP_OK
                          ? "ok saved settings and band erased, defaults after a restart"
                          : "error cannot erase the store");
    }
    if (input.starts_with("store stress ")) {
        float sectors = 0.0f;
        if (!number(trim(input.substr(13)), sectors) || sectors < 1.0f || sectors > 64.0f) {
            return result("error use store stress 1..64 (sectors)");
        }
        uint32_t longest_us = 0;
        if (node_store::stress(static_cast<uint32_t>(sectors), longest_us) != ESP_OK) {
            return result("error stress test failed");
        }
        return reply("  longest erase %" PRIu32 " us, check status for FIFO errors\r\n",
                     longest_us);
    }
    if (input == "spi") {
        return spi_status();
    }
    if (input.starts_with("spi ")) {
        return spi(trim(input.substr(4)));
    }
    if (input == "sample") {
        const auto stats = capture::snapshot();
        if (!stats.has_sample) {
            return result("error no sample yet");
        }
        const double mg_per_count = 0.061 * (stats.range_g / 2);
        return reply("  x %+10.3f mg   y %+10.3f mg   z %+10.3f mg\r\n",
                     stats.xyz[0] * mg_per_count, stats.xyz[1] * mg_per_count,
                     stats.xyz[2] * mg_per_count);
    }
    return result("error unknown command, type help");
}

std::string_view Session::wifi(std::string_view arguments)
{
    if (arguments.empty() || arguments == "status") {
        const auto info = wifi_station::status();
        switch (info.state) {
            case wifi_station::State::disabled:
                return reply("wifi disabled\r\n");
            case wifi_station::State::connecting:
                return reply("wifi connecting\r\n");
            case wifi_station::State::connected:
                return reply("wifi connected %s.local (%s), RSSI %d dBm, TCP port %u\r\n",
                             info.hostname.data(), info.ipv4.data(), info.rssi_dbm,
                             static_cast<unsigned>(transport::tcp::port_number));
            case wifi_station::State::error:
                return result("error Wi-Fi station setup failed");
        }
    }
    if (arguments == "forget") {
        const esp_err_t error = wifi_station::forget();
        return error == ESP_OK ? result("ok wifi credentials forgotten")
                               : reply("error wifi forget: %s\r\n", esp_err_to_name(error));
    }
    if (arguments.starts_with("set ") || arguments.starts_with("set\t")) {
        WifiArguments credentials;
        if (!credentials.parse(arguments.substr(4))) {
            return result("error use wifi set <ssid> <password>");
        }
        const esp_err_t error =
            wifi_station::set_credentials(credentials.ssid(), credentials.password());
        return error == ESP_OK ? result("ok wifi credentials saved")
                               : reply("error wifi set: %s\r\n", esp_err_to_name(error));
    }
    return result("error use wifi status, set or forget");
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
        DIM "  Sensor " RESET "  %sid 0x%02X" RESET ", +/-%u g\r\n"              //
        DIM "  State  " RESET "  %s%s" RESET "\r\n"                              //
        DIM "  Rate   " RESET "  %" PRIu32 " Hz nominal, %.2f Hz estimated\r\n"  //
        DIM "  Samples" RESET "  %" PRIu64 "\r\n"                                //
        DIM "  Buffer " RESET "  %" PRIu32 "/%u blocks, peak %" PRIu32 "\r\n"    //
        DIM "  Errors " RESET "  %sfifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32
            ", dropped %" PRIu32 RESET "\r\n"                                            //
        DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n"       //
        DIM "  Memory " RESET "  %u KB free, largest block %u KB, PSRAM %u KB free\r\n"  //
        DIM "  Core 1 " RESET "  %s\r\n",
        sensor_ok ? GREEN : RED, stats.sensor_id, static_cast<unsigned>(stats.range_g),
        state_colour(state), state_name(state), capture::nominal_rate_hz, estimate, stats.samples,
        capture::queued_blocks(), static_cast<unsigned>(capture::ring_blocks),
        stats.ring_high_water_blocks, errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors,
        stats.tag_errors, stats.dropped_blocks, data_stream::mode_name(),
        gsvmulti::active() ? "on" : "off", gsvmulti::missed_ticks(),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024), load);
}

std::string_view Session::spi(std::string_view arguments)
{
    auto settings = capture::spi_settings();
    float value = 0.0f;
    if (arguments == "poll" || arguments == "dma") {
        settings.dma = arguments == "dma";
    } else if (arguments.starts_with("clock ") && number(trim(arguments.substr(6)), value) &&
               value >= 1.0f && value <= 10.0f) {
        settings.clock_hz = static_cast<int>(value * 1e6f + 0.5f);
    } else {
        return result("error use spi clock 1..10 (MHz) or spi poll|dma");
    }
    if (!capture::set_spi(settings.clock_hz, settings.dma)) {
        return result("busy stop the capture first");
    }
    return result("ok spi, takes effect at the next capture");
}

std::string_view Session::preset_list()
{
    const auto info = node_store::info();
    size_t used = 0;
    for (const presets::Preset &preset : presets::all()) {
        const bool current = presets::matches(preset);
        const int length = std::snprintf(text_.data() + used, text_.size() - used,
                                         "  %s%-13s" RESET " %s%s\r\n", current ? GREEN : "",
                                         preset.name, preset.summary, current ? " (active)" : "");
        used += length > 0 ? std::min<size_t>(length, text_.size() - used - 1) : 0;
    }
    return reply("%s  last applied: %s\r\n", text_.data(),
                 info.preset[0] != '\0' ? info.preset.data() : "none");
}

std::string_view Session::store_status()
{
    const auto info = node_store::info();
    const auto status = monitor::status();
    return reply(
        DIM "  Settings" RESET " %s, %" PRIu32 " writes%s\r\n"                              //
        DIM "  Band    " RESET " %s, %" PRIu32 " writes, last at %" PRIu32 " s uptime\r\n"  //
        DIM "  In use  " RESET " %s\r\n"                                                    //
        DIM "  NVS     " RESET " %" PRIu32 " of %" PRIu32 " entries used, %s%" PRIu32
            " errors" RESET "\r\n",
        info.settings_saved ? "saved" : "not saved", info.settings_writes,
        info.restored ? ", loaded at boot" : "", info.band_saved ? "saved" : "not saved",
        info.band_writes, info.last_band_save_s,
        status.restored ? "band restored after the restart" : "band learned since boot",
        info.nvs_used_entries, info.nvs_total_entries, info.errors ? RED : GREEN, info.errors);
}

// Programs send one JSON object and read the reply line that starts with "{". Every other
// argument is the name of an operation and gives the same content as text.
std::string_view Session::setup_command(std::string_view argument)
{
    if (argument.starts_with('{')) {
        return setup_service.request(argument, "\r\n" PLAIN_PROMPT);
    }
    const std::string_view text = setup_service.text(argument, colour_ ? PROMPT : PLAIN_PROMPT);
    return text.empty() ? result("error use setup describe, read or status") : text;
}

std::string_view Session::spi_status()
{
    const auto settings = capture::spi_settings();
    const auto stats = capture::snapshot();
    return reply(DIM "  Next   " RESET "  %.1f MHz, %s\r\n"  //
                 DIM "  Last   " RESET "  %d kHz actual, %s, register check %s%" PRIu32
                     " mismatches" RESET "\r\n",
                 settings.clock_hz / 1e6, settings.dma ? "dma" : "poll", stats.spi_clock_khz,
                 stats.spi_dma ? "dma" : "poll", stats.clock_check_mismatches ? RED : GREEN,
                 stats.clock_check_mismatches);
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
        DIM "  Baseline" RESET " %s, %" PRIu32 " windows learned of %" PRIu32 " s, set %" PRIu32
            " of %" PRIu32 " windows, q %.3f%s, late %" PRIu32 "\r\n"  //
        DIM "  Events  " RESET " %" PRIu32 " since boot, active %" PRIu32 ", %" PRIu32
            " frames dropped\r\n"                                                               //
        DIM "  Trigger " RESET " k %.1f, floor rms %.3f peak %.3f kurtosis %.1f, drops %s\r\n"  //
        DIM "  Raw     " RESET " pre %" PRIu32 " s, post %" PRIu32 " s, max %" PRIu32 " s\r\n" DIM
            "  Rhythm  " RESET " %s, threshold %.3f, learned %u, period %.2f ms +/- %.2f ms\r\n" DIM
            "  Impacts " RESET " normal %" PRIu32 ", extra %" PRIu32 ", missing %" PRIu32
            ", strength notes %" PRIu32 ", strength alarms %" PRIu32 "\r\n" DIM "  Extra   " RESET
            " %s, incidents %" PRIu32 ", last sample %" PRIu64 "\r\n",
        state.phase == monitor::Phase::event ? YELLOW : "", phase_name(state.phase),
        settings.fixed ? "fixed" : "continuous", state.learned_windows, settings.learn_s,
        state.set_size,
        settings.fixed ? std::min(settings.learn_s, monitor::ring_windows) : settings.horizon_s,
        settings.quantile, state.holding ? ", holding" : "", state.late_bands, state.events,
        state.active_id, state.dropped_frames, settings.k, settings.floor[0], settings.floor[1],
        settings.floor[2], settings.drop ? "on" : "off", settings.pre_s, settings.post_s,
        settings.max_s,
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
    int length =
        std::snprintf(text_.data(), text_.size(),
                      BOLD
                      "  Channel       center     spread         lo         hi"
                      "    trigger        end  drop trig   drop end       last" RESET "\r\n");
    for (size_t channel = 0; channel < monitor::channels; ++channel) {
        if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
            break;
        }
        const auto &c = state.channel[channel];
        length += std::snprintf(text_.data() + length, text_.size() - length,
                                "  %c %-4s %12.5f %10.5f %10.5f %10.5f %10.5f %10.5f %10.5f %10.5f "
                                "%10.5f\r\n",
                                "xyz"[channel / monitor::features],
                                FEATURES[channel % monitor::features], c.center, c.spread, c.lo,
                                c.hi, c.on, c.off, c.drop_on, c.drop_off, c.last);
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
    } else if (name == "drop" && (rest == "on" || rest == "off")) {
        settings.drop = rest == "on";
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
    } else if (name == "mode" && (rest == "fixed" || rest == "continuous")) {
        settings.fixed = rest == "fixed";
    } else if (name == "learn" || name == "horizon") {
        uint32_t seconds = 0;
        parsed = duration(rest, seconds);
        (name == "learn" ? settings.learn_s : settings.horizon_s) = seconds;
    } else if (name == "quantile") {
        parsed = number(rest, value);
        settings.quantile = value / 100.0f;
    } else if (name == "rhythm") {
        parsed = number(rest, value);
        if (parsed) {
            settings.rhythm_threshold = value;
        }
    } else if (number(rest, value)) {
        const auto seconds = static_cast<uint32_t>(value);
        if (name == "k") {
            settings.k = value;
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
            "error use trigger on|off, drop on|off, k 0.5..20, floor rms|peak|kurt <v>, "
            "mode fixed|continuous, learn 30s..7d, horizon 1m..24h, quantile 90..99.9, "
            "pre, post, max <s>, rhythm <0..100>, accept");
    }
    return result("ok trigger, takes effect at the next window");
}

}  // namespace shell
