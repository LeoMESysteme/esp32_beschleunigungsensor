#include "raw_stream.hpp"

#include <algorithm>
#include <cstdio>

#include "device_identity.hpp"
#include "esp_timer.h"
#include "node_store.hpp"
#include "processing.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"
#include "shadow_cycle.hpp"

namespace data_stream {

bool RawStream::step(transport::Port &port, bool ready)
{
    const bool progress = service(port, ready);
    drop_stalled(progress, port);
    // A claimed preview that waited for the capture before it may begin here.
    if (!carry_out(arbiter_.tick(esp_timer_get_time()), port)) {
        refused();
    }
    if (!active() && capture::session_active(capture::state())) {
        drain();
    }
    // Once every stream on a finished capture has sent its final STATUS.
    if (capture::state() == capture::State::finished && !active()) {
        const char *reason = end_reason(capture::result());
        capture::release_session();
        arbiter_.finished(reason);
    }
    return progress;
}

bool RawStream::service(transport::Port &port, bool ready)
{
    if (!service_connection(port)) {
        return false;
    }

    read_commands(port, ready);
    start_on_connect(ready);
    // A preview sends from its claim on: the host wrote the claim line after it opened the port,
    // so pyserial on Windows has emptied its receive buffer (F4 defect D2). Waiting longer lets
    // the ring of a full-rate capture overflow (F4 defect D3).
    if (!output_.pending() && waiting_error_[0] != '\0') {
        output_.next().error(waiting_error_.data());
        waiting_error_[0] = '\0';
    } else if (!output_.pending() && session_) {
        next_frame();
    }

    const bool setup = arbiter_.stream() == acquisition::Stream::setup;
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

bool RawStream::carry_out(const acquisition::Decision &decision, transport::Port &port)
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
        arbiter_.started(started);
    }
    switch (decision.stream) {
        case Decision::Stream::own:
            if (started) {
                open(decision.profile, arbiter_.stream() == acquisition::Stream::setup, false);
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

// A preview that takes nothing for a while ends, so it cannot hold its capture forever.
void RawStream::watch(bool waiting, bool progress, transport::Port &port)
{
    carry_out(arbiter_.preview_output(waiting, progress, esp_timer_get_time()), port);
}

// A program that takes nothing any more must not hold up the detection after an error, neither
// one that joined it nor one whose own capture has ended since: the capture is released, and the
// detection starts again, only without a stream.
void RawStream::drop_stalled(bool progress, transport::Port &port)
{
    const int64_t now = esp_timer_get_time();
    if (progress || !active() || capture::state() != capture::State::finished ||
        (arbiter_.snapshot().owner != acquisition::Owner::autonomous && !arbiter_.restarting())) {
        stalled_since_us_ = -1;
    } else if (stalled_since_us_ < 0) {
        stalled_since_us_ = now;
    } else if (now - stalled_since_us_ >= acquisition::stall_us) {
        stalled_since_us_ = -1;
        output_.discard();
        waiting_error_[0] = '\0';
        port.clear_output();
        close_session();
    }
}

bool RawStream::service_connection(transport::Port &port)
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
            const bool owned = arbiter_.stream_owns();
            const acquisition::Decision decision = arbiter_.port_closed();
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
            // The next program must not receive the rest of a frame of this one.
            port.clear_output();
            waiting_error_[0] = '\0';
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
        carry_out(arbiter_.port_opened(connected_us_), port);
    }
    return connected;
}

void RawStream::start_on_connect(bool ready)
{
    // Give the host time to select a profile before starting the default once per connection.
    // No capture starts before the saved settings are restored. A port opened for a preview
    // starts nothing by itself.
    if (!auto_started_ && !session_ && !output_.pending() && ready &&
        arbiter_.stream() == acquisition::Stream::classic &&
        esp_timer_get_time() - connected_us_ >= profile_grace_us) {
        const capture::State state = capture::state();
        if (state == capture::State::unavailable) {
            output_.next().error("sensor unavailable");
            auto_started_ = true;
        } else if (state == capture::State::idle ||
                   arbiter_.snapshot().owner == acquisition::Owner::autonomous) {
            const acquisition::Decision decision = arbiter_.classic_session(default_profile_());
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
// window, shadow values, cycle results and spectra as they become ready, then raw blocks, then
// event raw data, and the final STATUS once capture has finished. A started band group is finished
// before the next STATS frame, so the viewer can match it to its window. If the PC falls
// behind, whole groups are skipped, never single frames of a group.
void RawStream::next_frame()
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
        output_.next().final_status(joined_result(capture::snapshot()));
    } else if (const processing::WindowStats *window = processing::front()) {
        count_losses(*window);
        output_.next().stats(*window);
        stats_next_ = window->first_index + processing::window_samples;
        processing::pop();
    } else if (const monitor::Event *event = monitor::event_front()) {
        output_.next().event(*event);
        monitor::event_pop();
    } else if (take_band()) {
        output_.next().band_header(band_);
        band_part_ = 1;
    } else if (const auto *shadow = processing::bands::front()) {
        output_.next().shadow_band_values(*shadow);
        processing::bands::pop();
    } else if (cycle::Result *result = shadow::take()) {
        output_.next().cycle_result(*result);
        shadow::release();
    } else if (const processing::Spectrum *spectrum =
                   profile_ == capture::Profile::full ? processing::spectrum_front() : nullptr) {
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

// The band of the newest window, once its values are final. The count is read first: a status that
// is ahead of it belongs to a newer window that is not final yet, and is taken in a later pass.
bool RawStream::take_band()
{
    const uint32_t count = monitor::window_count();
    if (count == band_window_) {
        return false;
    }
    band_ = monitor::status();
    if (band_.window_count != count) {
        return false;
    }
    // A program finds the window of a band by the STATS frame before it. The band can be ahead of
    // that frame, and after a stall the full queue has dropped the frame: then it waits, and the
    // band of a later window goes out instead.
    const uint64_t after = band_.window_first + processing::window_samples;
    if (after > stats_next_) {
        return false;
    }
    band_window_ = count;
    return after == stats_next_;
}

// Windows and event frames a preview did not get because it fell behind.
void RawStream::count_losses(const processing::WindowStats &window)
{
    if (arbiter_.stream() != acquisition::Stream::setup) {
        return;
    }
    const uint32_t events = monitor::dropped_frames();
    arbiter_.lost((window.dropped - seen_windows_) + (events - seen_events_));
    seen_windows_ = window.dropped;
    seen_events_ = events;
}

// The versioned start of a stream that joins a running capture or carries a preview.
frames::StreamStart RawStream::stream_start(bool joined) const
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
    const acquisition::Snapshot snapshot = arbiter_.snapshot();
    start.owner = static_cast<uint8_t>(snapshot.owner);
    start.joined = joined;
    start.epoch = snapshot.epoch;
    processing::WindowStats window;
    start.window_index =
        joined && processing::latest(window) ? window.first_index + processing::window_samples : 0;
    start.samples = joined ? capture::snapshot().samples : 0;
    return start;
}

// Windows left from an earlier session, for example a GSVmulti stream, are stale.
void RawStream::prepare()
{
    while (processing::front() != nullptr) {
        processing::pop();
    }
    waiting_error_[0] = '\0';
    processing::spectrum_pop();
    processing::bands::pop();
    shadow::discard();
    monitor::consumer_reset();
    band_ = monitor::status();
    band_window_ = band_.window_count;  // also when its values are not final yet
    band_part_ = 0;
    spectrum_axis_ = 0;
    spectrum_bin_ = 0;
}

// A stream begins: with the capture it started, or joined to a running one. A joined stream
// and every preview begin with the versioned start after INFO.
void RawStream::open(capture::Profile profile, bool start_frame, bool joined)
{
    auto_started_ = true;
    profile_ = profile;
    session_ = true;
    info_sent_ = false;
    stats_next_ = 0;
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

void RawStream::close_session()
{
    // The data task releases the capture once no stream is active.
    session_ = false;
    disconnected_ = false;
    stop_joined_ = false;
}

// Baseline settings from the viewer, as on the shell (design section 8.4). Unknown lines
// are ignored, so older viewers and firmware stay compatible. setup::change() never waits
// for flash: the store task saves the new revision.
bool RawStream::settings_command(std::string_view text)
{
    if (text == "RESET") {
        monitor::request_baseline_reset();
        node_store::request_save();  // erase the saved band at once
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
    if (problem) {
        // The live view keeps its session after texts with this beginning. ERROR texts stay
        // within 64 bytes, the limit of its frame check.
        char message[65];
        std::snprintf(message, sizeof(message), "error setting out of range: %s %.*s",
                      setup::name(problem.error), static_cast<int>(problem.key.size()),
                      problem.key.data());
        error(message);
    }
    return true;
}

// "PREVIEW <token>" makes this connection the preview that preview.start reserved. Without a
// reservation, with another token or during a classic session the line is ignored, as older
// firmware ignores unknown lines.
void RawStream::claim(std::string_view token)
{
    bool taken = false;
    const acquisition::Decision decision = arbiter_.claim(token, esp_timer_get_time(), taken);
    if (taken && !carry_out(decision, *port_)) {
        refused();
    }
}

// One ERROR frame for a session that could not begin.
void RawStream::refused()
{
    error(capture::state() == capture::State::unavailable ? "sensor unavailable"
                                                          : "sensor not ready");
}

// Sends an ERROR frame now, or after the frame that is being sent. Only the last one waits.
void RawStream::error(const char *text)
{
    if (!output_.pending()) {
        output_.next().error(text);
    } else {
        std::snprintf(waiting_error_.data(), waiting_error_.size(), "%s", text);
    }
}

void RawStream::command(std::string_view text, bool ready)
{
    constexpr std::string_view claim_prefix = "PREVIEW ";
    if (text.starts_with(claim_prefix)) {
        claim(text.substr(claim_prefix.size()));
        return;
    }
    // The other commands of the data port belong to the classic protocol. A preview takes none.
    if (arbiter_.stream() != acquisition::Stream::classic || settings_command(text)) {
        return;
    }
    if (text == "STOP" && session_) {
        const acquisition::Decision decision = arbiter_.classic_stop();
        if (decision.capture == acquisition::Decision::Capture::stop) {
            capture::stop();
        } else if (decision.stream == acquisition::Decision::Stream::end) {
            stop_joined_ = true;
        }
    } else if (!session_ && !output_.pending() &&
               (text == "START" || text == "FULL" || text == "MONITOR")) {
        const auto profile = text == "FULL"      ? capture::Profile::full
                             : text == "MONITOR" ? capture::Profile::monitoring
                                                 : default_profile_();
        if (!ready) {
            output_.next().error("node starting");
            return;
        }
        // This is the start of the connection, also when it is refused: one ERROR, no automatic
        // start after it, as in older firmware.
        auto_started_ = true;
        const acquisition::Decision decision = arbiter_.classic_session(profile);
        const bool begins = decision.capture != acquisition::Decision::Capture::none ||
                            decision.stream != acquisition::Decision::Stream::none;
        if (!begins || !carry_out(decision, *port_)) {
            refused();
        }
    }
}

void RawStream::read_commands(transport::Port &port, bool ready)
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
                command(text, ready);
            }
            line_length_ = 0;
        } else if (line_length_ < line_.size()) {
            line_[line_length_++] = ch;
        } else {
            line_length_ = line_.size() + 1;
        }
    }
}

capture::Result joined_result(const capture::Snapshot &snapshot)
{
    capture::Result result{};
    result.samples = snapshot.samples;
    result.first_block_us = snapshot.first_block_us;
    result.last_block_us = snapshot.latest_block_us;
    result.fifo_overruns = snapshot.fifo_overruns;
    result.spi_errors = snapshot.spi_errors;
    result.tag_errors = snapshot.tag_errors;
    result.dropped_blocks = snapshot.dropped_blocks;
    result.ring_high_water_blocks = snapshot.ring_high_water_blocks;
    result.fifo_wakeups = snapshot.fifo_wakeups;
    return result;
}

const char *end_reason(const capture::Result &result)
{
    return result.fifo_overruns != 0    ? "FIFO overrun"
           : result.tag_errors != 0     ? "FIFO tag error"
           : result.spi_errors != 0     ? "SPI error"
           : result.dropped_blocks != 0 ? "blocks lost"
                                        : "no sensor data";
}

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

}  // namespace data_stream
