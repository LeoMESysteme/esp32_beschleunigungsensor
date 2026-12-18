// The versioned start of a stream, as main/frame_builder.cpp writes it. Older parsers read it as
// a STATUS frame that is not final and skip it (tests/test_capture_xyz.py and
// tests/test_xyz_live_events.mjs).
#include <cassert>
#include <cstdio>

#include "frame_builder.hpp"

// INFO, which this test does not build, reads these.
namespace capture {
Snapshot snapshot()
{
    return {};
}
int8_t frequency_trim()
{
    return 0;
}
}  // namespace capture
namespace processing {
float m_s2_per_count()
{
    return 0;
}
}  // namespace processing

namespace {

uint64_t big_endian(const uint8_t *bytes, size_t count)
{
    uint64_t value = 0;
    for (size_t i = 0; i < count; ++i) {
        value = value << 8 | bytes[i];
    }
    return value;
}

void the_start_is_a_status_frame_older_parsers_skip()
{
    static frames::Builder builder;  // static: the frame buffer is large
    builder.begin_session(7);
    frames::StreamStart start{};
    start.owner = 2;
    start.joined = true;
    start.device = {0x01, 0x23, 0x45, 0x67, 0x89, 0xab};
    start.boot_id = 0x0a1b2c3d;
    start.epoch = 3;
    start.window_index = 120000;
    start.samples = 320004;
    builder.stream_start(start);
    assert(!builder.final());

    const uint8_t *frame = builder.data();
    const size_t body_bytes = 48;
    const size_t length = frames::header_bytes + body_bytes;
    assert(builder.size() == frames::envelope_bytes + length);
    assert(frame[0] == 0xAA && frame[1] == uint8_t(frames::Type::status));
    assert(big_endian(frame + 2, 2) == length);
    // The common header carries the window index like every STATUS frame.
    const uint8_t *body = frame + 4 + frames::header_bytes;
    assert(body[0] == 32 && body[1] == 1 && body[2] == 2 && body[3] == 1);
    assert(big_endian(body + 4, 6) == 0x0123456789ab);
    assert(big_endian(body + 10, 4) == 0x0a1b2c3d);
    assert(big_endian(body + 14, 4) == 3);
    assert(big_endian(body + 18, 8) == 120000);
    assert(big_endian(body + 26, 8) == 320004);
    for (size_t i = 34; i < body_bytes; ++i) {
        assert(body[i] == 0);
    }
    const uint16_t crc = frames::crc16(frame + 1, 3 + length);
    assert(big_endian(frame + 4 + length, 2) == crc);
    assert(frame[builder.size() - 1] == 0x85);
}

}  // namespace

int main()
{
    the_start_is_a_status_frame_older_parsers_skip();
    std::puts("stream start tests passed");
    return 0;
}
