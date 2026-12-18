#pragma once

#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

#include "settings_slots.hpp"

// The machine mode of the shell, without any I/O, so tests/machine_frame_test.cpp checks it.
//
// A request longer than a shell line comes as a frame: the header line
//   setup frame <length> <crc32>
// with the length in bytes as a decimal number and the CRC-32 (IEEE, as zlib) of the request as
// eight hex digits, then exactly <length> bytes of the request without echo. The shell reads the
// request only when all bytes are there and the checksum fits. A frame that is longer than the
// buffer, broken off with Ctrl-C (a JSON request never holds that byte) or stopped by the sender
// is dropped before anybody reads it. Afterwards the shell takes typed lines again.
namespace shell {

class Frame {
public:
    enum class Result : uint8_t {
        more,          // the frame goes on
        complete,      // payload() holds the request, length and checksum fit
        too_long,      // longer than the buffer: all bytes were dropped
        bad_checksum,  // all bytes arrived, but they differ from the sent ones
        broken,        // Ctrl-C, a timeout or a lost connection: the rest is not taken
    };

    static constexpr uint8_t ctrl_c = 0x03;
    static constexpr size_t max_length = 999'999;  // longer headers are no frame headers

    explicit Frame(std::span<char> buffer) : buffer_(buffer) {}

    // Starts a frame when `line` is a frame header. False for any other line: the shell runs it.
    bool begin(std::string_view line)
    {
        size_t length = 0;
        uint32_t crc = 0;
        if (!take_word(line, "setup") || !take_word(line, "frame") || !number(line, length) ||
            !hex(line, crc) || !line.empty() || length == 0) {
            return false;
        }
        active_ = true;
        expected_ = length;
        received_ = 0;
        sent_crc_ = crc;
        crc_ = 0;
        return true;
    }

    bool active() const
    {
        return active_;
    }

    size_t received() const
    {
        return received_;
    }

    // Takes one byte of the frame. Call only while active().
    Result take(uint8_t byte)
    {
        if (byte == ctrl_c) {
            return abort();
        }
        const char ch = static_cast<char>(byte);
        if (received_ < buffer_.size()) {
            buffer_[received_] = ch;
        }
        ++received_;
        crc_ = settings_slots::crc32({&byte, 1}, crc_);
        if (received_ < expected_) {
            return Result::more;
        }
        active_ = false;
        if (expected_ > buffer_.size()) {
            return Result::too_long;
        }
        return crc_ == sent_crc_ ? Result::complete : Result::bad_checksum;
    }

    // Ends an unfinished frame.
    Result abort()
    {
        active_ = false;
        return Result::broken;
    }

    // Valid after Result::complete.
    std::string_view payload() const
    {
        return {buffer_.data(), expected_};
    }

private:
    static constexpr bool separator(char ch)
    {
        return ch == ' ' || ch == '\t';
    }

    static bool take_word(std::string_view &line, std::string_view word)
    {
        while (!line.empty() && separator(line.front())) {
            line.remove_prefix(1);
        }
        if (!line.starts_with(word) ||
            (line.size() > word.size() && !separator(line[word.size()]))) {
            return false;
        }
        line.remove_prefix(word.size());
        return true;
    }

    static std::string_view token(std::string_view &line)
    {
        while (!line.empty() && separator(line.front())) {
            line.remove_prefix(1);
        }
        size_t size = 0;
        while (size < line.size() && !separator(line[size])) {
            ++size;
        }
        const std::string_view result = line.substr(0, size);
        line.remove_prefix(size);
        while (!line.empty() && separator(line.front())) {
            line.remove_prefix(1);
        }
        return result;
    }

    static bool number(std::string_view &line, size_t &out)
    {
        const std::string_view digits = token(line);
        if (digits.empty() || digits.size() > 6) {
            return false;
        }
        out = 0;
        for (const char ch : digits) {
            if (ch < '0' || ch > '9') {
                return false;
            }
            out = out * 10 + static_cast<size_t>(ch - '0');
        }
        return out <= max_length;
    }

    static bool hex(std::string_view &line, uint32_t &out)
    {
        const std::string_view digits = token(line);
        if (digits.size() != 8) {
            return false;
        }
        out = 0;
        for (const char ch : digits) {
            const int value = ch >= '0' && ch <= '9'   ? ch - '0'
                              : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10
                              : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10
                                                       : -1;
            if (value < 0) {
                return false;
            }
            out = out << 4 | static_cast<uint32_t>(value);
        }
        return true;
    }

    std::span<char> buffer_;
    size_t expected_ = 0;
    size_t received_ = 0;
    uint32_t sent_crc_ = 0;
    uint32_t crc_ = 0;
    bool active_ = false;
};

}  // namespace shell
