#include "data_stream.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdio>
#include <string_view>

#include "command_queue.hpp"
#include "device_identity.hpp"
#include "esp_timer.h"
#include "frame_builder.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"
#include "setup_validation.hpp"
#include "tcp_port.hpp"
#include "transport.hpp"
#include "xyz_capture.hpp"

namespace data_stream {
namespace {

enum class Mode { raw, monitor, gsvmulti };
std::atomic<Mode> mode{Mode::raw};
std::atomic<bool> use_tcp{false};
constexpr int64_t PROFILE_GRACE_US = 350'000;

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

acquisition::Conditions conditions()
{
    const capture::Snapshot snapshot = capture::snapshot();
    acquisition::Conditions now;
    now.ready = setup::ready();
    now.sensor = setup::inspect_sensor(snapshot.sensor_id, capture::state()).problem;
    now.gsvmulti = mode.load(std::memory_order_relaxed) == Mode::gsvmulti;
    now.tcp = use_tcp.load(std::memory_order_relaxed);
    now.mode_profile = default_profile();
    return now;
}

// The versioned start of a stream that joins a running capture or carries a preview.
frames::StreamStart stream_start(bool joined)
{
    const device::Identity &identity = device::identity();
    const auto hex = [](char ch) -> uint32_t {
        return ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : 0;
    };
    frames::StreamStart start{};
    // "esp-" and twelve hex digits of the base MAC address.
    for (size_t i = 0; i < start.device.size(); ++i) {
        start.device[i] =
            static_cast<uint8_t>(hex(identity.id[4 + 2 * i]) << 4 | hex(identity.id[5 + 2 * i]));
    }
    for (size_t i = 0; i < 8; ++i) {
        start.boot_id = start.boot_id << 4 | hex(identity.boot_id[i]);
    }
    const acquisition::Snapshot snapshot = arbiter.snapshot();
    start.owner = static_cast<uint8_t>(snapshot.owner);
    start.joined = joined;
    start.epoch = snapshot.epoch;
    processing::WindowStats window;
    start.window_index =
        joined && processing::latest(window) ? window.first_index + processing::window_samples : 0;
    start.samples = joined ? capture::snapshot().samples : 0;
    return start;
}

// Holds the frame being sent and sends it in pieces as the port has room.
class Output {
public:
    // Builds the next frame. Call only when nothing is pending.
    frames::Builder &next()
    {
        sent_ = 0;
        return frames_;
    }

    void begin_session(uint32_t config_number)
    {
        frames_.begin_session(config_number);
    }

    bool pending() const
    {
        return sent_ < frames_.size();
    }

    void discard()
    {
        sent_ = frames_.size();
    }

    bool send(transport::Port &port)
    {
        const size_t count = port.write(frames_.data() + sent_, frames_.size() - sent_);
        sent_ += count;
        return count != 0;
    }

    bool final() const
    {
        return frames_.final();
    }

private:
    frames::Builder frames_;
    size_t sent_ = 0;
};

class RawStream {
public:
    bool active() const
    {
        return session_ || output_.pending();
    }

    bool service(transport::Port &port)
    {
        if (!service_connection(port)) {
            return false;
        }

        read_commands(port);
        start_on_connect();
        if (!output_.pending() && session_) {
            next_frame();
        }

        const bool setup = arbiter.stream() == acquisition::Stream::setup;
        if (!output_.pending()) {
            if (setup) {
                watch(false, false, port);
            }
            return false;
        }
        const bool progress = output_.send(port);
        if (setup) {
            watch(true, progress, port);
        }
        if (!output_.pending() && output_.final()) {
            close_session();
        }
        return progress;
    }

    // Carries out a decision of the arbiter: first the capture, then the stream on the port.
    // Returns false when a start was refused.
    bool carry_out(const acquisition::Decision &decision, transport::Port &port)
    {
        using acquisition::Decision;
        if (decision.capture == Decision::Capture::stop) {
            capture::stop();
        }
        bool started = true;
        if (decision.capture == Decision::Capture::start) {
            if (decision.stream == Decision::Stream::own) {
                prepare();
            }
            started = capture::start(decision.profile);
            arbiter.started(started);
        }
        switch (decision.stream) {
            case Decision::Stream::own:
                if (started) {
                    open(decision.profile, arbiter.stream() == acquisition::Stream::setup, false);
                }
                break;
            case Decision::Stream::join:
                prepare();
                open(decision.profile, true, true);
                break;
            case Decision::Stream::end:
                session_ = false;
                break;
            case Decision::Stream::abandon:
                session_ = false;
                output_.discard();
                port.clear_output();
                break;
            case Decision::Stream::none:
                break;
        }
        return started;
    }

private:
    // A preview that takes nothing for a while ends, so it cannot hold its capture forever.
    void watch(bool waiting, bool progress, transport::Port &port)
    {
        carry_out(arbiter.preview_output(waiting, progress, esp_timer_get_time()), port);
    }

    bool service_connection(transport::Port &port)
    {
        const bool connected = port.connected();
        if (!connected) {
            line_length_ = 0;
            auto_started_ = false;
            connected_us_ = -1;
            if (open_) {
                open_ = false;
                // A stream that owns its capture stops it and waits for its end, as before.
                // A stream that joined a capture just ends.
                const bool owned = arbiter.stream_owns();
                const acquisition::Decision decision = arbiter.port_closed();
                if (decision.capture == acquisition::Decision::Capture::stop) {
                    capture::stop();
                }
                if (session_ && !disconnected_) {
                    if (owned) {
                        disconnected_ = true;
                    } else {
                        session_ = false;
                    }
                }
            }
            output_.discard();
        }

        if (disconnected_) {
            if (capture::state() == capture::State::finished) {
                close_session();
                port.clear_output();
            }
            return false;
        }
        if (connected && !open_) {
            open_ = true;
            connected_us_ = esp_timer_get_time();
            carry_out(arbiter.port_opened(connected_us_), port);
        }
        return connected;
    }

    void start_on_connect()
    {
        // Give the host time to select a profile before starting the default once per connection.
        // No capture starts before the saved settings are restored. A port opened for a preview
        // starts nothing by itself.
        if (!auto_started_ && !session_ && !output_.pending() && setup::ready() &&
            arbiter.stream() == acquisition::Stream::classic &&
            esp_timer_get_time() - connected_us_ >= PROFILE_GRACE_US) {
            const capture::State state = capture::state();
            if (state == capture::State::unavailable) {
                output_.next().error("sensor unavailable");
                auto_started_ = true;
            } else if (state == capture::State::idle ||
                       arbiter.snapshot().owner == acquisition::Owner::autonomous) {
                const acquisition::Decision decision = arbiter.classic_session(default_profile());
                if (decision.capture != acquisition::Decision::Capture::none ||
                    decision.stream != acquisition::Decision::Stream::none) {
                    auto_started_ = true;
                    carry_out(decision, *port_);
                }
            }
        }
    }

    // INFO first and after every configuration change, then the versioned start of a stream that
    // joined a capture or carries a preview, then statistics, events, the band group of the last
    // window, shadow values and spectra as they become ready, then raw blocks, then event raw
    // data, and the final STATUS once capture has finished. A started band group is finished
    // before the next STATS frame, so the viewer can match it to its window. If the PC falls
    // behind, whole groups are skipped, never single frames of a group.
    void next_frame()
    {
        const capture::State state = capture::state();
        if (state == capture::State::starting) {
            return;
        }
        const processing::Config config = processing::active_config();
        if (!info_sent_ || config.number != info_config_) {
            output_.next().info(config, profile_);
            info_sent_ = true;
            info_config_ = config.number;
        } else if (start_pending_) {
            output_.next().stream_start(start_);
            start_pending_ = false;
        } else if (band_part_ > 0 && band_part_ <= monitor::channels) {
            output_.next().band_channel(band_, static_cast<uint8_t>(band_part_ - 1));
            ++band_part_;
        } else if (stop_joined_) {
            // STOP of a program that joined: the counters so far, the capture goes on.
            output_.next().final_status(joined_result());
        } else if (const processing::WindowStats *window = processing::front()) {
            count_losses(*window);
            output_.next().stats(*window);
            processing::pop();
        } else if (const monitor::Event *event = monitor::event_front()) {
            output_.next().event(*event);
            monitor::event_pop();
        } else if (monitor::window_count() != band_window_) {
            band_ = monitor::status();
            band_window_ = band_.window_count;
            output_.next().band_header(band_);
            band_part_ = 1;
        } else if (const auto *shadow = processing::bands::front()) {
            output_.next().shadow_band_values(*shadow);
            processing::bands::pop();
        } else if (const processing::Spectrum *spectrum = profile_ == capture::Profile::full
                                                              ? processing::spectrum_front()
                                                              : nullptr) {
            const size_t left = processing::spectrum_bins - spectrum_bin_;
            const auto bins = static_cast<uint16_t>(std::min(left, frames::spectrum_chunk_bins));
            output_.next().spectrum(*spectrum, spectrum_axis_, spectrum_bin_, bins);
            spectrum_bin_ += bins;
            if (spectrum_bin_ == processing::spectrum_bins) {
                spectrum_bin_ = 0;
                if (++spectrum_axis_ == spectrum->amplitude.size()) {
                    spectrum_axis_ = 0;
                    processing::spectrum_pop();
                }
            }
        } else if (const capture::Block *block =
                       profile_ == capture::Profile::full ? capture::front() : nullptr) {
            output_.next().raw(*block, next_index_, capture::front_us());
            next_index_ += capture::samples_per_block;
            // The outgoing frame has its own copy, so the slot can be reused before transmission.
            capture::pop();
        } else if (monitor::raw_next(event_chunk_)) {
            output_.next().event_raw(event_chunk_);
        } else if (state == capture::State::finished) {
            output_.next().final_status(capture::result());
        }
    }

    // Windows and event frames a preview did not get because it fell behind.
    void count_losses(const processing::WindowStats &window)
    {
        if (arbiter.stream() != acquisition::Stream::setup) {
            return;
        }
        const uint32_t events = monitor::dropped_frames();
        arbiter.lost((window.dropped - seen_windows_) + (events - seen_events_));
        seen_windows_ = window.dropped;
        seen_events_ = events;
    }

    capture::Result joined_result() const
    {
        const capture::Snapshot snapshot = capture::snapshot();
        capture::Result result{};
        result.samples = snapshot.samples;
        result.last_block_us = snapshot.latest_block_us;
        result.fifo_overruns = snapshot.fifo_overruns;
        result.spi_errors = snapshot.spi_errors;
        result.tag_errors = snapshot.tag_errors;
        result.dropped_blocks = snapshot.dropped_blocks;
        result.ring_high_water_blocks = snapshot.ring_high_water_blocks;
        return result;
    }

    // Windows left from an earlier session, for example a GSVmulti stream, are stale.
    void prepare()
    {
        while (processing::front() != nullptr) {
            processing::pop();
        }
        processing::spectrum_pop();
        processing::bands::pop();
        monitor::consumer_reset();
        band_window_ = monitor::window_count();
        band_part_ = 0;
        spectrum_axis_ = 0;
        spectrum_bin_ = 0;
    }

    // A stream begins: with the capture it started, or joined to a running one. A joined stream
    // and every preview begin with the versioned start after INFO.
    void open(capture::Profile profile, bool start_frame, bool joined)
    {
        auto_started_ = true;
        profile_ = profile;
        session_ = true;
        info_sent_ = false;
        stop_joined_ = false;
        start_pending_ = start_frame;
        if (start_frame) {
            start_ = stream_start(joined);
        }
        // A new capture counts its lost windows from zero; the last window may still be one of
        // the capture before.
        processing::WindowStats window;
        seen_windows_ = joined && processing::latest(window) ? window.dropped : 0;
        seen_events_ = monitor::dropped_frames();
        output_.begin_session(processing::active_config().number);
        next_index_ = joined ? capture::snapshot().samples : 0;
    }

    void close_session()
    {
        // The data task releases the capture once no stream is active.
        session_ = false;
        disconnected_ = false;
        stop_joined_ = false;
    }

    // Baseline settings from the viewer, as on the shell (design section 8.4). Unknown lines
    // are ignored, so older viewers and firmware stay compatible. setup::change() never waits
    // for flash: the store task saves the new revision.
    bool settings_command(std::string_view text)
    {
        if (text == "RESET") {
            monitor::request_baseline_reset();
            return true;
        }
        setup::Change wanted;
        const setting_commands::Data parsed = setting_commands::data_port(text, wanted);
        if (parsed == setting_commands::Data::other) {
            return false;
        }
        setup::Problem problem{setup::Error::wrong_type, wanted.key};
        if (parsed == setting_commands::Data::change) {
            problem = setup::change({nullptr, {&wanted, 1}});
        }
        if (problem && !output_.pending()) {
            // The live view keeps its session after texts with this beginning. ERROR texts stay
            // within 64 bytes, the limit of its frame check.
            char message[65];
            std::snprintf(message, sizeof(message), "error setting out of range: %s %.*s",
                          setup::name(problem.error), static_cast<int>(problem.key.size()),
                          problem.key.data());
            output_.next().error(message);
        }
        return true;
    }

    void command(std::string_view text)
    {
        // The commands of the data port belong to the classic protocol. A preview takes none.
        if (arbiter.stream() != acquisition::Stream::classic || settings_command(text)) {
            return;
        }
        if (text == "STOP" && session_) {
            const acquisition::Decision decision = arbiter.classic_stop();
            if (decision.capture == acquisition::Decision::Capture::stop) {
                capture::stop();
            } else if (decision.stream == acquisition::Decision::Stream::end) {
                stop_joined_ = true;
            }
        } else if (!session_ && !output_.pending() &&
                   (text == "START" || text == "FULL" || text == "MONITOR")) {
            const auto profile = text == "FULL"      ? capture::Profile::full
                                 : text == "MONITOR" ? capture::Profile::monitoring
                                                     : default_profile();
            if (!setup::ready()) {
                output_.next().error("node starting");
                return;
            }
            const acquisition::Decision decision = arbiter.classic_session(profile);
            const bool begins = decision.capture != acquisition::Decision::Capture::none ||
                                decision.stream != acquisition::Decision::Stream::none;
            if (!begins || !carry_out(decision, *port_)) {
                output_.next().error(capture::state() == capture::State::unavailable
                                         ? "sensor unavailable"
                                         : "sensor not ready");
            }
        }
    }

    void read_commands(transport::Port &port)
    {
        port_ = &port;
        uint8_t bytes[64];
        const size_t length = port.read(bytes, sizeof(bytes));
        for (size_t i = 0; i < length; ++i) {
            const char ch = static_cast<char>(bytes[i]);
            if (ch == '\n') {
                if (line_length_ <= line_.size()) {
                    std::string_view text(line_.data(), line_length_);
                    if (!text.empty() && text.back() == '\r') {
                        text.remove_suffix(1);
                    }
                    command(text);
                }
                line_length_ = 0;
            } else if (line_length_ < line_.size()) {
                line_[line_length_++] = ch;
            } else {
                line_length_ = line_.size() + 1;
            }
        }
    }

    Output output_;
    transport::Port *port_ = nullptr;
    std::array<char, 32> line_{};  // the longest command is a setting with its value
    size_t line_length_ = 0;
    uint64_t next_index_ = 0;
    capture::Profile profile_ = capture::Profile::full;
    bool session_ = false;
    bool disconnected_ = false;
    bool open_ = false;  // the port was connected at the last check
    bool info_sent_ = false;
    bool start_pending_ = false;
    bool stop_joined_ = false;
    frames::StreamStart start_{};
    uint32_t info_config_ = 0;
    uint32_t seen_windows_ = 0;
    uint32_t seen_events_ = 0;
    uint8_t spectrum_axis_ = 0;
    uint16_t spectrum_bin_ = 0;
    monitor::RawChunk event_chunk_{};
    monitor::Status band_{};  // a member: too large for the task stack
    uint32_t band_window_ = 0;
    size_t band_part_ = 0;  // 1 to 9: next channel frame of the started group
    bool auto_started_ = false;
    int64_t connected_us_ = -1;
};

// Nobody receives the capture of the autonomous detection or of a reserved preview: its queues
// are emptied here, so they never count losses that no one could have avoided.
void drain()
{
    while (processing::front() != nullptr) {
        processing::pop();
    }
    processing::spectrum_pop();
    while (processing::bands::front() != nullptr) {
        processing::bands::pop();
    }
    while (monitor::event_front() != nullptr) {
        monitor::event_pop();
    }
    while (capture::front() != nullptr) {
        capture::pop();
    }
}

// A capture of any owner or a preview, even one that waits for the data port, keeps mode and
// output as they are.
bool capture_busy(const RawStream &raw)
{
    return raw.active() || gsvmulti::active() || capture::session_active(capture::state()) ||
           arbiter.snapshot().preview != acquisition::Phase::none;
}

Reply apply_command(const Request &request, RawStream &raw, transport::Port &port)
{
    const Command command = request.command;
    const auto current = mode.load(std::memory_order_relaxed);
    const bool tcp = use_tcp.load(std::memory_order_relaxed);
    acquisition::Decision decision;
    Reply reply{nullptr, {}};
    switch (command) {
        case Command::preview_start:
            reply.result = arbiter.preview_start(request.id.data(), request.wish, conditions(),
                                                 esp_timer_get_time(), decision);
            raw.carry_out(decision, port);
            return reply;
        case Command::preview_stop:
            reply.result = arbiter.preview_stop(request.id.data(), decision);
            raw.carry_out(decision, port);
            return reply;
        case Command::autonomous_start:
            reply.result = arbiter.autonomous_start(conditions(), decision);
            if (!raw.carry_out(decision, port)) {
                reply.result.result = acquisition::Result::unavailable;
                reply.result.reason = "sensorNotReady";
            }
            return reply;
        case Command::autonomous_stop:
            reply.result = arbiter.autonomous_stop(decision);
            raw.carry_out(decision, port);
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
            if (capture_busy(raw) || port.connected()) {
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
        } else if (command == Command::stream_on && !setup::ready()) {
            reply.text = "busy restoring the saved settings, try again";
        } else {
            reply.text = command == Command::stream_on ? gsvmulti::start(port) : gsvmulti::stop();
        }
        return reply;
    }

    const Mode next = command == Command::raw       ? Mode::raw
                      : command == Command::monitor ? Mode::monitor
                                                    : Mode::gsvmulti;
    if (next != current) {
        if (capture_busy(raw)) {
            reply.text = "busy capture active";
            return reply;
        }
        if (port.connected()) {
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
    if (!requests.submit(request, ticket)) {
        return reply;
    }
    while (!requests.collect(ticket, reply)) {
        vTaskDelay(1);
    }
    return reply;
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

void run(void *arg)
{
    auto &usb = *static_cast<transport::Port *>(arg);
    // Static: the frame buffer would not fit on the task stack.
    static RawStream stream;
    static Request request;  // static: off the 4 KB task stack
    while (true) {
        const bool tcp = use_tcp.load(std::memory_order_relaxed);
        transport::tcp::poll(tcp);
        auto &port = tcp ? transport::tcp::port() : usb;
        const bool binary = mode.load(std::memory_order_relaxed) != Mode::gsvmulti;
        const bool progress = binary ? stream.service(port) : gsvmulti::service(port);
        stream.carry_out(arbiter.tick(esp_timer_get_time()), port);
        if (binary) {
            if (!stream.active() && capture::session_active(capture::state())) {
                drain();
            }
            // Once every stream on a finished capture has sent its final STATUS.
            if (capture::state() == capture::State::finished && !stream.active()) {
                capture::release_session();
                arbiter.finished();
            }
        }
        uint32_t ticket = 0;
        while (requests.next(ticket, request)) {
            const Reply reply = apply_command(request, stream, port);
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
