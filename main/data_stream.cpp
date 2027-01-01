#include "data_stream.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cinttypes>
#include <cstdio>
#include <string_view>

#include "command_queue.hpp"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "raw_stream.hpp"
#include "setup_changes.hpp"
#include "setup_validation.hpp"
#include "tcp_port.hpp"
#include "transport.hpp"
#include "xyz_capture.hpp"

namespace data_stream {
namespace {

constexpr const char *TAG = "data";

enum class Mode { raw, monitor, gsvmulti };
std::atomic<Mode> mode{Mode::raw};
std::atomic<bool> use_tcp{false};

capture::Profile default_profile()
{
    return mode.load(std::memory_order_relaxed) == Mode::monitor ? capture::Profile::monitoring
                                                                 : capture::Profile::full;
}

// Requests of other tasks. Four slots: the shell, the restore at boot and a setup channel can
// wait at the same time, each for its own reply.
struct Request {
    Command command;
    std::array<char, acquisition::id_bytes + 1> id;
    std::optional<capture::Profile> wish;
    Mode mode = Mode::raw;  // connection: what to select
    bool tcp = false;
};
struct Reply {
    const char *text;
    acquisition::Reply result;
};
CommandQueue<Request, Reply, 4> requests;

// The data task decides who owns the capture. Other tasks read a copy.
acquisition::Arbiter arbiter;
portMUX_TYPE state_lock = portMUX_INITIALIZER_UNLOCKED;
acquisition::Snapshot published;

void publish()
{
    const acquisition::Snapshot snapshot = arbiter.snapshot();
    portENTER_CRITICAL(&state_lock);
    published = snapshot;
    portEXIT_CRITICAL(&state_lock);
}

acquisition::Conditions conditions(bool ready)
{
    const capture::Snapshot snapshot = capture::snapshot();
    acquisition::Conditions now;
    now.ready = ready;
    now.sensor = setup::inspect_sensor(snapshot.sensor_id, capture::state()).problem;
    now.gsvmulti = mode.load(std::memory_order_relaxed) == Mode::gsvmulti;
    now.tcp = use_tcp.load(std::memory_order_relaxed);
    now.mode_profile = default_profile();
    return now;
}

// A capture of any owner or a preview, even one that waits for the data port, keeps mode and
// output as they are.
bool capture_busy(const RawStream &raw)
{
    return raw.active() || gsvmulti::active() || capture::session_active(capture::state()) ||
           arbiter.snapshot().preview != acquisition::Phase::none;
}

Reply apply_command(const Request &request, RawStream &raw, transport::Port &port, bool ready)
{
    const Command command = request.command;
    const auto current = mode.load(std::memory_order_relaxed);
    const bool tcp = use_tcp.load(std::memory_order_relaxed);
    acquisition::Decision decision;
    Reply reply{nullptr, {}};
    switch (command) {
        case Command::preview_start: {
            // Only the client that asked knows it. Random, not derived from the device ID; it
            // guards against a program that opens the port by chance, not against an attacker.
            acquisition::Token token{};
            std::snprintf(token.data(), token.size(), "%08" PRIx32, esp_random());
            reply.result = arbiter.preview_start(request.id.data(), request.wish, conditions(ready),
                                                 esp_timer_get_time(), token.data(), decision);
            if (!raw.carry_out(decision, port)) {
                reply.result = {};
                reply.result.result = acquisition::Result::unavailable;
                reply.result.reason = "sensorNotReady";
            }
            return reply;
        }
        case Command::preview_stop:
            reply.result = arbiter.preview_stop(request.id.data(), decision);
            raw.carry_out(decision, port);
            return reply;
        case Command::autonomous_start:
            reply.result = arbiter.autonomous_start(conditions(ready), decision);
            if (!raw.carry_out(decision, port)) {
                reply.result.result = acquisition::Result::unavailable;
                reply.result.reason = "sensorNotReady";
            }
            return reply;
        case Command::autonomous_stop:
            if (!ready) {
                reply.result.result = acquisition::Result::unavailable;
                reply.result.reason = "restoring";
                return reply;
            }
            reply.result = arbiter.autonomous_stop(decision);
            raw.carry_out(decision, port);
            return reply;
        case Command::connection:
            if (request.mode == current && request.tcp == tcp) {
                return reply;
            }
            if (capture_busy(raw)) {
                reply.text = "capture";
            } else if (port.connected()) {
                reply.text = "dataPortOpen";
            } else {
                port.clear_input();
                port.clear_output();
                mode.store(request.mode, std::memory_order_relaxed);
                if (request.tcp != tcp) {
                    use_tcp.store(request.tcp, std::memory_order_relaxed);
                    transport::tcp::poll(request.tcp);
                }
            }
            return reply;
        default:
            break;
    }
    if (command == Command::usb || command == Command::tcp) {
        const bool next_tcp = command == Command::tcp;
        if (next_tcp != tcp) {
            if (!setup::connection_allowed(mode_name(), next_tcp ? "tcp" : "usb")) {
                reply.text = "error conflict data.output, select raw or monitor for TCP";
                return reply;
            }
            // The restore at boot switches in any case: no stream runs yet, and a program that
            // reopened the port at once must not keep the node from its saved output.
            if (ready && (capture_busy(raw) || port.connected())) {
                reply.text = "busy close data connection and wait for capture to stop";
                return reply;
            }
            port.clear_input();
            port.clear_output();
            use_tcp.store(next_tcp, std::memory_order_relaxed);
            transport::tcp::poll(next_tcp);
        }
        reply.text = next_tcp ? "ok output tcp" : "ok output usb";
        return reply;
    }
    if (command == Command::gsvmulti && !setup::connection_allowed("gsvmulti", output_name())) {
        reply.text = "error conflict data.mode, select USB for GSVmulti";
        return reply;
    }
    if (command == Command::stream_on || command == Command::stream_off) {
        if (current != Mode::gsvmulti) {
            reply.text = "error select gsvmulti first";
        } else if (command == Command::stream_on && !ready) {
            reply.text = "busy restoring the saved settings, try again";
        } else if (command == Command::stream_off) {
            reply.text = gsvmulti::stop();
        } else {
            const bool was_active = gsvmulti::active();
            reply.text = gsvmulti::start(port);
            if (!was_active && gsvmulti::active()) {
                arbiter.gsvmulti_started();  // owner and epoch, as for every capture
            }
        }
        return reply;
    }

    const Mode next = command == Command::raw       ? Mode::raw
                      : command == Command::monitor ? Mode::monitor
                                                    : Mode::gsvmulti;
    if (next != current) {
        if (ready && capture_busy(raw)) {
            reply.text = "busy capture active";
            return reply;
        }
        if (ready && port.connected()) {
            reply.text = "busy close data port before switching";
            return reply;
        }
        port.clear_input();
        port.clear_output();
        mode.store(next, std::memory_order_relaxed);
    }
    reply.text = next == Mode::raw       ? "ok mode raw"
                 : next == Mode::monitor ? "ok mode monitor"
                                         : "ok mode gsvmulti";
    return reply;
}

Reply ask(const Request &request)
{
    uint32_t ticket = 0;
    Reply reply{"busy too many requests, try again", {}};
    reply.result.result = acquisition::Result::busy;
    reply.result.next = "wait";
    reply.result.reason = "queueFull";
    if (!requests.submit(request, ticket)) {
        return reply;
    }
    while (!requests.collect(ticket, reply)) {
        vTaskDelay(1);
    }
    return reply;
}

// The saved autonomous start, once per boot. Logs on UART0 why an enabled start did not happen,
// because nothing else reports it.
void start_after_boot(RawStream &stream, transport::Port &port, bool ready)
{
    const bool enabled = setup::boot_autonomous();
    acquisition::Reply reply;
    const acquisition::Decision decision =
        arbiter.after_restore(conditions(ready), enabled, &reply);
    if (!enabled || arbiter.boot_pending()) {
        return;
    }
    if (reply.result != acquisition::Result::ok) {
        ESP_LOGW(TAG, "saved autonomous start skipped for this boot: %s",
                 reply.reason != nullptr ? reply.reason : acquisition::name(reply.result));
    } else if (!stream.carry_out(decision, port)) {
        ESP_LOGW(TAG, "saved autonomous start failed: the capture did not start");
    } else {
        ESP_LOGI(TAG, "saved autonomous start: monitoring");
    }
}

// The autonomous detection after its capture ended by an error. Without this the node would
// watch nothing until somebody notices.
void restart_after_error(RawStream &stream, transport::Port &port, bool ready)
{
    bool tried = false;
    const acquisition::Decision decision =
        arbiter.restart(conditions(ready), esp_timer_get_time(), tried);
    const bool started = stream.carry_out(decision, port);
    if (tried) {
        const acquisition::Snapshot state = arbiter.snapshot();
        ESP_LOGW(TAG, "autonomous detection after error %" PRIu32 " (%s): %s", state.errors,
                 state.last_error != nullptr ? state.last_error : "unknown",
                 started && !state.restarting ? "started again" : "waits");
    }
}

}  // namespace

const char *mode_name()
{
    const auto current = mode.load(std::memory_order_relaxed);
    return current == Mode::raw ? "raw" : current == Mode::monitor ? "monitor" : "gsvmulti";
}

const char *output_name()
{
    return use_tcp.load(std::memory_order_relaxed) ? "tcp" : "usb";
}

const char *control(Command command)
{
    return ask({command, {}, std::nullopt}).text;
}

const char *connect(std::string_view mode, std::string_view output)
{
    Request request{Command::connection, {}, std::nullopt};
    request.mode = mode == "raw" ? Mode::raw : mode == "monitor" ? Mode::monitor : Mode::gsvmulti;
    request.tcp = output == "tcp";
    const Reply reply = ask(request);
    return reply.result.result == acquisition::Result::busy ? reply.result.reason : reply.text;
}

acquisition::Reply preview(Command command, std::string_view id,
                           std::optional<capture::Profile> wish)
{
    Request request{command, {}, wish};
    id.copy(request.id.data(), std::min(id.size(), acquisition::id_bytes));
    return ask(request).result;
}

acquisition::Reply autonomous(bool on)
{
    return ask({on ? Command::autonomous_start : Command::autonomous_stop, {}, std::nullopt})
        .result;
}

acquisition::Snapshot acquisition_state()
{
    portENTER_CRITICAL(&state_lock);
    const acquisition::Snapshot copy = published;
    portEXIT_CRITICAL(&state_lock);
    return copy;
}

acquisition::Snapshot autonomous_ended()
{
    acquisition::Snapshot state = acquisition_state();
    for (int i = 0; i < 100 && state.owner == acquisition::Owner::autonomous; ++i) {
        vTaskDelay(pdMS_TO_TICKS(10));
        state = acquisition_state();
    }
    return state;
}

void run(void *arg)
{
    auto &usb = *static_cast<transport::Port *>(arg);
    // Static: the frame buffer would not fit on the task stack.
    static RawStream stream(arbiter, default_profile);
    static Request request;  // static: off the 4 KB task stack
    while (true) {
        const bool tcp = use_tcp.load(std::memory_order_relaxed);
        transport::tcp::poll(tcp);
        auto &port = tcp ? transport::tcp::port() : usb;
        const bool binary = mode.load(std::memory_order_relaxed) != Mode::gsvmulti;
        // A restore may finish from another task. Use one readiness snapshot so every
        // client start in this iteration comes after the autonomous boot decision.
        const bool ready = setup::ready();
        if (ready && arbiter.boot_pending()) {
            start_after_boot(stream, port, ready);
        }
        bool progress = false;
        if (binary) {
            progress = stream.step(port, ready);
        } else {
            progress = gsvmulti::service(port);
            stream.carry_out(arbiter.tick(esp_timer_get_time()), port);
        }
        // The GSVmulti stream releases its capture itself.
        if (arbiter.snapshot().owner == acquisition::Owner::gsvmulti && !gsvmulti::active()) {
            arbiter.finished();
        }
        if (arbiter.restarting()) {
            restart_after_error(stream, port, ready);
        }
        uint32_t ticket = 0;
        while (requests.next(ticket, request)) {
            const Reply reply = apply_command(request, stream, port, ready);
            publish();  // the caller reads the state its request left
            requests.answer(ticket, reply);
        }
        publish();
        if (!progress) {
            vTaskDelay(1);
        }
    }
}

}  // namespace data_stream
