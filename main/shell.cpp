#include "shell.hpp"

#include <algorithm>
#include <array>
#include <string_view>

#include "echo.hpp"
#include "esp_attr.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "machine_frame.hpp"
#include "setup_service.hpp"
#include "shell_commands.hpp"
#include "transport.hpp"

namespace shell {
namespace {

// The request of a frame in the machine mode. One shell uses it, in PSRAM.
EXT_RAM_BSS_ATTR std::array<char, setup::frame_bytes> frame_buffer;

// Line input and reply output of the shell on one port. The commands are in Session.
class Connection {
public:
    explicit Connection(transport::Port &port) : port_(port) {}

    bool service()
    {
        if (!port_.connected()) {
            if (frame_.active()) {
                frame_.abort();  // nobody waits for its reply
            }
            output_ = {};
            if (line_size_ != 0) {
                line_.fill('\0');
            }
            offset_ = line_size_ = 0;
            echo_size_ = echo_offset_ = erase_ = 0;
            connected_ = false;
            connected_at_ = 0;
            escape_ = Escape::none;
            session_.reset();
            port_.clear_output();
            return false;
        }
        if (!connected_) {
            // Windows terminals and pyserial raise DTR before they purge the receive buffer.
            // A greeting sent in that gap is lost, so wait until the port has settled.
            const TickType_t now = xTaskGetTickCount();
            if (connected_at_ == 0) {
                connected_at_ = now == 0 ? 1 : now;
            }
            if (now - connected_at_ < GREETING_DELAY) {
                return false;
            }
            connected_ = true;
            send(session_.greeting());
        }
        if (flush_echo()) {
            return true;
        }
        if (offset_ == output_.size() && frame_.active()) {
            read_frame();
        } else if (offset_ == output_.size()) {
            read_command();
            if (flush_echo()) {
                return true;
            }
        }
        if (offset_ == output_.size()) {
            return false;
        }
        const size_t count = port_.write(
            reinterpret_cast<const uint8_t *>(output_.data() + offset_), output_.size() - offset_);
        offset_ += count;
        return count != 0;
    }

private:
    void send(std::string_view reply)
    {
        output_ = reply;
        offset_ = 0;
    }

    // Sends pending echo before any reply, so the typed line comes first. True while it waits.
    bool flush_echo()
    {
        while (true) {
            if (echo_offset_ == echo_size_) {
                echo_offset_ = echo_size_ = 0;
                while (erase_ != 0 && echo_size_ + ERASE.size() <= echo_.size()) {
                    append_echo(ERASE);
                    --erase_;
                }
                if (echo_size_ == 0) {
                    return false;
                }
            }
            const size_t count =
                port_.write(reinterpret_cast<const uint8_t *>(echo_.data() + echo_offset_),
                            echo_size_ - echo_offset_);
            if (count == 0) {
                return true;
            }
            echo_offset_ += count;
        }
    }

    // Machine mode: the bytes of a frame, without echo, until it is complete or dropped.
    void read_frame()
    {
        for (size_t read = 0; read < FRAME_BYTES_PER_CALL; ++read) {
            uint8_t byte = 0;
            if (port_.read(&byte, 1) == 0) {
                if (xTaskGetTickCount() - frame_at_ > FRAME_GAP) {
                    finish_frame(frame_.abort());
                }
                return;
            }
            frame_at_ = xTaskGetTickCount();
            // A LF right after the header's CR ends the header line.
            const bool crlf = frame_.received() == 0 && byte == '\n' && previous_ == '\r';
            previous_ = byte;
            if (crlf) {
                continue;
            }
            const Frame::Result result = frame_.take(byte);
            if (result != Frame::Result::more) {
                finish_frame(result);
                return;
            }
        }
    }

    void finish_frame(Frame::Result result)
    {
        previous_ = 0;
        switch (result) {
            case Frame::Result::complete:
                send(session_.frame(frame_.payload()));
                return;
            case Frame::Result::too_long:
                send(session_.frame_refused("tooLong"));
                return;
            case Frame::Result::bad_checksum:
                send(session_.frame_refused("badChecksum"));
                return;
            case Frame::Result::broken:
            case Frame::Result::more:
                send(session_.frame_refused("incomplete"));
                return;
        }
    }

    void append_echo(std::string_view text)
    {
        for (const char ch : text) {
            echo_[echo_size_++] = ch;
        }
    }

    // Removes the last character from the line and the terminal.
    void erase_one()
    {
        if (line_size_ != 0 && line_size_ <= line_.size()) {
            line_[--line_size_] = '\0';
            ++erase_;
        }
    }

    void read_command()
    {
        for (size_t read = 0; read < line_.size(); ++read) {
            // Leave room for the longest echo of one byte, the line end.
            if (echo_size_ + LINE_END.size() > echo_.size() || erase_ != 0) {
                return;
            }
            uint8_t byte = 0;
            if (port_.read(&byte, 1) == 0) {
                return;
            }
            const bool crlf = byte == '\n' && previous_ == '\r';
            previous_ = byte;
            if (crlf) {
                continue;
            }
            if (skip_escape(byte)) {
                continue;
            }
            if (byte == '\n' || byte == '\r') {
                append_echo(LINE_END);
                const std::string_view line(line_.data(), std::min(line_size_, line_.size()));
                const bool frame = line_size_ <= line_.size() && frame_.begin(line);
                if (frame) {
                    frame_at_ = xTaskGetTickCount();  // the request follows, no reply yet
                } else if (line_size_ > line_.size()) {
                    send(session_.too_long());
                } else {
                    send(session_.execute(line));
                }
                line_.fill('\0');
                line_size_ = 0;
                if (frame) {
                    return;
                }
                if (offset_ != output_.size()) {
                    return;
                }
            } else if (byte == '\b' || byte == 0x7F) {
                // Backspace and DEL erase the last character on the line and on the screen.
                erase_one();
            } else if (byte == CTRL_U) {
                // Ctrl-U erases the whole line, as in a Unix terminal.
                while (line_size_ != 0 && line_size_ <= line_.size()) {
                    erase_one();
                }
            } else if (byte < 0x20 && byte != '\t') {
                continue;
            } else if (line_size_ < line_.size()) {
                const std::string_view before(line_.data(), line_size_);
                const char ch = static_cast<char>(byte);
                // A tab takes one stored byte, so echo one column to keep backspace in step.
                const char shown = echo::masked(before, ch) ? '*' : ch == '\t' ? ' ' : ch;
                append_echo(std::string_view(&shown, 1));
                line_[line_size_++] = ch;
            } else {
                line_size_ = line_.size() + 1;
            }
        }
    }

    // Drops terminal escape sequences such as arrow keys: ESC, then ESC [ or ESC O
    // followed by parameter bytes up to a final byte from @ to ~.
    bool skip_escape(uint8_t byte)
    {
        switch (escape_) {
            case Escape::none:
                if (byte != 0x1B) {
                    return false;
                }
                escape_ = Escape::start;
                return true;
            case Escape::start:
                escape_ = byte == '[' || byte == 'O' ? Escape::sequence : Escape::none;
                return true;
            case Escape::sequence:
                if (byte >= 0x40 && byte <= 0x7E) {
                    escape_ = Escape::none;
                }
                return true;
        }
        return false;
    }

    enum class Escape : uint8_t { none, start, sequence };

    static constexpr TickType_t GREETING_DELAY = pdMS_TO_TICKS(50);
    // A frame whose bytes stop for this long is dropped.
    static constexpr TickType_t FRAME_GAP = pdMS_TO_TICKS(1000);
    static constexpr size_t FRAME_BYTES_PER_CALL = 512;
    static constexpr uint8_t CTRL_U = 0x15;
    static constexpr std::string_view ERASE = "\b \b";
    static constexpr std::string_view LINE_END = "\r\n";

    transport::Port &port_;
    Session session_;
    // Quoting and escaping a 32-byte SSID and 64-byte password can double their wire length.
    std::array<char, 224> line_{};
    std::string_view output_;
    size_t offset_ = 0;
    size_t line_size_ = 0;
    // Typed characters go back to the terminal, because the shell's ports have no local echo.
    std::array<char, 48> echo_{};
    size_t echo_size_ = 0;
    size_t echo_offset_ = 0;
    // Characters still to erase on the screen, sent in pieces that fit echo_.
    size_t erase_ = 0;
    TickType_t connected_at_ = 0;
    Frame frame_{frame_buffer};
    TickType_t frame_at_ = 0;
    Escape escape_ = Escape::none;
    uint8_t previous_ = 0;
    bool connected_ = false;
};

}  // namespace

void run(void *arg)
{
    // Static: the reply buffers would crowd the task stack.
    static Connection connection(*static_cast<transport::Port *>(arg));
    while (true) {
        if (!connection.service()) {
            vTaskDelay(pdMS_TO_TICKS(5));
        }
    }
}

}  // namespace shell
