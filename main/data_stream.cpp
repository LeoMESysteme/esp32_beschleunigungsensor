#include "data_stream.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdio>
#include <string_view>

#include "esp_timer.h"
#include "frame_builder.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"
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

// One shell task submits one command at a time. Only the data task changes capture and mode.
std::atomic<Command> requested{Command::none};
std::atomic<const char *> reply{nullptr};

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

        if (!output_.pending()) {
            return false;
        }
        const bool progress = output_.send(port);
        if (!output_.pending() && output_.final()) {
            close_session();
        }
        return progress;
    }

private:
    bool service_connection(transport::Port &port)
    {
        const bool connected = port.connected();
        if (!connected) {
            line_length_ = 0;
            auto_started_ = false;
            connected_us_ = -1;
            if (session_ && !disconnected_) {
                capture::stop();
                disconnected_ = true;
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
        if (connected && connected_us_ < 0) {
            connected_us_ = esp_timer_get_time();
        }
        return connected;
    }

    void start_on_connect()
    {
        // Give the host time to select a profile before starting the default once per connection.
        // No capture starts before the saved settings are restored.
        if (!auto_started_ && !session_ && !output_.pending() && setup::ready() &&
            esp_timer_get_time() - connected_us_ >= PROFILE_GRACE_US) {
            const capture::State state = capture::state();
            if (state == capture::State::idle) {
                begin(default_profile());
            } else if (state == capture::State::unavailable) {
                output_.next().error("sensor unavailable");
                auto_started_ = true;
            }
        }
    }

    // INFO first and after every configuration change, then statistics, events, the band group
    // of the last window, shadow values and spectra as they become ready, then raw blocks,
    // then event raw data,
    // and the final STATUS once capture has finished. A started band group is finished before
    // the next STATS frame, so the viewer can match it to its window. If the PC falls behind,
    // whole groups are skipped, never single frames of a group.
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
        } else if (band_part_ > 0 && band_part_ <= monitor::channels) {
            output_.next().band_channel(band_, static_cast<uint8_t>(band_part_ - 1));
            ++band_part_;
        } else if (const processing::WindowStats *window = processing::front()) {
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

    bool begin(capture::Profile profile)
    {
        auto_started_ = true;
        // Windows left from an earlier session, for example a GSVmulti stream, are stale.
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
        if (!capture::start(profile)) {
            return false;
        }
        profile_ = profile;
        session_ = true;
        info_sent_ = false;
        output_.begin_session(processing::active_config().number);
        next_index_ = 0;
        return true;
    }

    void close_session()
    {
        capture::release_session();
        session_ = false;
        disconnected_ = false;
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
        if (settings_command(text)) {
            return;
        }
        if (text == "STOP" && session_) {
            capture::stop();
        } else if (!session_ && !output_.pending() &&
                   (text == "START" || text == "FULL" || text == "MONITOR")) {
            const auto profile = text == "FULL"      ? capture::Profile::full
                                 : text == "MONITOR" ? capture::Profile::monitoring
                                                     : default_profile();
            if (!setup::ready()) {
                output_.next().error("node starting");
            } else if (!begin(profile)) {
                output_.next().error(capture::state() == capture::State::unavailable
                                         ? "sensor unavailable"
                                         : "sensor not ready");
            }
        }
    }

    void read_commands(transport::Port &port)
    {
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
    std::array<char, 32> line_{};  // the longest command is a setting with its value
    size_t line_length_ = 0;
    uint64_t next_index_ = 0;
    capture::Profile profile_ = capture::Profile::full;
    bool session_ = false;
    bool disconnected_ = false;
    bool info_sent_ = false;
    uint32_t info_config_ = 0;
    uint8_t spectrum_axis_ = 0;
    uint16_t spectrum_bin_ = 0;
    monitor::RawChunk event_chunk_{};
    monitor::Status band_{};  // a member: too large for the task stack
    uint32_t band_window_ = 0;
    size_t band_part_ = 0;  // 1 to 9: next channel frame of the started group
    bool auto_started_ = false;
    int64_t connected_us_ = -1;
};

const char *apply_command(Command command, const RawStream &raw, transport::Port &port)
{
    const auto current = mode.load(std::memory_order_relaxed);
    const bool tcp = use_tcp.load(std::memory_order_relaxed);
    if (command == Command::usb || command == Command::tcp) {
        const bool next_tcp = command == Command::tcp;
        if (next_tcp != tcp) {
            if (!setup::connection_allowed(mode_name(), next_tcp ? "tcp" : "usb")) {
                return "error conflict data.output, select raw or monitor for TCP";
            }
            if (raw.active() || gsvmulti::active() || port.connected()) {
                return "busy close data connection and wait for capture to stop";
            }
            port.clear_input();
            port.clear_output();
            use_tcp.store(next_tcp, std::memory_order_relaxed);
            transport::tcp::poll(next_tcp);
        }
        return next_tcp ? "ok output tcp" : "ok output usb";
    }
    if (command == Command::gsvmulti && !setup::connection_allowed("gsvmulti", output_name())) {
        return "error conflict data.mode, select USB for GSVmulti";
    }
    if (command == Command::stream_on || command == Command::stream_off) {
        if (current != Mode::gsvmulti) {
            return "error select gsvmulti first";
        }
        if (command == Command::stream_on && !setup::ready()) {
            return "busy restoring the saved settings, try again";
        }
        return command == Command::stream_on ? gsvmulti::start(port) : gsvmulti::stop();
    }

    const Mode next = command == Command::raw       ? Mode::raw
                      : command == Command::monitor ? Mode::monitor
                                                    : Mode::gsvmulti;
    if (next != current) {
        if (raw.active() || gsvmulti::active()) {
            return "busy capture active";
        }
        if (port.connected()) {
            return "busy close data port before switching";
        }
        port.clear_input();
        port.clear_output();
        mode.store(next, std::memory_order_relaxed);
    }
    return next == Mode::raw       ? "ok mode raw"
           : next == Mode::monitor ? "ok mode monitor"
                                   : "ok mode gsvmulti";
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
    reply.store(nullptr, std::memory_order_relaxed);
    requested.store(command, std::memory_order_release);
    const char *answer = nullptr;
    while ((answer = reply.load(std::memory_order_acquire)) == nullptr) {
        vTaskDelay(1);
    }
    return answer;
}

void run(void *arg)
{
    auto &usb = *static_cast<transport::Port *>(arg);
    // Static: the frame buffer would not fit on the task stack.
    static RawStream stream;
    while (true) {
        const bool tcp = use_tcp.load(std::memory_order_relaxed);
        transport::tcp::poll(tcp);
        auto &port = tcp ? transport::tcp::port() : usb;
        const bool progress = mode.load(std::memory_order_relaxed) == Mode::gsvmulti
                                  ? gsvmulti::service(port)
                                  : stream.service(port);
        const Command command = requested.exchange(Command::none, std::memory_order_acquire);
        if (command != Command::none) {
            reply.store(apply_command(command, stream, port), std::memory_order_release);
        }
        if (!progress) {
            vTaskDelay(1);
        }
    }
}

}  // namespace data_stream
