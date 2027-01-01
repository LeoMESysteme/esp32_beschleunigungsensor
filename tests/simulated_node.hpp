// A simulated node for the host tests of the setup service: sensor, capture, processing, monitor
// and data stream. The setters keep what they are given, as the firmware does for the next
// window or capture. Each test defines node_store itself.
#pragma once

#include <atomic>
#include <cstdio>

#include "acquisition.hpp"
#include "data_stream.hpp"
#include "device_identity.hpp"
#include "iis3dwb.hpp"
#include "monitor.hpp"
#include "node_store.hpp"
#include "presets.hpp"
#include "processing.hpp"
#include "setup_validation.hpp"
#include "xyz_capture.hpp"

// ---- Simulated node ---------------------------------------------------------------------

namespace {

struct Node {
    device::Identity identity{{"esp-0123456789ab"}, {"0a1b2c3d"}, "v0.1-test", "v6.0.2"};
    uint64_t uptime_us = 100'000'000;
    capture::Snapshot capture{};
    capture::State state = capture::State::idle;
    uint8_t range_g = 2;
    capture::SpiSettings spi{5'000'000, true};
    int sensor_clock_hz = 5'000'000;
    uint32_t spectrum_s = 1;
    processing::Config spectrum{};
    bool dsp = true;
    monitor::Settings settings = monitor::default_settings();
    monitor::Status status{};
    bool searching = false;  // the learned runs of the last window are not final yet
    monitor::Event trigger{};
    monitor::SavedBand restored_band{};  // the last one queued for restore, basis 0 for none
    bool has_window = false;
    processing::WindowStats window{};
    node_store::Info store{};
    bool unsaved = false;
    const char *mode = "raw";
    const char *output = "usb";
    uint32_t revision = 0;             // configRev, see use()
    acquisition::Arbiter arbiter;      // the real one, as the data task holds it
    bool data_port_open = false;       // a program holds the data connection
    bool queue_full = false;           // the request queue of the data task has no free slot
    uint32_t next_token = 0x5f3e9a01;  // claim tokens: random on the node, fixed here
} node;

acquisition::Conditions conditions(const Node &of = node)
{
    acquisition::Conditions now;
    now.sensor = setup::inspect_sensor(of.capture.sensor_id, of.state).problem;
    now.gsvmulti = std::string_view(of.mode) == "gsvmulti";
    now.tcp = std::string_view(of.output) == "tcp";
    now.mode_profile = std::string_view(of.mode) == "monitor" ? capture::Profile::monitoring
                                                              : capture::Profile::full;
    return now;
}

// Carries out a decision as far as the setup service can see it: a started capture.
void carry_out(Node &target, const acquisition::Decision &decision)
{
    if (decision.capture == acquisition::Decision::Capture::start) {
        target.arbiter.started(true);
    }
}

// Calls that would start a capture, change the node or write flash. Atomic: tests run requests
// in parallel.
std::atomic<int> mutations;

// A node after its first start: sensor found, no capture yet, nothing saved.
Node fresh()
{
    Node result;
    result.capture.sensor_id = 0x7B;
    result.capture.range_g = 2;
    result.store.boot = "none";
    return result;
}

// A node that monitors autonomously with the preset rail-carbody and has just seen an event. The
// range was changed to 4 g during the capture.
[[maybe_unused]] Node monitoring()
{
    Node result = fresh();
    const presets::Preset &preset = *presets::find("rail-carbody", 12);
    result.mode = "monitor";
    result.settings = preset.monitor;
    result.spectrum_s = preset.spectrum_interval_s;
    result.range_g = 4;
    result.spectrum = {2, 0};
    result.state = capture::State::recording;
    result.capture.has_session = true;
    result.capture.profile = capture::Profile::monitoring;
    result.capture.range_g = 8;
    result.capture.spi_dma = true;
    result.capture.frequency_trim = -1;
    result.capture.configured = true;
    result.capture.samples = 2'133'333;
    result.capture.ring_high_water_blocks = 18;
    result.capture.dropped_blocks = 3;
    result.store = {true, true,    true,    12,      3,    0, 60, 127, 2016, {"rail-carbody"},
                    7,    "slots", nullptr, nullptr, false};
    result.revision = 7;
    auto &status = result.status;
    status.phase = monitor::Phase::event;
    status.holding = true;
    status.restored = true;
    status.band_basis = 7200;
    status.learned_windows = 71;
    status.set_size = 7200;
    status.events = 1;
    status.active_id = 1;
    status.window_count = 80;
    status.window_done_us = 99'500'000;
    status.settings = result.settings;
    acquisition::Decision decision;
    result.arbiter.autonomous_start(conditions(result), decision);
    carry_out(result, decision);
    result.trigger = {monitor::event_start,
                      monitor::flag_fast_path,
                      2,
                      1,
                      1,
                      5.25f,
                      1.0f,
                      0.1f,
                      3.5f,
                      781'234,
                      98'700'000,
                      731'234,
                      0};
    result.has_window = true;
    result.window.done_us = 99'500'000;
    result.window.axis = {{{0.1f, -1, 1, 0.25f, 1.125f, 3.0f},
                           {0.2f, -1, 1, 0.5f, 1.5f, 3.5f},
                           {9.8f, 5, 15, 0.75f, 5.25f, 20.0f}}};
    return result;
}

// A program holds the data connection, but no capture runs.
[[maybe_unused]] Node program_on_the_data_port()
{
    Node result = fresh();
    result.data_port_open = true;
    return result;
}

// Another device with other firmware on the desk, whose sensor answers with an unknown ID.
[[maybe_unused]] Node unknown_sensor()
{
    Node result;
    result.identity = {{"esp-ba9876543210"}, {"ffffffff"}, "v0.2-test", "v6.0.2"};
    result.state = capture::State::unavailable;
    result.capture.sensor_id = 0x6B;
    result.capture.range_g = 2;
    result.store.boot = "none";
    return result;
}

// Nothing answers on SPI.
[[maybe_unused]] Node no_sensor()
{
    Node result = unknown_sensor();
    result.capture.sensor_id = 0;
    return result;
}

}  // namespace

namespace device {
const Identity &identity()
{
    return node.identity;
}
uint64_t uptime_us()
{
    return node.uptime_us;
}
}  // namespace device

namespace capture {
Snapshot snapshot()
{
    return node.capture;
}
State state()
{
    return node.state;
}
uint32_t queued_blocks()
{
    return 0;
}
SpiSettings spi_settings()
{
    return node.spi;
}
uint8_t requested_range()
{
    return node.range_g;
}
bool set_range(uint8_t range_g)
{
    node.range_g = range_g;
    return ++mutations != 0;
}
// Refused during a session, as in the firmware.
bool set_spi(int clock_hz, bool dma)
{
    if (session_active(node.state)) {
        return false;
    }
    node.spi = {clock_hz, dma};
    return ++mutations != 0;
}
bool start(Profile)
{
    return ++mutations != 0;
}
void stop()
{
    ++mutations;
}
}  // namespace capture

namespace iis3dwb {
int clock_hz()
{
    return node.sensor_clock_hz;
}
}  // namespace iis3dwb

namespace processing {
bool latest(WindowStats &out)
{
    out = node.window;
    return node.has_window;
}
Config active_config()
{
    return node.spectrum;
}
uint32_t requested_spectrum_interval()
{
    return node.spectrum_s;
}
bool resampler_dsp()
{
    return node.dsp;
}
bool set_spectrum_interval(uint32_t seconds)
{
    node.spectrum_s = seconds;
    return ++mutations != 0;
}
void set_resampler_dsp(bool dsp)
{
    node.dsp = dsp;
    ++mutations;
}
}  // namespace processing

namespace monitor {
Settings default_settings()
{
    return presets::find("machine", 7)->monitor;
}
Settings settings()
{
    return node.settings;
}
Status status()
{
    return node.status;
}
uint32_t window_count()
{
    return node.status.window_count - (node.searching ? 1 : 0);
}
bool last_trigger(Event &out)
{
    out = node.trigger;
    return out.kind == event_start;
}
bool set_settings(const Settings &settings)
{
    node.settings = settings;
    return ++mutations != 0;
}
void request_baseline_reset()
{
    ++mutations;
}
void request_rhythm_accept()
{
    ++mutations;
}
void restore_band(const SavedBand &band)
{
    node.restored_band = band;
    ++mutations;
}
}  // namespace monitor

namespace data_stream {
const char *mode_name()
{
    return node.mode;
}
const char *output_name()
{
    return node.output;
}
const char *control(Command command)
{
    node.mode = command == Command::raw        ? "raw"
                : command == Command::monitor  ? "monitor"
                : command == Command::gsvmulti ? "gsvmulti"
                                               : node.mode;
    node.output = command == Command::usb ? "usb" : command == Command::tcp ? "tcp" : node.output;
    ++mutations;
    return "ok";
}
const char *connect(std::string_view mode, std::string_view output)
{
    if (node.queue_full) {
        return "queueFull";
    }
    const char *const to_mode = mode == "raw" ? "raw" : mode == "monitor" ? "monitor" : "gsvmulti";
    const char *const to_output = output == "tcp" ? "tcp" : "usb";
    if (std::string_view(to_mode) == node.mode && std::string_view(to_output) == node.output) {
        return nullptr;
    }
    const acquisition::Snapshot snapshot = node.arbiter.snapshot();
    if (snapshot.running || snapshot.preview != acquisition::Phase::none) {
        return "capture";
    }
    if (node.data_port_open) {
        return "dataPortOpen";
    }
    node.mode = to_mode;
    node.output = to_output;
    ++mutations;
    return nullptr;
}
// As data_stream::ask() answers.
acquisition::Reply queue_full()
{
    acquisition::Reply busy;
    busy.result = acquisition::Result::busy;
    busy.next = "wait";
    busy.reason = "queueFull";
    return busy;
}
acquisition::Reply preview(Command command, std::string_view id,
                           std::optional<capture::Profile> wish)
{
    if (node.queue_full) {
        return queue_full();
    }
    acquisition::Decision decision;
    acquisition::Token token{};
    std::snprintf(token.data(), token.size(), "%08x", static_cast<unsigned>(node.next_token++));
    const acquisition::Reply reply =
        command == Command::preview_start
            ? node.arbiter.preview_start(id, wish, conditions(), int64_t(node.uptime_us),
                                         token.data(), decision)
            : node.arbiter.preview_stop(id, decision);
    carry_out(node, decision);
    return reply;
}
acquisition::Reply autonomous(bool on)
{
    if (node.queue_full) {
        return queue_full();
    }
    acquisition::Decision decision;
    const acquisition::Reply reply = on ? node.arbiter.autonomous_start(conditions(), decision)
                                        : node.arbiter.autonomous_stop(decision);
    carry_out(node, decision);
    return reply;
}
acquisition::Snapshot acquisition_state()
{
    return node.arbiter.snapshot();
}
acquisition::Snapshot autonomous_ended()
{
    if (node.arbiter.snapshot().owner == acquisition::Owner::autonomous) {
        node.arbiter.finished();  // the stop that was taken before this call
    }
    return acquisition_state();
}
}  // namespace data_stream
