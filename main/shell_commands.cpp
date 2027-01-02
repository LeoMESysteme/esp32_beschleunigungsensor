#include "shell_commands.hpp"

#include <algorithm>
#include <cinttypes>
#include <cmath>
#include <cstdio>
#include <cstdlib>

#include "data_stream.hpp"
#include "device_identity.hpp"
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
#include "setting_commands.hpp"
#include "setup_changes.hpp"
#include "setup_service.hpp"
#include "shadow_cycle.hpp"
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
                 "                   quantile <%>, impact <2..8>|off, pre|post|max <s>\r\n"  //
                 "  resampler plain|dsp  Resampler loop or ESP-DSP, next capture\r\n"
                 "  range [2|4|8|16] Sensor full scale in g, next capture\r\n"
                 "  preset [name]    List presets or apply one (machine, rail-...)\r\n"
                 "  setup describe|read|status  Abilities, settings or state of the node\r\n"
                 "  acquisition      Who owns the capture, epoch and preview\r\n"
                 "  acquisition start|stop  Autonomous detection without a program\r\n"
                 "  acquisition autostart on|off  Save the startup preference\r\n"
                 "  bearing          Bearing diagnosis on trial: settings, finding and cost\r\n"
                 "  bearing on|off|geometry|pulses|axes|interval|speed|band|test ...\r\n"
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
        return connection(data_stream::Command::raw);
    }
    if (input == "mode monitor") {
        return connection(data_stream::Command::monitor);
    }
    if (input == "mode gsvmulti") {
        return connection(data_stream::Command::gsvmulti);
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
        return connection(input == "output tcp" ? data_stream::Command::tcp
                                                : data_stream::Command::usb);
    }
    if (input == "wifi" || input.starts_with("wifi ") || input.starts_with("wifi\t")) {
        return wifi(trim(input.substr(4)));
    }
    if (input == "status") {
        return status();
    }
    if (input == "acquisition") {
        return acquisition_status();
    }
    if (input == "acquisition start" || input == "acquisition stop") {
        return autonomous(input == "acquisition start");
    }
    if (input == "acquisition autostart on" || input == "acquisition autostart off") {
        const bool enabled = input == "acquisition autostart on";
        return change({"acquisition.autostart", setup::Value(enabled)},
                      enabled ? "ok acquisition autostart on" : "ok acquisition autostart off");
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
        node_store::request_save();  // erase the saved band at once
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
    if (input.starts_with("resampler ")) {
        setup::Change wanted;
        return setting_commands::resampler(trim(input.substr(10)), wanted)
                   ? change(wanted, "ok resampler, takes effect at the next capture")
                   : result("error use resampler plain|dsp");
    }
    if (input == "range") {
        return reply("  next +/-%u g, last capture +/-%u g\r\n",
                     static_cast<unsigned>(setup::set_point().values.range_g),
                     static_cast<unsigned>(capture::snapshot().range_g));
    }
    if (input.starts_with("range ")) {
        setup::Change wanted;
        return setting_commands::range(trim(input.substr(6)), wanted)
                   ? change(wanted, "ok range, takes effect at the next capture")
                   : result("error use range 2|4|8|16 (g)");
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
        if (const setup::Problem problem = setup::change({preset, {}})) {
            setup::explain(problem, text_);
            return result(text_.data());
        }
        if (const char *problem = node_store::wait_saved(setup::revision())) {
            return reply("%serror preset %s active until the next restart, not saved: %s" RESET
                         "\r\n",
                         result_colour("error"), preset->name, problem);
        }
        if (preset->warning != nullptr) {
            return reply("%sok preset %s; warning: %s" RESET "\r\n", result_colour("busy"),
                         preset->name, preset->warning);
        }
        return reply("%sok preset %s, %s at the next capture" RESET "\r\n", result_colour("ok"),
                     preset->name,
                     setup::waiting() == setup::Effect::next_capture ? "all settings"
                                                                     : "range and spectrum");
    }
    if (input == "setup" || input.starts_with("setup ")) {
        return setup_command(trim(input.substr(5)));
    }
    if (input == "bearing") {
        return bearing_status();
    }
    if (input.starts_with("bearing ")) {
        return result(shadow::command(trim(input.substr(8))));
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
        const auto tcp = transport::tcp::statistics();
        char counters[240];
        std::snprintf(counters, sizeof(counters),
                      "  Since boot: %" PRIu32 " links lost (reason %u), %" PRIu32
                      " failed tries (reason %u), %" PRIu32
                      " beacon timeouts\r\n"
                      "  TCP: %" PRIu32 " clients, %" PRIu32 " send timeouts, longest wait %" PRIu32
                      " ms\r\n",
                      info.links_lost, info.loss_reason, info.failed_tries, info.try_reason,
                      info.beacon_timeouts, tcp.clients, tcp.send_timeouts, tcp.longest_wait_ms);
        switch (info.state) {
            case wifi_station::State::disabled:
                return reply("wifi disabled\r\n");
            case wifi_station::State::connecting:
                return reply("wifi connecting\r\n%s", counters);
            case wifi_station::State::connected:
                return reply("wifi connected %s.local (%s), RSSI %d dBm, TCP port %u\r\n%s",
                             info.hostname.data(), info.ipv4.data(), info.rssi_dbm,
                             static_cast<unsigned>(transport::tcp::port_number), counters);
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
        DIM "  Version" RESET "  %s, ESP-IDF %s\r\n"                                       //
        DIM "  Sensor " RESET "  %sid 0x%02X" RESET ", +/-%u g\r\n"                        //
        DIM "  State  " RESET "  %s%s" RESET "\r\n"                                        //
        DIM "  Rate   " RESET "  %" PRIu32 " Hz nominal, %.2f Hz estimated\r\n"            //
        DIM "  Samples" RESET "  %" PRIu64 "\r\n"                                          //
        DIM "  Buffer " RESET "  %" PRIu32 "/%u blocks, peak %" PRIu32 "\r\n"              //
        DIM "  FIFO   " RESET "  peak %" PRIu32 "/512 entries, longest block %.2f ms\r\n"  //
        DIM "  Errors " RESET "  %sfifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32
            ", dropped %" PRIu32 RESET "\r\n"                                            //
        DIM "  Output " RESET "  mode %s, stream %s, missed ticks %" PRIu32 "\r\n"       //
        DIM "  Memory " RESET "  %u KB free, largest block %u KB, PSRAM %u KB free\r\n"  //
        DIM "  Core 1 " RESET "  %s\r\n",
        device::identity().firmware, device::identity().idf, sensor_ok ? GREEN : RED,
        stats.sensor_id, static_cast<unsigned>(stats.range_g), state_colour(state),
        state_name(state), capture::nominal_rate_hz, estimate, stats.samples,
        capture::queued_blocks(), static_cast<unsigned>(capture::ring_blocks),
        stats.ring_high_water_blocks, stats.fifo_high_water, stats.longest_block_us / 1000.0,
        errors ? RED : GREEN, stats.fifo_overruns, stats.spi_errors, stats.tag_errors,
        stats.dropped_blocks, data_stream::mode_name(), gsvmulti::active() ? "on" : "off",
        gsvmulti::missed_ticks(),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL) / 1024),
        static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024), load);
}

std::string_view Session::acquisition_status()
{
    const acquisition::Snapshot state = data_stream::acquisition_state();
    const char *owner = acquisition::name(state.owner);
    const char *preview = acquisition::name(state.preview);
    return reply(
        DIM "  Owner  " RESET "  %s%s%s\r\n"                                                   //
        DIM "  Epoch  " RESET "  %" PRIu32 " capture starts since boot\r\n"                    //
        DIM "  Errors " RESET "  %" PRIu32 " autonomous captures ended by an error%s%s%s\r\n"  //
        DIM "  Preview" RESET "  %s%s%s, %" PRIu32 " frames lost, %" PRIu32 " stalled\r\n",
        owner ? owner : "none", owner ? ", " : "", owner ? acquisition::name(state.profile) : "",
        state.epoch, state.errors, state.last_error ? ", last: " : "",
        state.last_error ? state.last_error : "", state.restarting ? ", waits to start again" : "",
        preview ? preview : "none", preview ? (state.preview_shared ? ", shared " : ", own ") : "",
        preview ? acquisition::name(state.preview_profile) : "", state.preview_losses,
        state.previews_stalled);
}

// The bearing diagnosis in the background: settings, last finding, vote and cost.
std::string_view Session::bearing_status()
{
    // Too large for the task stack.
    EXT_RAM_BSS_ATTR static shadow::Status state;
    state = shadow::status();
    const bearing::Config &config = state.settings.bearing;
    int length = std::snprintf(
        text_.data(), text_.size(),
        DIM "  State  " RESET "  %s, every %" PRIu32 " s, changes no trigger\r\n"  //
        DIM "  Bearing" RESET
            "  %d balls %.3f mm, pitch %.3f mm, %.1f deg, band %.0f-%.0f Hz\r\n"                //
        DIM "  Pulses " RESET "  %d per revolution, %s edge, GPIO%d, test %" PRIu32 " rpm\r\n"  //
        DIM "  Cycles " RESET "  %" PRIu32 " computed, %" PRIu32 " cut off, %" PRIu32
            " not sent, %" PRIu32 " rejected, %" PRIu32 " in a row\r\n",
        state.phase, state.settings.interval_s, config.geometry.balls, config.geometry.ball_mm,
        config.geometry.pitch_mm, config.geometry.angle_deg, config.band_low_hz,
        config.band_high_hz, config.pulses_per_rev,
        state.settings.falling_edge ? "falling" : "rising", CONFIG_XYZ_SPEED_GPIO,
        state.settings.test_rpm, state.cycles, state.aborted, state.unsent, state.vote.rejected(),
        state.vote.rejected_in_a_row());
    const auto add = [&](const char *format, auto... values) {
        if (length > 0 && static_cast<size_t>(length) < text_.size()) {
            length +=
                std::snprintf(text_.data() + length, text_.size() - length, format, values...);
        }
    };
    static constexpr const char *PARTS[] = {"outer", "inner", "ball", "cage"};
    std::array<bearing::GeometryWarning, bearing::kMaxGeometryWarnings> warnings{};
    const size_t warned = bearing::geometry_warnings(config.geometry, warnings);
    for (size_t i = 0; i < warned; ++i) {
        const bearing::GeometryWarning &warning = warnings[i];
        if (warning.kind == bearing::GeometryWarning::kWhole) {
            add(DIM "  Caution" RESET
                    "  %s%s order %.3f is close to %.0f: a fault can be missed or look like "
                    "looseness\r\n",
                warning.doubled ? "twice the " : "", PARTS[warning.component], warning.order,
                warning.near);
        } else {
            add(DIM "  Caution" RESET
                    "  inner order %.3f is close to outer + %.0f: the races can be mixed up\r\n",
                warning.order, warning.near - (config.geometry.balls - warning.order));
        }
    }
    if (state.has_result) {
        if (std::isfinite(state.speed_rpm)) {
            add(DIM "  Speed  " RESET "  %.2f rpm, ", state.speed_rpm);
            if (std::isfinite(state.speed_variation_pct)) {
                add("varies %.2f %%, ", state.speed_variation_pct);
            }
        } else {
            add(DIM "  Speed  " RESET "  none, ");
        }
        add("%" PRIu32 " pulses%s, sensor %.2f Hz\r\n", state.pulses,
            state.too_many_pulses ? " used, too many edges: noise?" : "", state.sensor_rate_hz);
        static constexpr const char *STATUS[] = {"-", "clear", "hint", "suspect"};
        for (size_t i = 0; i < state.section.axis_count; ++i) {
            const cycle::BearingAxis &axis = state.section.axes[i];
            add(DIM "  Axis %c " RESET "  %s", "xyz"[axis.axis % 3],
                axis.state > 1 ? "rejected: " : "");
            if (axis.state > 1) {
                add("%s, signal 0x%02X\r\n",
                    bearing::reason_text(static_cast<bearing::Reason>(axis.reason)),
                    axis.signal_problems);
                continue;
            }
            for (size_t part = 0; part < axis.lines.size(); ++part) {
                const cycle::BearingLine &line = axis.lines[part];
                add("%s%s %.1f dB %s %u/%u", part == 0 ? "" : ", ", PARTS[part], line.score_db,
                    STATUS[line.status % 4], state.vote.hits(axis.axis, part),
                    state.vote.votes(axis.axis));
            }
            add(axis.state == 1 ? ", repaired pulses: no vote\r\n" : "\r\n");
        }
        add(DIM "  Cost   " RESET "  cycle %" PRIu32 " ms, bearing %" PRIu32 "/%" PRIu32 "/%" PRIu32
                " ms, block copy at most %" PRIu32 " us, stack %" PRIu32 " B free, PSRAM %" PRIu32
                " KB\r\n",
            state.cycle_ms, state.analysis_ms[0], state.analysis_ms[1], state.analysis_ms[2],
            state.copy_us, state.stack_free, state.psram_kb);
    }
    return reply("%s", text_.data());
}

// The autonomous detection measures without a program on the data port. Only an explicit stop
// ends it; a program or preview that joined it then keeps the capture.
std::string_view Session::autonomous(bool on)
{
    const acquisition::Reply answer = data_stream::autonomous(on);
    switch (answer.result) {
        case acquisition::Result::ok:
            break;
        case acquisition::Result::unavailable:
            return reply("%serror unavailable %s" RESET "\r\n", result_colour("error"),
                         answer.reason);
        default: {
            const char *owner = acquisition::name(answer.owner);
            if (owner == nullptr) {
                // Not a capture owner: the data task had no free request slot.
                return reply("%sbusy too many requests, try again" RESET "\r\n",
                             result_colour("busy"));
            }
            return reply("%sbusy capture of %s, %s" RESET "\r\n", result_colour("busy"), owner,
                         answer.next ? answer.next : "wait");
        }
    }
    if (on) {
        return result("ok acquisition autonomous, monitoring profile");
    }
    // Wait for the end, so that a pasted "mode", "output" or "acquisition start" on the next line
    // does not find the capture busy.
    const acquisition::Owner owner = data_stream::autonomous_ended().owner;
    return owner == acquisition::Owner::none || owner == acquisition::Owner::autonomous
               ? result("ok acquisition stopped")
               : result("ok acquisition handed to the program that joined it");
}

// Every setting changes here, so the shell follows the same rules as a setup request. `scale` and
// `unit` state the limits in the unit of the command.
std::string_view Session::change(const setup::Change &wanted, const char *done, double scale,
                                 const char *unit, const char *held)
{
    const setup::Values before = setup::set_point().values;
    if (const setup::Problem problem = setup::change({nullptr, {&wanted, 1}})) {
        setup::explain(problem, text_, scale, unit);
        return result(text_.data());
    }
    // A value of an earlier change can hold a window setting back.
    if (held != nullptr &&
        setup::change_effect(before, setup::requested(), setup::set_point().values) ==
            setup::Effect::next_capture) {
        done = held;
    }
    return saved(done);
}

// Success only once the change is in flash. A change that is active but not saved says so.
std::string_view Session::saved(const char *done)
{
    if (const char *problem = node_store::wait_saved(setup::revision())) {
        return reply("%serror active until the next restart, not saved: %s" RESET "\r\n",
                     result_colour("error"), problem);
    }
    return result(done);
}

// data.mode and data.output: the data stream task switches, setup_changes counts the revision.
std::string_view Session::connection(data_stream::Command command)
{
    const char *answer = setup::change_connection(command);
    return std::string_view(answer).starts_with("ok") ? saved(answer) : result(answer);
}

std::string_view Session::spi(std::string_view arguments)
{
    setup::Change wanted;
    if (!setting_commands::spi(arguments, wanted)) {
        return result("error use spi clock 1..10 (MHz) or spi poll|dma");
    }
    const bool clock = wanted.key == "sensor.spi_clock_hz";
    return change(wanted, "ok spi, takes effect at the next capture", clock ? 1e-6 : 1,
                  clock ? "MHz" : nullptr);
}

std::string_view Session::preset_list()
{
    const auto info = node_store::info();
    const setup::Values set = setup::set_point().values;
    size_t used = 0;
    for (const presets::Preset &preset : presets::all()) {
        const bool current =
            presets::matches(preset, set.range_g, set.spectrum_interval_s, set.monitor);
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
    char saved_revision[16] = "-";
    if (info.settings_saved) {
        std::snprintf(saved_revision, sizeof(saved_revision), "%" PRIu32, info.saved_revision);
    }
    return reply(
        DIM "  Settings" RESET " %s, revision %" PRIu32 ", saved %s, %" PRIu32 " writes%s\r\n"  //
        DIM "  At boot " RESET " %s%s\r\n"                                                      //
        DIM "  Band    " RESET " %s, %" PRIu32 " writes, last at %" PRIu32 " s uptime%s%s\r\n"  //
        DIM "  In use  " RESET " %s\r\n"                                                        //
        DIM "  NVS     " RESET " %" PRIu32 " of %" PRIu32 " entries used, %s%" PRIu32
            " errors%s%s" RESET "\r\n",
        node_store::unsaved_changes() ? "not saved" : "saved", setup::revision(), saved_revision,
        info.settings_writes, info.restored ? ", loaded at boot" : "",
        info.boot != nullptr ? info.boot : "-",
        info.legacy_changed ? ", " RED
                              "older firmware changed its settings since, not taken over" RESET
                            : "",
        info.band_saved ? "saved" : "not saved", info.band_writes, info.last_band_save_s,
        info.band_problem ? ", not used: " : "", info.band_problem ? info.band_problem : "",
        status.restored ? "band restored after the restart" : "band learned since boot",
        info.nvs_used_entries, info.nvs_total_entries, info.errors || info.problem ? RED : GREEN,
        info.errors, info.problem ? ", last: " : "", info.problem ? info.problem : "");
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

std::string_view Session::frame(std::string_view request)
{
    return setup_service.request(request, "\r\n" PLAIN_PROMPT);
}

std::string_view Session::frame_refused(const char *error)
{
    return setup_service.refusal(error, "\r\n" PLAIN_PROMPT);
}

std::string_view Session::spi_status()
{
    const setup::Values set = setup::set_point().values;
    const capture::SpiSettings settings{set.spi_clock_hz, set.spi_dma};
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
    const uint32_t wanted = setup::set_point().values.spectrum_interval_s;
    char note[48] = "";
    if (config.spectrum_interval_s == 0 && wanted != 0) {
        // Not a pending change: a monitoring capture computes no spectra at all.
        std::snprintf(note, sizeof(note), " (%" PRIu32 " s set, used at full rate)", wanted);
    } else if (wanted != config.spectrum_interval_s) {
        std::snprintf(note, sizeof(note), " (change pending)");
    }
    int length = std::snprintf(text_.data(), text_.size(),
                               DIM "  Interval" RESET " %" PRIu32 " s%s, config %" PRIu32 "\r\n",
                               config.spectrum_interval_s, note, config.number);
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
    setup::Change wanted;
    if (!setting_commands::spectrum(argument, wanted)) {
        return result("error use spectrum 0..3600");
    }
    char done[40];
    const bool off = wanted.value.number == 0;
    std::snprintf(done, sizeof(done), "ok spectrum %.0f s%s", wanted.value.number,
                  off ? " (off)" : "");
    return change(wanted, done);
}

std::string_view Session::events()
{
    const monitor::Status state = monitor::status();
    // The set values, which may still wait for the next window or capture.
    const monitor::Settings settings = setup::set_point().values.monitor;
    return reply(
        DIM "  Phase   " RESET " %s%s" RESET "\r\n"  //
        DIM "  Baseline" RESET " %s, %" PRIu32 " windows learned of %" PRIu32 " s, set %" PRIu32
            " of %" PRIu32 " windows, q %.3f%s, late %" PRIu32 "\r\n"  //
        DIM "  Events  " RESET " %" PRIu32 " since boot, active %" PRIu32 ", %" PRIu32
            " frames dropped\r\n"                                                               //
        DIM "  Trigger " RESET " k %.1f, floor rms %.3f peak %.3f kurtosis %.1f, drops %s\r\n"  //
        DIM "  Rule B  " RESET " %s, z %.1f\r\n"                                                //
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
        settings.floor[2], settings.drop ? "on" : "off",
        settings.impact_z > 0 ? "on, impact lines and sustained rise" : "off, stage A",
        settings.impact_z, settings.pre_s, settings.post_s, settings.max_s,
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
    if (state.settings.impact_z > 0) {
        length += std::snprintf(
            text_.data() + length, text_.size() - length,
            BOLD "  Rule B     cluster  body trig   body end  run  longest" RESET "\r\n");
        for (size_t channel = 0; channel < monitor::channels; ++channel) {
            if (length <= 0 || static_cast<size_t>(length) >= text_.size()) {
                break;
            }
            const auto &c = state.channel[channel];
            length +=
                std::snprintf(text_.data() + length, text_.size() - length,
                              "  %c %-4s %11" PRIu32 " %10.5f %10.5f %4u %8u\r\n",
                              "xyz"[channel / monitor::features],
                              FEATURES[channel % monitor::features], c.cluster.members, c.body_on,
                              c.body_off, unsigned{c.run.run}, unsigned{c.run.longest});
        }
    }
    if (state.longest_band_us > 0 && length > 0 && static_cast<size_t>(length) < text_.size()) {
        std::snprintf(text_.data() + length, text_.size() - length,
                      DIM "  Last computation" RESET
                          " %.1f ms, longest %.1f ms since boot, late %" PRIu32 "\r\n",
                      state.band_us / 1e3, state.longest_band_us / 1e3, state.late_bands);
    }
    return reply("%s", text_.data());
}

std::string_view Session::trigger(std::string_view arguments)
{
    if (arguments == "accept") {
        const monitor::Settings settings = monitor::settings();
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
    setup::Change wanted;
    if (!setting_commands::trigger(arguments, wanted)) {
        return result(
            "error use trigger on|off, drop on|off, k 0.5..20, floor rms|peak|kurt <v>, "
            "mode fixed|continuous, learn 30s..7d, horizon 1m..24h, quantile 90..99.9, "
            "impact 2..8|off, pre, post, max <s>, rhythm <0..100>, accept");
    }
    const bool percent = wanted.key == "monitor.quantile";
    return change(
        wanted, "ok trigger, takes effect at the next window", percent ? 100 : 1,
        percent ? "%" : nullptr,
        "ok trigger, takes effect at the next capture, with the settings that wait for it");
}

}  // namespace shell
