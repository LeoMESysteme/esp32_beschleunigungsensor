#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>

#include "band_values.hpp"
#include "cycle_record.hpp"
#include "frames.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "xyz_capture.hpp"

namespace frames {

// Spectrum frames carry at most this many bins, so every payload stays below 4096 bytes like
// the non-measurement frames of the GSV-32.
inline constexpr size_t spectrum_chunk_bins = 1000;
inline constexpr size_t max_frame_bytes =
    envelope_bytes + header_bytes + 22 + 4 * spectrum_chunk_bins;
static_assert(max_frame_bytes - envelope_bytes < 4096);

// The versioned start of a stream that joins a running capture or carries a preview: a
// non-final STATUS with flags 32 after INFO. Older parsers skip it.
struct StreamStart {
    uint8_t owner;                  // of the capture: 1 classic, 2 autonomous, 3 preview
    bool joined;                    // the stream joined a running capture instead of starting it
    std::array<uint8_t, 6> device;  // base MAC address, as in the deviceId of the setup protocol
    uint32_t boot_id;
    uint32_t epoch;         // capture starts since boot
    uint64_t window_index;  // first 10 kHz sample of the first window the stream can carry
    uint64_t samples;       // sensor samples the capture acquired before the stream began
};

// Builds one frame at a time from capture and processing results. It numbers the
// frames of a session and does no I/O: the caller sends data() and size() on any transport.
class Builder {
public:
    Builder() = default;
    // The writer points into its own buffer, so a copy would write into the original.
    Builder(const Builder &) = delete;
    Builder &operator=(const Builder &) = delete;

    void begin_session(uint32_t config_number);

    void info(const processing::Config &config, capture::Profile profile);
    void raw(const capture::Block &block, uint64_t index, uint64_t read_us);
    void event_raw(const monitor::RawChunk &chunk);
    void event(const monitor::Event &event);
    void stats(const processing::WindowStats &window);
    void spectrum(const processing::Spectrum &spectrum, uint8_t axis, uint16_t first_bin,
                  uint16_t bins);
    void shadow_band_values(const processing::bands::Values &values);
    // Fills in the configuration and sequence number of the session.
    void cycle_result(cycle::Result &result);
    void final_status(const capture::Result &result);
    void stream_start(const StreamStart &start);
    // Band group of a window: one header, then one frame per channel, all non-final STATUS
    // frames with the window's first sample as index (baseline v2, design section 8.1).
    void band_header(const monitor::Status &status);
    void band_channel(const monitor::Status &status, uint8_t channel);
    void error(std::string_view message);

    const uint8_t *data() const
    {
        return buffer_.data();
    }

    size_t size() const
    {
        return size_;
    }

    Type type() const
    {
        return type_;
    }

    // True for the STATUS frame that ends a session.
    bool final() const
    {
        return final_;
    }

private:
    void begin(Type type, uint64_t sample_index, uint64_t timestamp_us);
    void finish();

    std::array<uint8_t, max_frame_bytes> buffer_{};
    Writer writer_{buffer_.data(), buffer_.size()};
    size_t size_ = 0;
    uint32_t config_number_ = 0;
    uint32_t sequence_ = 0;
    Type type_ = Type::error;
    bool final_ = false;
};

}  // namespace frames
