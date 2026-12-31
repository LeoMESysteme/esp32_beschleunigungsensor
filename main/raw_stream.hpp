#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>

#include "acquisition.hpp"
#include "frame_builder.hpp"
#include "monitor.hpp"
#include "transport.hpp"
#include "xyz_capture.hpp"

// The binary stream of the data port: which frame goes out next, when a classic program starts
// or joins a capture, and what happens when the port closes. It carries out the decisions of
// acquisition::Arbiter. Free of FreeRTOS, so tests/raw_stream_test.cpp runs the real code with
// a simulated capture, processing and monitor.
namespace data_stream {

// After the port opens, a classic program has this long to choose a profile.
inline constexpr int64_t profile_grace_us = 350'000;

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
    using ProfileSource = capture::Profile (*)();

    // `default_profile` is the profile of the shell mode, for a classic program that names none.
    RawStream(acquisition::Arbiter &arbiter, ProfileSource default_profile)
        : arbiter_(arbiter), default_profile_(default_profile)
    {}

    bool active() const
    {
        return session_ || output_.pending();
    }

    // One pass of the data task in a binary mode: the port, then the timers of the arbiter, then
    // the capture nobody receives and the release of a finished one. Returns true when bytes
    // went out.
    bool step(transport::Port &port, bool ready);

    // Carries out a decision of the arbiter: first the capture, then the stream on the port.
    // Returns false when a start was refused.
    bool carry_out(const acquisition::Decision &decision, transport::Port &port);

private:
    bool service(transport::Port &port, bool ready);
    void watch(bool waiting, bool progress, transport::Port &port);
    void drop_stalled(bool progress, transport::Port &port);
    bool service_connection(transport::Port &port);
    void start_on_connect(bool ready);
    void next_frame();
    bool take_band();
    void count_losses(const processing::WindowStats &window);
    frames::StreamStart stream_start(bool joined) const;
    void prepare();
    void open(capture::Profile profile, bool start_frame, bool joined);
    void close_session();
    bool settings_command(std::string_view text);
    void claim(std::string_view token);
    void refused();
    void error(const char *text);
    void command(std::string_view text, bool ready);
    void read_commands(transport::Port &port, bool ready);

    acquisition::Arbiter &arbiter_;
    ProfileSource default_profile_;
    Output output_;
    transport::Port *port_ = nullptr;
    std::array<char, 32> line_{};  // the longest command is a setting with its value
    size_t line_length_ = 0;
    std::array<char, 65> waiting_error_{};  // an ERROR for after the frame being sent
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
    uint64_t stats_next_ = 0;  // sample after the window of the last STATS frame, 0 for none
    size_t band_part_ = 0;     // 1 to 9: next channel frame of the started group
    bool auto_started_ = false;
    int64_t connected_us_ = -1;
    int64_t stalled_since_us_ = -1;  // see drop_stalled()
};

// The final STATUS for a program that joined a running capture and sent STOP: the totals of the
// capture since its start, from one snapshot, so samples, block times and FIFO wake-ups fit
// together and the sample rate can be checked. The capture goes on.
capture::Result joined_result(const capture::Snapshot &snapshot);

// Why a capture ended without a stop.
const char *end_reason(const capture::Result &result);

// Empties the queues of a capture that no stream receives.
void drain();

}  // namespace data_stream
