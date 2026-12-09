#include "frame_builder.hpp"

#include <cassert>

#include "esp_timer.h"

namespace frames {
namespace {

constexpr uint8_t RAW_STREAM_SENSOR = 0;
constexpr uint8_t RAW_STREAM_EVENT = 1;  // 10 kHz counts around an event
constexpr uint8_t SPECTRUM_AMPLITUDE = 0;
constexpr uint8_t STATUS_FINAL = 1;
constexpr uint8_t STATUS_BASELINE = 2;  // never combined with STATUS_FINAL
constexpr uint8_t BASELINE_RHYTHM = 1;  // impact rhythm mode: only RMS triggers per window
constexpr uint8_t BASELINE_DROP = 2;    // drops below the baseline trigger too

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
    writer_.put(capture::full_scale_g);
    writer_.put(capture::frequency_trim());
    writer_.put(capture::nominal_rate_hz);
    writer_.put(processing::output_rate_hz);
    writer_.put(processing::window_samples);
    writer_.put(static_cast<uint16_t>(processing::fft_size));
    writer_.put(static_cast<uint16_t>(processing::fft_hop));
    writer_.put(monitoring ? uint32_t{0} : config.spectrum_interval_s);
    writer_.put(processing::m_s2_per_count);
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
    writer_.put(result.watermark_interrupts);
    writer_.bytes(diagnostic.data(), diagnostic.size());
    finish();
    final_ = true;
}

// Fits the STATUS body limit of older parsers: at least 41 bytes (capture_xyz.py), at most
// 104 bytes (XYZ Live). Both ignore a STATUS frame without the final flag.
void Builder::baseline(const monitor::Status &status)
{
    begin(Type::status, status.window_first, status.window_done_us);
    writer_.put(STATUS_BASELINE);
    writer_.put(static_cast<uint8_t>(status.phase));
    writer_.put(status.minutes);
    writer_.put(status.learned_windows);
    writer_.put(status.settings.learn_s);
    writer_.put(status.settings.k);
    for (const float floor : status.settings.floor) {
        writer_.put(floor);
    }
    for (const auto &channel : status.channel) {
        writer_.put(channel.median);
        writer_.put(channel.mad);
    }
    writer_.put(static_cast<uint8_t>((status.settings.rhythm_threshold > 0 ? BASELINE_RHYTHM : 0) |
                                     (status.settings.drop ? BASELINE_DROP : 0)));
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
