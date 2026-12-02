#include "usb_data.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <cstring>
#include <string_view>

#include "esp_check.h"
#include "esp_timer.h"
#include "frames.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "gsvmulti_stream.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tinyusb_default_config.h"
#include "tusb.h"
#include "xyz_capture.hpp"

namespace usb_data {
namespace {

constexpr uint8_t DATA_PORT = TINYUSB_CDC_ACM_0;
enum class Mode { raw, gsvmulti };
std::atomic<Mode> mode{Mode::raw};
// One shell task submits one command at a time. Only the data task changes capture and mode.
std::atomic<Command> requested{Command::none};
std::atomic<const char *> reply{nullptr};

// Spectrum frames carry at most this many bins, so every payload stays below 4096 bytes like
// the non-measurement frames of the GSV-32.
constexpr size_t SPECTRUM_CHUNK_BINS = 1000;
constexpr uint8_t RAW_STREAM_SENSOR = 0;
constexpr uint8_t RAW_STREAM_EVENT = 1;  // 10 kHz counts around an event
constexpr uint8_t SPECTRUM_AMPLITUDE = 0;
constexpr uint8_t STATUS_FINAL = 1;
constexpr size_t BUFFER_BYTES =
    frames::envelope_bytes + frames::header_bytes + 22 + 4 * SPECTRUM_CHUNK_BINS;
static_assert(BUFFER_BYTES - frames::envelope_bytes < 4096);

// Builds frames of format v1 (frames.hpp) and sends them in pieces as USB has room.
class Output {
public:
    void begin_session(uint32_t config_number)
    {
        config_number_ = config_number;
        sequence_ = 0;
    }

    void info(const processing::Config &config)
    {
        config_number_ = config.number;
        const capture::Snapshot snapshot = capture::snapshot();
        begin(frames::Type::info, 0, now());
        writer_.put(frames::protocol_version);
        writer_.put(snapshot.sensor_id);
        writer_.put(capture::full_scale_g);
        writer_.put(capture::frequency_trim());
        writer_.put(capture::nominal_rate_hz);
        writer_.put(processing::output_rate_hz);
        writer_.put(processing::window_samples);
        writer_.put(static_cast<uint16_t>(processing::fft_size));
        writer_.put(static_cast<uint16_t>(processing::fft_hop));
        writer_.put(config.spectrum_interval_s);
        writer_.put(processing::m_s2_per_count);
        finish();
    }

    void raw(const capture::Block &block, uint64_t index, uint64_t read_us)
    {
        begin(frames::Type::raw, index, read_us);
        writer_.put(RAW_STREAM_SENSOR);
        writer_.put(static_cast<uint8_t>(3));
        writer_.put(static_cast<uint16_t>(capture::samples_per_block));
        for (size_t byte = 0; byte < block.size(); byte += 2) {
            writer_.put(static_cast<uint16_t>(block[byte] | (block[byte + 1] << 8)));
        }
        finish();
    }

    void event_raw(const monitor::RawChunk &chunk)
    {
        begin(frames::Type::raw, chunk.first_index, now());
        writer_.put(RAW_STREAM_EVENT);
        writer_.put(static_cast<uint8_t>(monitor::axes));
        writer_.put(chunk.count);
        for (size_t i = 0; i < size_t{chunk.count} * monitor::axes; ++i) {
            writer_.put(chunk.xyz[i]);
        }
        finish();
    }

    void event(const monitor::Event &event)
    {
        begin(frames::Type::event, event.index, event.timestamp_us);
        writer_.put(event.kind);
        writer_.put(event.flags);
        writer_.put(event.axis);
        writer_.put(event.feature);
        writer_.put(event.id);
        writer_.put(event.value);
        writer_.put(event.median);
        writer_.put(event.mad);
        writer_.put(event.threshold);
        writer_.put(event.raw_first);
        writer_.put(event.raw_end);
        finish();
    }

    void stats(const processing::WindowStats &window)
    {
        begin(frames::Type::stats, window.first_index, window.done_us);
        writer_.put(processing::window_samples);
        writer_.put(window.busy_us);
        writer_.put(window.dropped);
        for (const auto &axis : window.axis) {
            for (const float value :
                 {axis.mean, axis.min, axis.max, axis.rms, axis.peak, axis.kurtosis}) {
                writer_.put(value);
            }
        }
        finish();
    }

    void spectrum(const processing::Spectrum &spectrum, uint8_t axis, uint16_t first_bin,
                  uint16_t bins)
    {
        begin(frames::Type::spectrum, spectrum.first_index, spectrum.done_us);
        writer_.put(axis);
        writer_.put(SPECTRUM_AMPLITUDE);
        writer_.put(first_bin);
        writer_.put(bins);
        writer_.put(static_cast<uint16_t>(processing::spectrum_bins));
        writer_.put(spectrum.segments);
        writer_.put(spectrum.period_samples);
        writer_.put(static_cast<float>(processing::output_rate_hz) / processing::fft_size);
        writer_.put(spectrum.dropped);
        for (size_t bin = first_bin; bin < size_t{first_bin} + bins; ++bin) {
            writer_.put(spectrum.amplitude[axis][bin]);
        }
        finish();
    }

    void final_status(const capture::Result &result)
    {
        const std::string_view diagnostic(result.diagnostic.data());
        begin(frames::Type::status, result.samples, now());
        writer_.put(STATUS_FINAL);
        writer_.put(result.first_block_us);
        writer_.put(result.last_block_us);
        writer_.put(result.fifo_overruns);
        writer_.put(result.spi_errors);
        writer_.put(result.tag_errors);
        writer_.put(result.dropped_blocks);
        writer_.put(result.ring_high_water_blocks);
        writer_.put(result.watermark_interrupts);
        writer_.bytes(diagnostic.data(), diagnostic.size());
        finish();
    }

    void error(std::string_view message)
    {
        begin(frames::Type::error, 0, now());
        writer_.bytes(message.data(), message.size());
        finish();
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

    frames::Type type() const
    {
        return type_;
    }

private:
    static uint64_t now()
    {
        return static_cast<uint64_t>(esp_timer_get_time());
    }

    void begin(frames::Type type, uint64_t sample_index, uint64_t timestamp_us)
    {
        type_ = type;
        sent_ = 0;
        size_ = 0;
        writer_.begin(type, {config_number_, sequence_++, sample_index, timestamp_us});
    }

    void finish()
    {
        size_ = writer_.finish();
        // Every frame is sized at compile time. An overflow is a programming error.
        assert(size_ != 0);
    }

    std::array<uint8_t, BUFFER_BYTES> buffer_{};
    frames::Writer writer_{buffer_.data(), buffer_.size()};
    size_t size_ = 0;
    size_t sent_ = 0;
    uint32_t config_number_ = 0;
    uint32_t sequence_ = 0;
    frames::Type type_ = frames::Type::error;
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
            next_frame();
        }

        if (!output_.pending()) {
            return false;
        }
        const bool progress = output_.send();
        if (!output_.pending() && output_.type() == frames::Type::status) {
            close_session();
        }
        return progress;
    }

private:
    // INFO first and after every configuration change, then statistics and spectra as they
    // become ready, then raw blocks, and the final STATUS once capture has finished.
    void next_frame()
    {
        const capture::State state = capture::state();
        if (state == capture::State::starting) {
            return;
        }
        const processing::Config config = processing::active_config();
        if (!info_sent_ || config.number != info_config_) {
            output_.info(config);
            info_sent_ = true;
            info_config_ = config.number;
        } else if (const processing::WindowStats *window = processing::front()) {
            output_.stats(*window);
            processing::pop();
        } else if (const monitor::Event *event = monitor::event_front()) {
            output_.event(*event);
            monitor::event_pop();
        } else if (const processing::Spectrum *spectrum = processing::spectrum_front()) {
            const size_t left = processing::spectrum_bins - spectrum_bin_;
            const auto bins = static_cast<uint16_t>(std::min(left, SPECTRUM_CHUNK_BINS));
            output_.spectrum(*spectrum, spectrum_axis_, spectrum_bin_, bins);
            spectrum_bin_ += bins;
            if (spectrum_bin_ == processing::spectrum_bins) {
                spectrum_bin_ = 0;
                if (++spectrum_axis_ == spectrum->amplitude.size()) {
                    spectrum_axis_ = 0;
                    processing::spectrum_pop();
                }
            }
        } else if (const capture::Block *block = capture::front()) {
            output_.raw(*block, next_index_, capture::front_us());
            next_index_ += capture::samples_per_block;
            capture::pop();
        } else if (monitor::raw_next(event_chunk_)) {
            output_.event_raw(event_chunk_);
        } else if (state == capture::State::finished) {
            output_.final_status(capture::result());
        }
    }

    bool begin()
    {
        auto_started_ = true;
        // Windows left from an earlier session, for example a GSVmulti stream, are stale.
        while (processing::front() != nullptr) {
            processing::pop();
        }
        processing::spectrum_pop();
        monitor::consumer_reset();
        spectrum_axis_ = 0;
        spectrum_bin_ = 0;
        if (!capture::start()) {
            return false;
        }
        session_ = true;
        info_sent_ = false;
        output_.begin_session(processing::active_config().number);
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
    bool info_sent_ = false;
    uint32_t info_config_ = 0;
    uint8_t spectrum_axis_ = 0;
    uint16_t spectrum_bin_ = 0;
    monitor::RawChunk event_chunk_{};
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
    // Static: the frame buffer would not fit on the task stack.
    static RawStream stream;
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
