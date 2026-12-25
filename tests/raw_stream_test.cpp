// Host test of the data port stream: the real data_stream::RawStream (main/raw_stream.cpp) and
// the real acquisition::Arbiter with a simulated capture, processing and monitor. The test steps
// the data task in 1 ms and reads the frames that reach a simulated port.
#include "raw_stream.hpp"

#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <deque>
#include <limits>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "device_identity.hpp"
#include "esp_timer.h"
#include "node_store.hpp"
#include "processing.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"
#include "shadow_cycle.hpp"

// ---- Simulated node ---------------------------------------------------------------------

namespace sim {

constexpr int64_t TICK_US = 100'000;      // the capture publishes ten times per second
constexpr uint32_t BLOCKS_PER_TICK = 42;  // about 26.7 kHz

struct Node {
    capture::State state = capture::State::idle;
    capture::Profile profile = capture::Profile::full;
    capture::Result result{};
    uint64_t samples = 0;
    uint64_t first_us = 0;
    uint64_t last_us = 0;
    uint32_t wakeups = 0;
    bool stop_requested = false;
    int starts = 0;
    int stops = 0;
    int releases = 0;
    uint32_t ring = 0;     // full profile: blocks waiting for the data task
    uint32_t dropped = 0;  // blocks that found the ring full
    int ticks = 0;
    bool ready = true;
    capture::Profile mode = capture::Profile::monitoring;
    std::deque<processing::WindowStats> windows;
    processing::WindowStats latest{};
    bool has_window = false;
    uint32_t window_count = 0;
    std::deque<monitor::Event> events;
    monitor::Status status{};
    capture::Block block{};
};
Node node;

capture::Profile mode()
{
    return node.mode;
}

// What the capture task, processing and monitor do in one tick.
void tick()
{
    if (node.state == capture::State::starting) {
        node.state = capture::State::recording;
        node.ticks = 0;
    }
    if (node.state != capture::State::recording) {
        return;
    }
    const auto now = static_cast<uint64_t>(host_time_us);
    if (node.stop_requested) {
        node.result = {};
        node.result.samples = node.samples;
        node.result.first_block_us = node.first_us;
        node.result.last_block_us = node.last_us;
        node.result.fifo_wakeups = node.wakeups;
        node.state = capture::State::finished;
        return;
    }
    node.samples += BLOCKS_PER_TICK * capture::samples_per_block;
    node.first_us = node.first_us == 0 ? now : node.first_us;
    node.last_us = now;
    ++node.wakeups;
    if (node.profile == capture::Profile::full) {
        const uint32_t blocks = node.ring + BLOCKS_PER_TICK;
        node.dropped += blocks > capture::ring_blocks ? blocks - capture::ring_blocks : 0;
        node.ring = std::min<uint32_t>(blocks, capture::ring_blocks);
    }
    if (++node.ticks % 10 == 0) {
        processing::WindowStats window{};
        window.first_index = (node.ticks / 10 - 1) * uint64_t{processing::window_samples};
        window.done_us = now;
        node.windows.push_back(window);
        node.latest = window;
        node.has_window = true;
        ++node.window_count;
        node.status.window_count = node.window_count;
        node.status.window_first = window.first_index;
        node.status.window_done_us = now;
    }
}

}  // namespace sim

namespace shadow {
cycle::Result waiting;
bool has_result = false;
bool taken = false;

cycle::Result *take()
{
    assert(!taken);
    taken = has_result;
    return has_result ? &waiting : nullptr;
}
void release()
{
    assert(taken);
    taken = has_result = false;
}
void discard()
{
    if (take() != nullptr) {
        release();
    }
}
}  // namespace shadow

namespace capture {
Snapshot snapshot()
{
    Snapshot snapshot{};
    snapshot.sensor_id = 0x7B;
    snapshot.range_g = 2;
    snapshot.profile = sim::node.profile;
    snapshot.samples = sim::node.samples;
    snapshot.first_block_us = sim::node.first_us;
    snapshot.latest_block_us = sim::node.last_us;
    snapshot.fifo_wakeups = sim::node.wakeups;
    return snapshot;
}
int8_t frequency_trim()
{
    return 0;
}
State state()
{
    return sim::node.state;
}
bool start(Profile profile)
{
    if (sim::node.state != State::idle) {
        return false;
    }
    sim::node.state = State::starting;
    sim::node.profile = profile;
    sim::node.samples = sim::node.first_us = sim::node.last_us = 0;
    sim::node.wakeups = 0;
    sim::node.stop_requested = false;
    sim::node.ring = 0;
    sim::node.dropped = 0;
    ++sim::node.starts;
    return true;
}
void stop()
{
    if (session_active(sim::node.state) && !sim::node.stop_requested) {
        sim::node.stop_requested = true;
        ++sim::node.stops;
    }
}
const Block *front()
{
    return sim::node.ring != 0 ? &sim::node.block : nullptr;
}
uint64_t front_us()
{
    return sim::node.last_us;
}
void pop()
{
    --sim::node.ring;
}
const Result &result()
{
    return sim::node.result;
}
void release_session()
{
    sim::node.state = State::idle;
    ++sim::node.releases;
}
}  // namespace capture

namespace processing {
const WindowStats *front()
{
    return sim::node.windows.empty() ? nullptr : &sim::node.windows.front();
}
void pop()
{
    sim::node.windows.pop_front();
}
bool latest(WindowStats &out)
{
    out = sim::node.latest;
    return sim::node.has_window;
}
const Spectrum *spectrum_front()
{
    return nullptr;
}
void spectrum_pop() {}
Config active_config()
{
    return {1, 0};
}
float m_s2_per_count()
{
    return 0.061e-3F * 9.80665F;
}
namespace bands {
const Values *front()
{
    return nullptr;
}
void pop() {}
}  // namespace bands
}  // namespace processing

namespace monitor {
void consumer_reset()
{
    sim::node.events.clear();
}
uint32_t window_count()
{
    return sim::node.window_count;
}
Status status()
{
    return sim::node.status;
}
const Event *event_front()
{
    return sim::node.events.empty() ? nullptr : &sim::node.events.front();
}
void event_pop()
{
    sim::node.events.pop_front();
}
bool raw_next(RawChunk &)
{
    return false;
}
uint32_t dropped_frames()
{
    return 0;
}
int resets;
void request_baseline_reset()
{
    ++resets;
}
}  // namespace monitor

namespace node_store {
int resets_at_wake = -1;  // what the store task finds when it is woken
void request_save()
{
    resets_at_wake = monitor::resets;
}
}  // namespace node_store

namespace setup {
Problem change(const Proposal &proposal)
{
    return {Error::out_of_range, proposal.changes[0].key};
}
const char *name(Error)
{
    return "outOfRange";
}
}  // namespace setup

namespace setting_commands {
// Only "K <value>": a setting the node refuses.
Data data_port(std::string_view line, setup::Change &change)
{
    if (!line.starts_with("K ")) {
        return Data::other;
    }
    change.key = "monitor.k";
    return Data::change;
}
}  // namespace setting_commands

namespace device {
const Identity &identity()
{
    static const Identity identity{{"esp-0123456789ab"}, {"0a1b2c3d"}, "test", "v6.0.2"};
    return identity;
}
}  // namespace device

// ---- Port and frames ----------------------------------------------------------------------

namespace {

using acquisition::Owner;
using capture::Profile;

class FakePort final : public transport::Port {
public:
    bool open = false;
    size_t room = std::numeric_limits<size_t>::max();  // bytes the host still takes
    std::string input;
    std::vector<uint8_t> output;

    bool connected() override
    {
        return open;
    }
    size_t write(const uint8_t *data, size_t size) override
    {
        const size_t count = std::min(size, room);
        output.insert(output.end(), data, data + count);
        if (room != std::numeric_limits<size_t>::max()) {
            room -= count;
        }
        return count;
    }
    size_t read(uint8_t *data, size_t capacity) override
    {
        const size_t count = std::min(capacity, input.size());
        std::memcpy(data, input.data(), count);
        input.erase(0, count);
        return count;
    }
    void clear_input() override
    {
        input.clear();
    }
    void clear_output() override
    {
        ++clears;
    }
    int clears = 0;
};

uint64_t big_endian(const uint8_t *bytes, size_t count)
{
    uint64_t value = 0;
    for (size_t i = 0; i < count; ++i) {
        value = value << 8 | bytes[i];
    }
    return value;
}

struct Frame {
    frames::Type type;
    uint32_t sequence;
    uint64_t index;
    uint64_t timestamp_us;
    std::vector<uint8_t> body;

    uint8_t flags() const
    {
        return type == frames::Type::status ? body.at(0) : 0;
    }
    uint64_t field(size_t offset, size_t count) const
    {
        return big_endian(body.data() + offset, count);
    }
    std::string text() const
    {
        return {body.begin(), body.end()};
    }
};

std::vector<Frame> parse(const std::vector<uint8_t> &bytes)
{
    std::vector<Frame> result;
    for (size_t at = 0; at < bytes.size();) {
        assert(bytes.size() - at >= frames::envelope_bytes + frames::header_bytes);
        assert(bytes[at] == frames::prefix);
        const size_t length = big_endian(&bytes[at + 2], 2);
        const size_t end = at + 4 + length + 3;
        assert(end <= bytes.size() && bytes[end - 1] == frames::suffix);
        assert(big_endian(&bytes[end - 3], 2) == frames::crc16(&bytes[at + 1], length + 3));
        const uint8_t *header = &bytes[at + 4];
        result.push_back({static_cast<frames::Type>(bytes[at + 1]),
                          static_cast<uint32_t>(big_endian(header + 4, 4)),
                          big_endian(header + 8, 8),
                          big_endian(header + 16, 8),
                          {header + frames::header_bytes, &bytes[end - 3]}});
        at = end;
    }
    return result;
}

constexpr uint8_t FINAL = 1, BAND_HEADER = 4, BAND_CHANNEL = 8, STREAM_START = 32;
constexpr int64_t STEP_US = 1000;  // one pass of the data task

struct Bench {
    acquisition::Arbiter arbiter;
    data_stream::RawStream stream{arbiter, sim::mode};
    FakePort port;

    // The data task loop in 1 ms steps, the capture in 100 ms ticks.
    void run(int64_t duration_us)
    {
        for (const int64_t end = host_time_us + duration_us; host_time_us < end;) {
            host_time_us += 1000;
            if (host_time_us % sim::TICK_US == 0) {
                sim::tick();
            }
            for (int i = 0; i < 64 && stream.step(port, sim::node.ready); ++i) {
            }
            bool tried = false;
            stream.carry_out(arbiter.restart({}, host_time_us, tried), port);
        }
    }

    void send(const char *line)
    {
        port.input += line;
        port.input += '\n';
    }

    acquisition::Reply autonomous(bool on)
    {
        acquisition::Decision decision;
        acquisition::Conditions now;
        now.mode_profile = sim::node.mode;
        const acquisition::Reply reply =
            on ? arbiter.autonomous_start(now, decision) : arbiter.autonomous_stop(decision);
        stream.carry_out(decision, port);
        return reply;
    }

    // Reserves a preview, as the data task does for preview.start.
    std::string preview_start(const char *id, std::optional<Profile> wish = std::nullopt)
    {
        acquisition::Decision decision;
        acquisition::Conditions now;
        now.mode_profile = sim::node.mode;
        const acquisition::Reply reply =
            arbiter.preview_start(id, wish, now, host_time_us, "1a2b3c4d", decision);
        assert(reply.result == acquisition::Result::ok);
        stream.carry_out(decision, port);
        return reply.token.data();
    }

    std::vector<Frame> frames() const
    {
        return parse(port.output);
    }
};

std::unique_ptr<Bench> fresh()
{
    sim::node = {};
    host_time_us = 1'000'000'000;  // a whole number of ticks
    return std::make_unique<Bench>();
}

size_t count(const std::vector<Frame> &frames, frames::Type type, uint8_t flags = 0)
{
    return std::count_if(frames.begin(), frames.end(), [&](const Frame &frame) {
        return frame.type == type && (flags == 0 || frame.flags() == flags);
    });
}

// Frames are numbered from 0 without a gap; a band header is followed by its nine channels and
// follows the STATS frame of its window.
void check_order(const std::vector<Frame> &frames)
{
    uint64_t stats_index = UINT64_MAX;
    for (size_t i = 0; i < frames.size(); ++i) {
        assert(frames[i].sequence == i);
        if (frames[i].type == frames::Type::stats) {
            stats_index = frames[i].index;
        }
        if (frames[i].flags() == BAND_HEADER) {
            assert(frames[i].index == stats_index);
            for (size_t channel = 1; channel <= monitor::channels; ++channel) {
                assert(i + channel < frames.size());
                assert(frames[i + channel].flags() == BAND_CHANNEL);
            }
        }
    }
}

// ---- Classic programs ---------------------------------------------------------------------

void a_ready_change_mid_iteration_cannot_start_a_classic_capture()
{
    auto bench = fresh();
    bench->port.open = true;
    sim::node.ready = false;
    bench->run(400'000);
    sim::node.ready = true;
    // Present a classic command in an iteration that took its readiness snapshot before restore.
    bench->send("FULL");
    bench->stream.step(bench->port, false);
    assert(bench->arbiter.snapshot().owner == acquisition::Owner::none);
    assert(sim::node.state == capture::State::idle);

    bench->stream.carry_out(bench->arbiter.after_restore({}, true), bench->port);
    assert(bench->arbiter.snapshot().owner == acquisition::Owner::autonomous);
    assert(bench->arbiter.snapshot().profile == capture::Profile::monitoring);
}

void a_classic_program_gets_the_frames_of_older_firmware()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(300'000);
    assert(bench->port.output.empty() && sim::node.starts == 0);  // time to choose a profile
    bench->run(100'000);
    assert(sim::node.starts == 1 && sim::node.profile == Profile::monitoring);
    bench->run(2'500'000);
    std::vector<Frame> frames = bench->frames();
    assert(frames.at(0).type == frames::Type::info && frames.at(1).type == frames::Type::stats);
    assert(frames.at(1).index == 0);
    assert(count(frames, frames::Type::status, STREAM_START) == 0);
    assert(count(frames, frames::Type::stats) == 2);
    check_order(frames);
    // STOP ends the capture with its final STATUS, then the capture is released.
    bench->send("STOP");
    bench->run(300'000);
    frames = bench->frames();
    const Frame &final = frames.back();
    assert(final.flags() == FINAL && final.index == sim::node.result.samples);
    assert(sim::node.stops == 1 && sim::node.releases == 1);
    assert(sim::node.state == capture::State::idle);
    assert(bench->arbiter.snapshot().owner == Owner::none);
    check_order(frames);
    // No second start on the same connection without a command.
    const size_t bytes = bench->port.output.size();
    bench->run(1'000'000);
    assert(bench->port.output.size() == bytes && sim::node.starts == 1);
}

void closing_the_port_stops_and_releases_the_own_capture()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(2'000'000);
    const size_t bytes = bench->port.output.size();
    bench->port.open = false;
    bench->run(300'000);
    assert(sim::node.stops == 1 && sim::node.releases == 1);
    assert(sim::node.state == capture::State::idle && bench->port.output.size() == bytes);
    assert(bench->arbiter.snapshot().owner == Owner::none && !bench->stream.active());
}

void the_capture_is_released_only_after_the_final_status()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(2'000'000);
    bench->port.room = 0;  // the program stops reading
    bench->send("STOP");
    bench->run(500'000);
    assert(sim::node.state == capture::State::finished && sim::node.releases == 0);
    assert(bench->stream.active());
    bench->port.room = std::numeric_limits<size_t>::max();
    bench->run(100'000);
    const std::vector<Frame> frames = bench->frames();
    assert(frames.back().flags() == FINAL && sim::node.releases == 1);
    check_order(frames);
}

void a_refused_setting_answers_with_an_error_frame()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(1'500'000);
    bench->send("K 0");
    bench->run(100'000);
    const std::vector<Frame> frames = bench->frames();
    assert(count(frames, frames::Type::error) == 1);
    const auto error = std::find_if(frames.begin(), frames.end(), [](const Frame &frame) {
        return frame.type == frames::Type::error;
    });
    assert(error->text() == "error setting out of range: outOfRange monitor.k");
    assert(sim::node.state == capture::State::recording);  // the session goes on
    check_order(frames);
}

void an_unavailable_sensor_gives_one_error()
{
    auto bench = fresh();
    sim::node.state = capture::State::unavailable;
    bench->port.open = true;
    bench->run(2'000'000);
    const std::vector<Frame> frames = bench->frames();
    assert(frames.size() == 1 && frames[0].type == frames::Type::error);
    assert(frames[0].text() == "sensor unavailable");
}

// A refused START, FULL or MONITOR counts as the start of this connection, as in older firmware:
// no second ERROR from the automatic start 350 ms later.
void a_refused_start_is_not_repeated_by_the_automatic_start()
{
    for (const char *command : {"START", "FULL", "MONITOR"}) {
        auto bench = fresh();
        sim::node.state = capture::State::unavailable;
        bench->port.open = true;
        bench->send(command);
        bench->run(2'000'000);
        const std::vector<Frame> frames = bench->frames();
        assert(frames.size() == 1 && frames[0].text() == "sensor unavailable");
        assert(bench->arbiter.snapshot().owner == Owner::none);
    }
    // While an earlier capture still ends, START is refused once, then nothing starts by itself.
    auto bench = fresh();
    bench->port.open = true;
    bench->run(1'500'000);
    bench->port.room = 0;
    bench->send("STOP");
    bench->run(300'000);
    bench->send("START");  // read, but the final STATUS still waits
    bench->run(STEP_US);
    bench->port.room = std::numeric_limits<size_t>::max();
    bench->run(1'000'000);
    assert(sim::node.starts == 1);
}

// ---- Autonomous capture -------------------------------------------------------------------

std::unique_ptr<Bench> autonomous()
{
    auto bench = fresh();
    assert(bench->autonomous(true).result == acquisition::Result::ok);
    bench->run(5'000'000);
    // Nobody on the port: the queues are emptied, nothing is sent.
    assert(sim::node.windows.empty() && bench->port.output.empty());
    return bench;
}

void a_classic_program_joins_the_autonomous_capture_and_stops_only_its_stream()
{
    auto bench = autonomous();
    const uint64_t before = sim::node.samples;
    bench->port.open = true;
    bench->run(400'000);
    bench->run(2'000'000);
    std::vector<Frame> frames = bench->frames();
    assert(frames.at(0).type == frames::Type::info);
    const Frame &start = frames.at(1);
    assert(start.flags() == STREAM_START);
    assert(start.body[2] == 2 && start.body[3] == 1);  // owner autonomous, joined
    assert(start.field(10, 4) == 0x0a1b2c3d && start.field(14, 4) == 1);  // boot, epoch
    const uint64_t next_window = start.field(18, 8);
    assert(next_window == start.index && next_window % processing::window_samples == 0);
    assert(start.field(26, 8) >= before);
    assert(frames.at(2).type == frames::Type::stats && frames.at(2).index == next_window);
    check_order(frames);
    // STOP: a final STATUS for the program, the capture goes on. It carries the counters of the
    // capture so far, consistent with each other, so capture_xyz.py can check the rate.
    bench->send("STOP");
    bench->run(STEP_US);
    frames = bench->frames();
    const Frame &final = frames.back();
    assert(final.flags() == FINAL && final.index == sim::node.samples);
    assert(final.field(1, 8) == sim::node.first_us && final.field(1, 8) != 0);  // first block
    assert(final.field(9, 8) == sim::node.last_us && final.field(9, 8) > final.field(1, 8));
    assert(final.field(37, 4) == sim::node.wakeups && sim::node.wakeups != 0);  // FIFO wake-ups
    assert(sim::node.state == capture::State::recording && sim::node.stops == 0);
    assert(bench->arbiter.snapshot().owner == Owner::autonomous);
    check_order(frames);
    const size_t bytes = bench->port.output.size();
    bench->run(2'000'000);
    assert(bench->port.output.size() == bytes);
}

void closing_a_joined_port_leaves_the_capture_running()
{
    auto bench = autonomous();
    bench->port.open = true;
    bench->run(1'500'000);
    assert(bench->stream.active());
    bench->port.open = false;
    bench->run(1'000'000);
    assert(sim::node.state == capture::State::recording && sim::node.stops == 0);
    assert(!bench->stream.active() && sim::node.windows.empty());
    assert(bench->port.clears == 1);  // no rest of a frame for the next program
    // Stopping the detection then ends the capture.
    assert(bench->autonomous(false).result == acquisition::Result::ok);
    bench->run(300'000);
    assert(sim::node.stops == 1 && sim::node.state == capture::State::idle);
    assert(bench->arbiter.snapshot().owner == Owner::none);
}

// The ERROR waits for the frame that is being sent.
void a_refused_setting_on_a_busy_port_answers_later()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(1'500'000);
    bench->port.room = 10;  // the host stops in the middle of a frame
    bench->run(1'000'000);
    bench->send("K 0");
    bench->run(100'000);
    bench->port.room = std::numeric_limits<size_t>::max();
    bench->run(100'000);
    const std::vector<Frame> frames = bench->frames();
    assert(count(frames, frames::Type::error) == 1);
    check_order(frames);
}

// A sensor FIFO overrun ends the capture. The node reports why and measures again by itself.
void the_detection_measures_again_after_an_overrun()
{
    auto bench = autonomous();
    bench->run(2'000'000);
    sim::node.result = {};
    sim::node.result.fifo_overruns = 1;
    sim::node.state = capture::State::finished;
    bench->run(500'000);
    assert(sim::node.state == capture::State::idle && bench->arbiter.restarting());
    assert(std::string(bench->arbiter.snapshot().last_error) == "FIFO overrun");
    bench->run(1'000'000);
    assert(sim::node.state == capture::State::recording && sim::node.starts == 2);
    assert(bench->arbiter.snapshot().owner == Owner::autonomous);
}

// A program that hangs with the port open must not keep the detection from starting again.
void a_stalled_program_does_not_hold_up_the_new_start()
{
    auto bench = autonomous();
    bench->port.open = true;
    bench->run(1'500'000);
    bench->port.room = 0;
    bench->run(1'000'000);
    sim::node.result = {};
    sim::node.result.fifo_overruns = 1;
    sim::node.state = capture::State::finished;
    bench->run(4'000'000);
    assert(sim::node.starts == 1);  // it may still take its final STATUS
    bench->run(4'000'000);
    assert(sim::node.starts == 2 && sim::node.state == capture::State::recording);
    assert(bench->arbiter.snapshot().owner == Owner::autonomous);

    // The same with a capture that the program started itself during the wait.
    bench = autonomous();
    sim::node.result = {};
    sim::node.result.fifo_overruns = 1;
    sim::node.state = capture::State::finished;
    bench->port.open = true;
    bench->run(10'000);
    bench->send("FULL");
    bench->run(500'000);
    assert(bench->arbiter.snapshot().owner == Owner::classic && bench->arbiter.restarting());
    bench->port.room = 0;
    bench->run(500'000);
    sim::node.state = capture::State::finished;
    bench->run(8'000'000);
    assert(sim::node.starts == 3 && bench->arbiter.snapshot().owner == Owner::autonomous);
}

// The ERROR that waits belongs to this connection. The next program begins with its INFO.
void a_waiting_error_ends_with_its_connection()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(1'500'000);
    bench->port.room = 10;
    bench->run(1'000'000);
    bench->send("K 0");
    bench->run(100'000);
    bench->port.open = false;
    bench->run(500'000);
    bench->port.output.clear();
    bench->port.room = std::numeric_limits<size_t>::max();
    bench->port.open = true;
    bench->run(1'500'000);
    const std::vector<Frame> frames = bench->frames();
    assert(frames.at(0).type == frames::Type::info && count(frames, frames::Type::error) == 0);
}

// ---- Preview ------------------------------------------------------------------------------

// The setup page reserves the preview, opens the port and claims it at once. pyserial on Windows
// raises DTR before it empties its receive buffer (F4 defect D2), so nothing may be sent on the
// open port alone. The claim line comes after the host opened the port, so the preview sends
// from the claim on.
void a_claimed_preview_begins_on_its_claim()
{
    auto bench = fresh();
    const std::string token = bench->preview_start("p1");
    bench->port.open = true;
    bench->run(300'000);
    assert(bench->port.output.empty() && sim::node.starts == 0);  // nothing without a claim
    bench->send(("PREVIEW " + token).c_str());
    const int64_t claimed = host_time_us;
    bench->run(STEP_US);
    assert(sim::node.starts == 1);  // the capture starts at once, and so does the stream
    bench->run(1'500'000);
    const std::vector<Frame> frames = bench->frames();
    const Frame &info = frames.at(0);
    assert(info.type == frames::Type::info && info.sequence == 0);
    assert(int64_t(info.timestamp_us) > claimed);
    assert(frames.at(1).flags() == STREAM_START);
    assert(frames.at(1).body[2] == 3 && frames.at(1).body[3] == 0);  // own preview capture
    assert(count(frames, frames::Type::stats) >= 1);
    check_order(frames);
    assert(bench->arbiter.snapshot().preview == acquisition::Phase::streaming);
    // The port of a preview takes no classic command.
    bench->send("STOP");
    bench->run(200'000);
    assert(sim::node.stops == 0 && sim::node.state == capture::State::recording);
}

void during_a_reservation_another_program_is_a_classic_program()
{
    auto bench = fresh();
    const std::string token = bench->preview_start("p1");
    bench->port.open = true;
    bench->send("PREVIEW 00000000");  // a wrong token is ignored like any unknown line
    bench->run(1'500'000);
    std::vector<Frame> frames = bench->frames();
    assert(frames.at(0).type == frames::Type::info && frames.at(1).type == frames::Type::stats);
    assert(count(frames, frames::Type::status, STREAM_START) == 0);
    assert(bench->arbiter.snapshot().owner == Owner::classic);
    // The right token cannot take a running classic session either.
    bench->send(("PREVIEW " + token).c_str());
    bench->run(1'000'000);
    frames = bench->frames();
    assert(count(frames, frames::Type::status, STREAM_START) == 0);
    assert(bench->arbiter.snapshot().owner == Owner::classic);
    assert(bench->arbiter.snapshot().preview == acquisition::Phase::reserved);
    check_order(frames);
}

void a_preview_of_the_autonomous_capture_begins_on_its_claim()
{
    auto bench = autonomous();
    const std::string token = bench->preview_start("p1");
    bench->port.open = true;
    bench->run(100'000);
    assert(bench->port.output.empty());  // nothing without a claim
    bench->send(("PREVIEW " + token).c_str());
    const int64_t claimed = host_time_us;
    bench->run(1'500'000);
    const std::vector<Frame> frames = bench->frames();
    assert(frames.at(0).type == frames::Type::info);
    assert(int64_t(frames.at(0).timestamp_us) <= claimed + STEP_US);
    assert(frames.at(1).flags() == STREAM_START);
    assert(frames.at(1).body[2] == 2 && frames.at(1).body[3] == 1);  // autonomous, joined
    check_order(frames);
    // Closing the port leaves the capture running.
    bench->port.open = false;
    bench->run(500'000);
    assert(sim::node.state == capture::State::recording && sim::node.stops == 0);
    assert(bench->arbiter.snapshot().preview == acquisition::Phase::none);
}

// F4 defect D3: a full-rate preview from idle. Its capture starts on the claim, and the ring
// is limited, so its frames must flow from the start of the capture on.
void a_full_preview_from_idle_loses_no_block()
{
    auto bench = fresh();
    const std::string token = bench->preview_start("f1", Profile::full);
    bench->run(60'000);  // the port opens between two capture ticks
    bench->port.open = true;
    bench->run(5'000);
    bench->send(("PREVIEW " + token).c_str());
    bench->run(3'000'000);
    const std::vector<Frame> frames = bench->frames();
    // The first frame leaves before the capture published its first block.
    assert(frames.at(0).type == frames::Type::info);
    assert(sim::node.first_us != 0 && frames.at(0).timestamp_us <= sim::node.first_us);
    assert(frames.at(1).flags() == STREAM_START);
    assert(sim::node.dropped == 0);
    // Every block arrives once, in order, from index 0.
    uint64_t index = 0;
    for (const Frame &frame : frames) {
        if (frame.type == frames::Type::raw) {
            assert(frame.index == index);
            index += capture::samples_per_block;
        }
    }
    assert(index + uint64_t{sim::node.ring} * capture::samples_per_block == sim::node.samples);
    assert(sim::node.samples >= 25'000 * 2);
    check_order(frames);
    assert(sim::node.state == capture::State::recording);
    assert(bench->arbiter.snapshot().preview == acquisition::Phase::streaming);
}

// A receiver that takes nothing for a while, for example a Wi-Fi link without a connection.
// Returns the frames of the stall and of the time after it.
std::vector<Frame> full_capture_with_a_stall(int64_t stall_us)
{
    auto bench = fresh();
    sim::node.mode = Profile::full;
    bench->port.open = true;
    bench->run(2'000'000);
    bench->port.room = 100;  // the stall cuts a frame
    bench->run(stall_us);
    bench->port.room = std::numeric_limits<size_t>::max();
    bench->run(2'000'000);
    return bench->frames();
}

void a_long_stall_loses_no_block()
{
    // Below capture::ring_duration_us. The TCP port closes a connection earlier, see
    // SEND_DEADLINE_US in tcp_port.cpp.
    const std::vector<Frame> frames = full_capture_with_a_stall(4'500'000);
    assert(sim::node.dropped == 0 && sim::node.state == capture::State::recording);
    uint64_t index = 0;
    for (const Frame &frame : frames) {
        if (frame.type == frames::Type::raw) {
            assert(frame.index == index);
            index += capture::samples_per_block;
        }
    }
    assert(index + uint64_t{sim::node.ring} * capture::samples_per_block == sim::node.samples);
    check_order(frames);

    // The simulated ring is the one of the firmware: a longer stall does overflow it.
    full_capture_with_a_stall(capture::ring_duration_us + 300'000);
    assert(sim::node.dropped > 0);
}

void a_preview_that_cannot_start_says_so_once()
{
    auto bench = fresh();
    const std::string token = bench->preview_start("p1");
    sim::node.state = capture::State::unavailable;  // the sensor failed after the reservation
    bench->port.open = true;
    bench->send(("PREVIEW " + token).c_str());
    bench->run(2'000'000);
    const std::vector<Frame> frames = bench->frames();
    assert(frames.size() == 1 && frames[0].text() == "sensor unavailable");
    assert(bench->arbiter.snapshot().preview == acquisition::Phase::none);
}

void a_reset_wakes_the_store_task_to_erase_the_saved_band()
{
    auto bench = fresh();
    bench->port.open = true;
    bench->run(1'000'000);
    monitor::resets = 0;
    node_store::resets_at_wake = -1;
    bench->send("RESET");
    bench->run(100'000);
    assert(monitor::resets == 1 && node_store::resets_at_wake == 1);
}

}  // namespace

// The bearing diagnosis in the background hands over one result at a time.
void a_cycle_result_goes_out_once_with_the_numbers_of_the_session()
{
    auto bench = fresh();
    shadow::waiting = {};
    shadow::has_result = true;  // left from an earlier session: nobody gets it
    bench->port.open = true;
    bench->run(1'600'000);
    assert(!shadow::has_result && count(bench->frames(), frames::Type::cycle) == 0);
    shadow::waiting.kind = cycle::Kind::shadow;
    shadow::waiting.first_index = 4711;
    shadow::has_result = true;
    bench->run(1'000'000);
    const std::vector<Frame> frames = bench->frames();
    assert(!shadow::has_result && !shadow::taken);
    assert(count(frames, frames::Type::cycle) == 1);
    check_order(frames);
    const auto cycle = std::find_if(frames.begin(), frames.end(), [](const Frame &frame) {
        return frame.type == frames::Type::cycle;
    });
    assert(cycle->index == 4711 && cycle->body.at(0) == 1 && cycle->body.at(1) == 1);
}

int main()
{
    a_reset_wakes_the_store_task_to_erase_the_saved_band();
    a_cycle_result_goes_out_once_with_the_numbers_of_the_session();
    a_ready_change_mid_iteration_cannot_start_a_classic_capture();
    a_classic_program_gets_the_frames_of_older_firmware();
    closing_the_port_stops_and_releases_the_own_capture();
    the_capture_is_released_only_after_the_final_status();
    a_refused_setting_answers_with_an_error_frame();
    an_unavailable_sensor_gives_one_error();
    a_refused_start_is_not_repeated_by_the_automatic_start();
    a_classic_program_joins_the_autonomous_capture_and_stops_only_its_stream();
    closing_a_joined_port_leaves_the_capture_running();
    a_refused_setting_on_a_busy_port_answers_later();
    the_detection_measures_again_after_an_overrun();
    a_stalled_program_does_not_hold_up_the_new_start();
    a_waiting_error_ends_with_its_connection();
    a_claimed_preview_begins_on_its_claim();
    during_a_reservation_another_program_is_a_classic_program();
    a_preview_of_the_autonomous_capture_begins_on_its_claim();
    a_full_preview_from_idle_loses_no_block();
    a_long_stall_loses_no_block();
    a_preview_that_cannot_start_says_so_once();
    std::puts("raw stream tests passed");
    return 0;
}
