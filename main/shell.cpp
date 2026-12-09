#include "shell.hpp"

#include <array>
#include <string_view>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "shell_commands.hpp"
#include "transport.hpp"

namespace shell {
namespace {

// Line input and reply output of the shell on one port. The commands are in Session.
class Connection {
public:
    explicit Connection(transport::Port &port) : port_(port) {}

    bool service()
    {
        if (!port_.connected()) {
            output_ = {};
            if (line_size_ != 0) {
                line_.fill('\0');
            }
            offset_ = line_size_ = 0;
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
        if (offset_ == output_.size()) {
            read_command();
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

    void read_command()
    {
        for (size_t read = 0; read < line_.size(); ++read) {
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
                if (line_size_ > line_.size()) {
                    send(session_.too_long());
                } else {
                    send(session_.execute(std::string_view(line_.data(), line_size_)));
                }
                line_.fill('\0');
                line_size_ = 0;
                if (offset_ != output_.size()) {
                    return;
                }
            } else if (byte == '\b' || byte == 0x7F) {
                // Backspace and DEL edit the line, as in a terminal with local echo.
                if (line_size_ != 0 && line_size_ <= line_.size()) {
                    line_[--line_size_] = '\0';
                }
            } else if (byte < 0x20 && byte != '\t') {
                continue;
            } else if (line_size_ < line_.size()) {
                line_[line_size_++] = static_cast<char>(byte);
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

    transport::Port &port_;
    Session session_;
    // Quoting and escaping a 32-byte SSID and 64-byte password can double their wire length.
    std::array<char, 224> line_{};
    std::string_view output_;
    size_t offset_ = 0;
    size_t line_size_ = 0;
    TickType_t connected_at_ = 0;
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
