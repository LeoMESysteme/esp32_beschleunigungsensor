#include "usb_data.hpp"

#include <array>
#include <atomic>
#include <bit>
#include <cstring>
#include <string_view>

#include "esp_check.h"
#include "esp_rom_crc.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "processing.hpp"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tinyusb_default_config.h"
#include "tusb.h"
#include "xyz_capture.hpp"

namespace usb_data {
namespace {

constexpr uint8_t DATA_PORT = TINYUSB_CDC_ACM_0;
enum class Frame : uint8_t { start = 1, data = 2, end = 3, error = 4, stats = 5 };
enum class Mode { raw, gsvmulti };
std::atomic<Mode> mode{Mode::raw};
// One shell task submits one command at a time. Only the data task changes capture and mode.
std::atomic<Command> requested{Command::none};
std::atomic<const char *> reply{nullptr};

class Output {
public:
    void start()
    {
        header(Frame::start, 6, 0);
        append(capture::full_scale_g);
        append(capture::nominal_rate_hz);
        append(static_cast<uint8_t>(capture::frequency_trim()));
        finalize();
    }

    void data(const capture::Block &block, uint64_t index)
    {
        header(Frame::data, block.size(), index);
        std::memcpy(buffer_.data() + size_, block.data(), block.size());
        size_ += block.size();
        finalize();
    }

    void end(const capture::Result &result)
    {
        const std::string_view diagnostic(result.diagnostic.data());
        header(Frame::end, 40 + diagnostic.size(), result.samples);
        append(result.first_block_us);
        append(result.last_block_us);
        append(result.fifo_overruns);
        append(result.spi_errors);
        append(result.tag_errors);
        append(result.dropped_blocks);
        append(result.ring_high_water_blocks);
        append(result.watermark_interrupts);
        std::memcpy(buffer_.data() + size_, diagnostic.data(), diagnostic.size());
        size_ += diagnostic.size();
        finalize();
    }

    void stats(const processing::WindowStats &window)
    {
        header(Frame::stats, 16 + 4 * 6 * window.axis.size(), window.first_index);
        append(processing::output_rate_hz);
        append(processing::window_samples);
        append(window.busy_us);
        append(window.dropped);
        for (const auto &axis : window.axis) {
            for (const float value :
                 {axis.mean, axis.min, axis.max, axis.rms, axis.peak, axis.kurtosis}) {
                append(std::bit_cast<uint32_t>(value));
            }
        }
        finalize();
    }

    void error(std::string_view message)
    {
        header(Frame::error, message.size(), 0);
        std::memcpy(buffer_.data() + size_, message.data(), message.size());
        size_ += message.size();
        finalize();
    }

    bool pending() const
    {
        return sent_ < size_;
    }

    void discard()
    {
        sent_ = size_;
    }

    bool send()
    {
        const size_t count =
            tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, buffer_.data() + sent_, size_ - sent_);
        sent_ += count;
        tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0, 0);
        return count != 0;
    }

    Frame type() const
    {
        return type_;
    }

private:
    template <typename UInt>
    void append(UInt value)
    {
        for (size_t byte = 0; byte < sizeof(value); ++byte) {
            buffer_[size_++] = static_cast<uint8_t>(value >> (byte * 8));
        }
    }

    void header(Frame type, uint16_t payload_size, uint64_t sample_index)
    {
        type_ = type;
        sent_ = 0;
        size_ = 4;
        std::memcpy(buffer_.data(), "XYZ1", size_);
        append(static_cast<uint8_t>(type_));
        append(payload_size);
        append(sample_index);
    }

    void finalize()
    {
        append(esp_rom_crc32_le(0, buffer_.data(), size_));
    }

    std::array<uint8_t, 15 + capture::Block{}.size() + 4> buffer_{};
    size_t size_ = 0;
    size_t sent_ = 0;
    Frame type_ = Frame::error;
};

class RawStream {
public:
    bool active() const
    {
        return session_ || output_.pending();
    }

    bool service()
    {
        if (!tud_cdc_n_connected(DATA_PORT)) {
            line_length_ = 0;
            auto_started_ = false;
            if (session_ && !disconnected_) {
                capture::stop();
                disconnected_ = true;
            }
            output_.discard();
        }

        if (disconnected_) {
            if (capture::state() == capture::State::finished) {
                close_session();
                tud_cdc_n_write_clear(DATA_PORT);
            }
            return false;
        }
        if (!tud_cdc_n_connected(DATA_PORT)) {
            return false;
        }

        read_commands();
        // Start once per connection, so opening the port is enough. STOP ends the session
        // and START begins another one on the same connection.
        if (!auto_started_ && !session_ && !output_.pending()) {
            const capture::State state = capture::state();
            if (state == capture::State::idle) {
                begin();
            } else if (state == capture::State::unavailable) {
                output_.error("sensor unavailable");
                auto_started_ = true;
            }
        }
        if (!output_.pending() && session_) {
            const capture::State state = capture::state();
            if (!header_sent_ && state != capture::State::starting) {
                output_.start();
                header_sent_ = true;
            } else if (const processing::WindowStats *window = processing::front()) {
                output_.stats(*window);
                processing::pop();
            } else if (const capture::Block *block = capture::front()) {
                output_.data(*block, next_index_);
                next_index_ += capture::samples_per_block;
                capture::pop();
            } else if (state == capture::State::finished) {
                output_.end(capture::result());
            }
        }

        if (!output_.pending()) {
            return false;
        }
        const bool progress = output_.send();
        if (!output_.pending() && output_.type() == Frame::end) {
            close_session();
        }
        return progress;
    }

private:
    bool begin()
    {
        auto_started_ = true;
        // Windows left from an earlier session, for example a GSVmulti stream, are stale.
        while (processing::front() != nullptr) {
            processing::pop();
        }
        if (!capture::start()) {
            return false;
        }
        session_ = true;
        header_sent_ = false;
        next_index_ = 0;
        return true;
    }

    void close_session()
    {
        capture::release_session();
        session_ = false;
        disconnected_ = false;
    }

    void command(std::string_view text)
    {
        if (text == "STOP" && session_) {
            capture::stop();
        } else if (text == "START" && !session_ && !output_.pending()) {
            if (!begin()) {
                output_.error(capture::state() == capture::State::unavailable ? "sensor unavailable"
                                                                              : "sensor not ready");
            }
        }
    }

    void read_commands()
    {
        uint8_t bytes[64];
        size_t length = 0;
        if (tinyusb_cdcacm_read(TINYUSB_CDC_ACM_0, bytes, sizeof(bytes), &length) != ESP_OK) {
            return;
        }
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
    std::array<char, 8> line_{};
    size_t line_length_ = 0;
    uint64_t next_index_ = 0;
    bool session_ = false;
    bool disconnected_ = false;
    bool header_sent_ = false;
    bool auto_started_ = false;
};

const char *apply_command(Command command, const RawStream &raw)
{
    const auto current = mode.load(std::memory_order_relaxed);
    if (command == Command::stream_on || command == Command::stream_off) {
        if (current != Mode::gsvmulti) {
            return "error select gsvmulti first";
        }
        return command == Command::stream_on ? gsvmulti::start() : gsvmulti::stop();
    }

    const Mode next = command == Command::raw ? Mode::raw : Mode::gsvmulti;
    if (next != current) {
        if (raw.active() || gsvmulti::active()) {
            return "busy capture active";
        }
        if (tud_cdc_n_connected(DATA_PORT)) {
            return "busy close data port before switching";
        }
        tud_cdc_n_read_flush(DATA_PORT);
        tud_cdc_n_write_clear(DATA_PORT);
        mode.store(next, std::memory_order_relaxed);
    }
    return next == Mode::raw ? "ok mode raw" : "ok mode gsvmulti";
}

}  // namespace

const char *mode_name()
{
    return mode.load(std::memory_order_relaxed) == Mode::raw ? "raw" : "gsvmulti";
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

esp_err_t init()
{
    const tinyusb_config_t usb = TINYUSB_DEFAULT_CONFIG();
    ESP_RETURN_ON_ERROR(tinyusb_driver_install(&usb), "usb_data", "install TinyUSB");
    tinyusb_config_cdcacm_t cdc{};
    cdc.cdc_port = TINYUSB_CDC_ACM_0;
    ESP_RETURN_ON_ERROR(tinyusb_cdcacm_init(&cdc), "usb_data", "initialise CDC data");
    cdc.cdc_port = TINYUSB_CDC_ACM_1;
    return tinyusb_cdcacm_init(&cdc);
}

void run(void *)
{
    RawStream stream;
    while (true) {
        const bool progress = mode.load(std::memory_order_relaxed) == Mode::raw
                                  ? stream.service()
                                  : gsvmulti::service();
        const Command command = requested.exchange(Command::none, std::memory_order_acquire);
        if (command != Command::none) {
            reply.store(apply_command(command, stream), std::memory_order_release);
        }
        if (!progress) {
            vTaskDelay(1);
        }
    }
}

}  // namespace usb_data
