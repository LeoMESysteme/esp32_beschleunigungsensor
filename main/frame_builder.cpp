#include "frame_builder.hpp"

#include <algorithm>
#include <cassert>
#include <limits>

#include "esp_timer.h"

namespace frames {
namespace {

constexpr uint8_t RAW_STREAM_SENSOR = 0;
constexpr uint8_t RAW_STREAM_EVENT = 1;  // 10 kHz counts around an event
constexpr uint8_t SPECTRUM_AMPLITUDE = 0;
constexpr uint8_t STATUS_FINAL = 1;
constexpr uint8_t STATUS_BAND_HEADER = 4;   // never combined with STATUS_FINAL
constexpr uint8_t STATUS_BAND_CHANNEL = 8;  // never combined with STATUS_FINAL
constexpr uint8_t BAND_LAYOUT = 1;
constexpr uint8_t STATUS_SHADOW_VALUES = 16;
constexpr uint8_t SHADOW_LAYOUT = 1;
constexpr uint8_t MACHINE_BAND_SET = 1;
constexpr uint8_t STATUS_STREAM_START = 32;  // never combined with STATUS_FINAL
constexpr uint8_t STREAM_START_LAYOUT = 1;
constexpr size_t STREAM_START_RESERVED = 14;  // pads the body to 48 bytes
// Band header state bits.
constexpr uint8_t BAND_HOLDING = 1;
constexpr uint8_t BAND_FIXED = 2;
[[maybe_unused]] constexpr uint8_t BAND_REFERENCE = 4;  // stage C
constexpr uint8_t BAND_DROP = 8;
constexpr uint8_t BAND_RHYTHM = 16;
constexpr uint8_t BAND_RESTORED = 32;  // the band was restored after a restart
constexpr uint8_t BAND_HYBRID = 64;    // hourly histograms for horizons beyond the exact hour
constexpr uint8_t BAND_IMPACT = 128;   // rule B: impact cluster lines and the sustained-rise test
constexpr uint8_t HEALTH_NONE = 255;

uint64_t now()
{
    return static_cast<uint64_t>(esp_timer_get_time());
}

}  // namespace

void Builder::begin_session(uint32_t config_number)
{
    config_number_ = config_number;
    sequence_ = 0;
}

void Builder::info(const processing::Config &config, capture::Profile profile)
{
    const bool monitoring = profile == capture::Profile::monitoring;
    config_number_ = config.number;
    const capture::Snapshot snapshot = capture::snapshot();
    begin(Type::info, 0, now());
    writer_.put(monitoring ? monitoring_info_version : protocol_version);
    writer_.put(snapshot.sensor_id);
    writer_.put(snapshot.range_g);
    writer_.put(capture::frequency_trim());
    writer_.put(capture::nominal_rate_hz);
    writer_.put(processing::output_rate_hz);
    writer_.put(processing::window_samples);
    writer_.put(static_cast<uint16_t>(processing::fft_size));
    writer_.put(static_cast<uint16_t>(processing::fft_hop));
    writer_.put(monitoring ? uint32_t{0} : config.spectrum_interval_s);
    writer_.put(processing::m_s2_per_count());
    if (monitoring) {
        writer_.put(monitoring_profile);
    }
    finish();
}

void Builder::raw(const capture::Block &block, uint64_t index, uint64_t read_us)
{
    begin(Type::raw, index, read_us);
    writer_.put(RAW_STREAM_SENSOR);
    writer_.put(static_cast<uint8_t>(3));
    writer_.put(static_cast<uint16_t>(capture::samples_per_block));
    for (size_t byte = 0; byte < block.size(); byte += 2) {
        writer_.put(static_cast<uint16_t>(block[byte] | (block[byte + 1] << 8)));
    }
    finish();
}

void Builder::event_raw(const monitor::RawChunk &chunk)
{
    begin(Type::raw, chunk.first_index, now());
    writer_.put(RAW_STREAM_EVENT);
    writer_.put(static_cast<uint8_t>(monitor::axes));
    writer_.put(chunk.count);
    for (size_t i = 0; i < size_t{chunk.count} * monitor::axes; ++i) {
        writer_.put(chunk.xyz[i]);
    }
    finish();
}

void Builder::event(const monitor::Event &event)
{
    begin(Type::event, event.index, event.timestamp_us);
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

void Builder::stats(const processing::WindowStats &window)
{
    begin(Type::stats, window.first_index, window.done_us);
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

void Builder::spectrum(const processing::Spectrum &spectrum, uint8_t axis, uint16_t first_bin,
                       uint16_t bins)
{
    begin(Type::spectrum, spectrum.first_index, spectrum.done_us);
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

// 80-byte non-final STATUS body. Older readers skip it by flags.
void Builder::shadow_band_values(const processing::bands::Values &values)
{
    begin(Type::status, values.first_index, values.done_us);
    writer_.put(STATUS_SHADOW_VALUES);
    writer_.put(SHADOW_LAYOUT);
    writer_.put(MACHINE_BAND_SET);
    writer_.put(uint8_t{0});  // Shadow detector state, reserved for learning.
    writer_.put(values.segments);
    for (size_t i = 0; i < 4; ++i) {
        writer_.put(uint16_t{0});  // Above, outside, learned and drift masks.
    }
    for (const auto &axis : values.rms) {
        for (const float value : axis) {
            writer_.put(value);
        }
    }
    for (size_t axis = 0; axis < values.peak_bin.size(); ++axis) {
        writer_.put(values.peak_bin[axis]);
        writer_.put(values.peak_amplitude[axis]);
    }
    finish();
}

void Builder::cycle_result(cycle::Result &result)
{
    static_assert(cycle::max_frame_bytes <= max_frame_bytes);
    result.config_number = config_number_;
    result.sequence = sequence_++;
    type_ = Type::cycle;
    final_ = false;
    size_ = cycle::encode_frame(result, buffer_.data(), buffer_.size());
    assert(size_ != 0);
}

void Builder::final_status(const capture::Result &result)
{
    const std::string_view diagnostic(result.diagnostic.data());
    begin(Type::status, result.samples, now());
    writer_.put(STATUS_FINAL);
    writer_.put(result.first_block_us);
    writer_.put(result.last_block_us);
    writer_.put(result.fifo_overruns);
    writer_.put(result.spi_errors);
    writer_.put(result.tag_errors);
    writer_.put(result.dropped_blocks);
    writer_.put(result.ring_high_water_blocks);
    writer_.put(result.fifo_wakeups);
    writer_.bytes(diagnostic.data(), diagnostic.size());
    finish();
    final_ = true;
}

// 48 bytes, inside the STATUS body limits of older parsers like the band frames below.
void Builder::stream_start(const StreamStart &start)
{
    begin(Type::status, start.window_index, now());
    writer_.put(STATUS_STREAM_START);
    writer_.put(STREAM_START_LAYOUT);
    writer_.put(start.owner);
    writer_.put(static_cast<uint8_t>(start.joined));
    for (const uint8_t byte : start.device) {
        writer_.put(byte);
    }
    writer_.put(start.boot_id);
    writer_.put(start.epoch);
    writer_.put(start.window_index);
    writer_.put(start.samples);
    for (size_t i = 0; i < STREAM_START_RESERVED; ++i) {
        writer_.put(uint8_t{0});
    }
    finish();
}

// Both band frames fit the STATUS body limit of older parsers: at least 41 bytes
// (capture_xyz.py), at most 104 bytes (XYZ Live). Both ignore a STATUS frame without the final
// flag. Header: 48 bytes.
void Builder::band_header(const monitor::Status &status)
{
    const monitor::Settings &settings = status.settings;
    begin(Type::status, status.window_first, status.window_done_us);
    writer_.put(STATUS_BAND_HEADER);
    writer_.put(static_cast<uint8_t>(status.phase));
    writer_.put(static_cast<uint8_t>(
        (status.holding ? BAND_HOLDING : 0) | (status.restored ? BAND_RESTORED : 0) |
        (settings.fixed ? BAND_FIXED : 0) | (settings.drop ? BAND_DROP : 0) |
        (settings.rhythm_threshold > 0 ? BAND_RHYTHM : 0) | BAND_HYBRID |
        (settings.impact_z > 0 ? BAND_IMPACT : 0)));
    writer_.put(BAND_LAYOUT);
    writer_.put(status.learned_windows);
    writer_.put(settings.learn_s);
    writer_.put(settings.fixed ? std::min(settings.learn_s, monitor::ring_windows)
                               : settings.horizon_s);
    writer_.put(status.set_size);
    writer_.put(settings.k);
    writer_.put(settings.quantile);
    for (const float floor : settings.floor) {
        writer_.put(floor);
    }
    writer_.put(uint32_t{0});  // adoptions, stage B
    writer_.put(uint32_t{0});  // reference age, stage C
    finish();
}

// 60 bytes per channel.
void Builder::band_channel(const monitor::Status &status, uint8_t channel)
{
    const monitor::Channel &c = status.channel[channel];
    const float nan = std::numeric_limits<float>::quiet_NaN();
    begin(Type::status, status.window_first, status.window_done_us);
    writer_.put(STATUS_BAND_CHANNEL);
    writer_.put(channel);
    writer_.put(c.verdict);
    writer_.put(HEALTH_NONE);
    for (const float value :
         {c.on, c.off, c.drop_off, c.drop_on, c.center, c.spread, c.lo, c.hi, nan, nan}) {
        writer_.put(value);
    }
    writer_.put(uint32_t{0});  // pending windows, stage B
    // Rule B, zero while it is off: body lines, cluster size, run and longest learned run.
    const bool impact = status.settings.impact_z > 0;
    writer_.put(impact ? c.body_on : 0.0f);
    writer_.put(impact ? c.body_off : 0.0f);
    writer_.put(
        static_cast<uint16_t>(impact ? std::min<uint32_t>(c.cluster.members, UINT16_MAX) : 0));
    writer_.put(impact ? c.run.run : uint8_t{0});
    writer_.put(impact ? c.run.longest : uint8_t{0});
    finish();
}

void Builder::error(std::string_view message)
{
    begin(Type::error, 0, now());
    writer_.bytes(message.data(), message.size());
    finish();
}

void Builder::begin(Type type, uint64_t sample_index, uint64_t timestamp_us)
{
    type_ = type;
    final_ = false;
    size_ = 0;
    writer_.begin(type, {config_number_, sequence_++, sample_index, timestamp_us});
}

void Builder::finish()
{
    size_ = writer_.finish();
    // Every frame is sized at compile time. An overflow is a programming error.
    assert(size_ != 0);
}

}  // namespace frames
