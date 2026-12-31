// A simulated capture, processing and monitor for the host tests of the data port, and a port to
// read from. The capture runs in ticks of 100 ms.
#pragma once

#include <algorithm>
#include <cassert>
#include <cstring>
#include <deque>
#include <limits>
#include <string>
#include <vector>

#include "band_values.hpp"
#include "device_identity.hpp"
#include "esp_timer.h"
#include "monitor.hpp"
#include "node_store.hpp"
#include "processing.hpp"
#include "shadow_cycle.hpp"
#include "transport.hpp"
#include "xyz_capture.hpp"

// ---- Simulated node ---------------------------------------------------------------------

namespace sim {

constexpr int64_t TICK_US = 100'000;      // the capture publishes ten times per second
constexpr uint32_t BLOCKS_PER_TICK = 42;  // about 26.7 kHz
constexpr size_t STATS_QUEUE = 8;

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
    uint32_t lost_windows = 0;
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
        window.dropped = node.lost_windows;
        // As the queue of processing.cpp: a full one drops the newest window.
        if (node.windows.size() < STATS_QUEUE) {
            node.windows.push_back(window);
        } else {
            ++node.lost_windows;
        }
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

namespace device {
const Identity &identity()
{
    static const Identity identity{{"esp-0123456789ab"}, {"0a1b2c3d"}, "test", "v6.0.2"};
    return identity;
}
}  // namespace device

// ---- Port ---------------------------------------------------------------------------------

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
