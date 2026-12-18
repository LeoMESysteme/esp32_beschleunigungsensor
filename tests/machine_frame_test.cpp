// Host test of the shell's machine mode: frames for requests longer than a shell line.
#include "machine_frame.hpp"

#include <array>
#include <cassert>
#include <cstdio>
#include <string>
#include <string_view>

using shell::Frame;

namespace {

std::array<char, 64> buffer;

std::string header(std::string_view request, int length = -1)
{
    char text[64];
    std::snprintf(text, sizeof(text), "setup frame %d %08x",
                  length < 0 ? static_cast<int>(request.size()) : length,
                  static_cast<unsigned>(settings_slots::crc32(
                      {reinterpret_cast<const uint8_t *>(request.data()), request.size()})));
    return text;
}

// Feeds the bytes and returns the result after the last one.
Frame::Result feed(Frame &frame, std::string_view bytes)
{
    Frame::Result result = Frame::Result::more;
    for (const char ch : bytes) {
        assert(frame.active() && result == Frame::Result::more);
        result = frame.take(static_cast<uint8_t>(ch));
    }
    return result;
}

void a_complete_frame_is_read()
{
    const std::string request = R"({"op":"read","requestId":"q1"}
)";
    Frame frame(buffer);
    assert(frame.begin(header(request)));
    assert(feed(frame, request) == Frame::Result::complete);
    assert(!frame.active() && frame.payload() == request);
    // Upper-case hex and more spaces are fine.
    std::string upper = header(request);
    for (char &ch : upper) {
        ch = ch >= 'a' && ch <= 'f' ? static_cast<char>(ch - 32) : ch;
    }
    assert(frame.begin("  setup   frame\t" + upper.substr(12) + "  "));
    assert(feed(frame, request) == Frame::Result::complete);
}

void other_lines_are_no_frames()
{
    Frame frame(buffer);
    for (const char *line :
         {"", "setup", "setup frame", "setup frame 10", "setup frame 10 1234567",
          "setup frame 10 123456789", "setup frame 10 1234567g", "setup frame 0 00000000",
          "setup frame -1 00000000", "setup frame 1000000 00000000", "setup frame 1e3 00000000",
          "setup frame 10 00000000 x", "setup frames 10 00000000", "setupframe 10 00000000",
          "setup describe", R"(setup {"op":"read","requestId":"a"})", "frame 10 00000000",
          "status"}) {
        assert(!frame.begin(line));
        assert(!frame.active());
    }
}

void a_damaged_frame_is_dropped()
{
    const std::string request = R"({"op":"read","requestId":"q1"})";
    Frame frame(buffer);
    std::string damaged = request;
    damaged[5] = 'x';
    assert(frame.begin(header(request)));
    assert(feed(frame, damaged) == Frame::Result::bad_checksum);

    // Ctrl-C breaks a frame off at once.
    assert(frame.begin(header(request)));
    assert(feed(frame, request.substr(0, 10)) == Frame::Result::more);
    assert(frame.take(Frame::ctrl_c) == Frame::Result::broken && !frame.active());

    // A timeout or a lost connection.
    assert(frame.begin(header(request)));
    feed(frame, request.substr(0, 3));
    assert(frame.abort() == Frame::Result::broken && !frame.active());
}

void a_frame_longer_than_the_buffer_is_dropped_whole()
{
    const std::string request(buffer.size() + 1, ' ');
    Frame frame(buffer);
    assert(frame.begin(header(request)));
    assert(feed(frame, request) == Frame::Result::too_long);
    // It takes every byte, so nothing of it reaches the shell as a command.
    assert(!frame.active() && frame.received() == request.size());
    const std::string fits(buffer.size(), ' ');
    assert(frame.begin(header(fits)));
    assert(feed(frame, fits) == Frame::Result::complete);
}

}  // namespace

int main()
{
    a_complete_frame_is_read();
    other_lines_are_no_frames();
    a_damaged_frame_is_dropped();
    a_frame_longer_than_the_buffer_is_dropped_whole();
    return 0;
}
