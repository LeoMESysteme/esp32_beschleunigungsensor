#include "cycle_record.hpp"

#include <bit>
#include <cmath>
#include <type_traits>

#include "frames.hpp"

namespace cycle {
namespace {

// Big-endian reader over one payload.
class Reader {
public:
    Reader(const uint8_t *data, size_t size) : data_(data), size_(size) {}

    bool ok() const
    {
        return ok_;
    }
    size_t offset() const
    {
        return offset_;
    }

    template <typename T>
    T get()
    {
        if constexpr (std::is_same_v<T, float>) {
            return std::bit_cast<float>(get<uint32_t>());
        } else {
            using U = std::make_unsigned_t<T>;
            if (offset_ + sizeof(U) > size_) {
                ok_ = false;
                return T{};
            }
            U bits = 0;
            for (size_t byte = 0; byte < sizeof(U); ++byte) {
                bits = static_cast<U>((bits << 8) | data_[offset_++]);
            }
            return static_cast<T>(bits);
        }
    }

    void skip(size_t bytes)
    {
        if (offset_ + bytes > size_) {
            ok_ = false;
            return;
        }
        offset_ += bytes;
    }

private:
    const uint8_t *data_;
    size_t size_;
    size_t offset_ = 0;
    bool ok_ = true;
};

// Scaled, saturating integers for the compact status. The largest value is the marker for
// "not available".
uint16_t scaled_u16(float value, float step)
{
    if (!std::isfinite(value)) {
        return 0xFFFF;
    }
    const float scaled = std::round(value / step);
    if (scaled <= 0.0f) {
        return 0;
    }
    return scaled >= 65534.0f ? 65534 : static_cast<uint16_t>(scaled);
}

int16_t scaled_i16(float value, float step)
{
    if (!std::isfinite(value)) {
        return 0x7FFF;
    }
    const float scaled = std::round(value / step);
    if (scaled <= -32768.0f) {
        return -32768;
    }
    return scaled >= 32766.0f ? 32766 : static_cast<int16_t>(scaled);
}

}  // namespace

size_t encode_frame(const Result &r, uint8_t *buffer, size_t capacity)
{
    frames::Writer w(buffer, capacity);
    w.begin(frames::Type::cycle, {r.config_number, r.sequence, r.first_index, r.done_us});

    // A. Identity, window and quality.
    w.put(layout_version);
    w.put(static_cast<uint8_t>(r.kind));
    w.put(static_cast<uint16_t>(fixed_body_bytes));
    w.put(r.flags);
    w.put(r.algorithm);
    w.put(r.node_id);
    w.put(r.firmware_version);
    w.put(r.boot_id);
    w.put(r.cycle_number);
    w.put(r.config_id);
    w.put(r.utc_s);
    w.put(r.utc_age_s);
    w.put(r.window_samples);
    w.put(r.sensor_rate_hz);
    w.put(r.fft_size);
    w.put(r.velocity_fft_size);
    w.put(r.range_g);
    w.put(r.quality);
    w.put(r.clipped_samples);
    w.put(r.lost_blocks);
    w.put(r.bus_errors);

    // B. Operating state.
    w.put(r.speed_rpm);
    w.put(r.speed_variation_pct);
    w.put(r.load);
    w.put(r.load_unit);
    w.put(r.operating_state);
    w.put(r.state_map_version);
    w.put(r.temperature_c);
    w.put(r.battery_mv);
    w.put(r.state_of_charge);
    w.put(static_cast<uint8_t>(0));

    // C. Features per axis.
    for (const AxisFeatures &a : r.axis) {
        w.put(a.mean);
        w.put(a.rms);
        w.put(a.peak);
        w.put(a.crest);
        w.put(a.kurtosis);
        w.put(a.velocity_rms_mm_s);
    }
    // D. Spectrum summary.
    for (const AxisFeatures &a : r.axis) {
        w.put(a.strongest_bin);
        w.put(a.strongest_amplitude);
    }
    w.put(r.segments);

    // E. Health reference.
    w.put(r.health_status);
    w.put(static_cast<uint8_t>(0));
    w.put(r.notice_mask);
    w.put(r.reference_revision);
    w.put(r.baseline_revision);
    for (float value : r.deviation) {
        w.put(value);
    }

    // F. Envelope, bearing and verdict.
    w.put(r.carrier_low_hz);
    w.put(r.carrier_high_hz);
    w.put(r.envelope_rms);
    w.put(r.repetition_hz);
    w.put(r.evidence);
    w.put(r.verdict);
    w.put(static_cast<uint16_t>(0));

    // G. Bands.
    const size_t count = r.bands.count <= max_bands ? r.bands.count : max_bands;
    w.put(r.bands.id);
    w.put(static_cast<uint8_t>(count));
    for (size_t edge = 0; edge <= count; ++edge) {
        w.put(r.bands.edges_hz[edge]);
    }
    for (const auto &axis : r.band_rms) {
        for (size_t band = 0; band < count; ++band) {
            w.put(axis[band]);
        }
    }
    return w.finish();
}

DecodeError decode_frame(const uint8_t *frame, size_t size, Result &out)
{
    if (size < frames::envelope_bytes + frames::header_bytes || frame[0] != frames::prefix ||
        frame[size - 1] != frames::suffix) {
        return DecodeError::envelope;
    }
    const size_t payload = (static_cast<size_t>(frame[2]) << 8) | frame[3];
    if (payload + frames::envelope_bytes != size) {
        return DecodeError::envelope;
    }
    const uint16_t crc = static_cast<uint16_t>((frame[size - 3] << 8) | frame[size - 2]);
    if (frames::crc16(frame + 1, size - 4) != crc) {
        return DecodeError::crc;
    }
    if (frame[1] != static_cast<uint8_t>(frames::Type::cycle)) {
        return DecodeError::type;
    }
    Reader in(frame + 4, payload);
    Result r{};
    r.config_number = in.get<uint32_t>();
    r.sequence = in.get<uint32_t>();
    r.first_index = in.get<uint64_t>();
    r.done_us = in.get<uint64_t>();

    const size_t body_start = in.offset();
    if (in.get<uint8_t>() != layout_version) {
        return DecodeError::layout;
    }
    r.kind = static_cast<Kind>(in.get<uint8_t>());
    const uint16_t fixed = in.get<uint16_t>();
    if (fixed < fixed_body_bytes) {
        return DecodeError::layout;
    }
    r.flags = in.get<uint16_t>();
    r.algorithm = in.get<uint16_t>();
    r.node_id = in.get<uint32_t>();
    r.firmware_version = in.get<uint32_t>();
    r.boot_id = in.get<uint32_t>();
    r.cycle_number = in.get<uint32_t>();
    r.config_id = in.get<uint32_t>();
    r.utc_s = in.get<uint32_t>();
    r.utc_age_s = in.get<uint32_t>();
    r.window_samples = in.get<uint32_t>();
    r.sensor_rate_hz = in.get<float>();
    r.fft_size = in.get<uint16_t>();
    r.velocity_fft_size = in.get<uint16_t>();
    r.range_g = in.get<uint8_t>();
    r.quality = in.get<uint8_t>();
    r.clipped_samples = in.get<uint16_t>();
    r.lost_blocks = in.get<uint16_t>();
    r.bus_errors = in.get<uint16_t>();

    r.speed_rpm = in.get<float>();
    r.speed_variation_pct = in.get<float>();
    r.load = in.get<float>();
    r.load_unit = in.get<uint8_t>();
    r.operating_state = in.get<uint8_t>();
    r.state_map_version = in.get<uint16_t>();
    r.temperature_c = in.get<float>();
    r.battery_mv = in.get<uint16_t>();
    r.state_of_charge = in.get<uint8_t>();
    in.skip(1);

    for (AxisFeatures &a : r.axis) {
        a.mean = in.get<float>();
        a.rms = in.get<float>();
        a.peak = in.get<float>();
        a.crest = in.get<float>();
        a.kurtosis = in.get<float>();
        a.velocity_rms_mm_s = in.get<float>();
    }
    for (AxisFeatures &a : r.axis) {
        a.strongest_bin = in.get<uint16_t>();
        a.strongest_amplitude = in.get<float>();
    }
    r.segments = in.get<uint16_t>();

    r.health_status = in.get<uint8_t>();
    in.skip(1);
    r.notice_mask = in.get<uint16_t>();
    r.reference_revision = in.get<uint32_t>();
    r.baseline_revision = in.get<uint32_t>();
    for (float &value : r.deviation) {
        value = in.get<float>();
    }

    r.carrier_low_hz = in.get<uint16_t>();
    r.carrier_high_hz = in.get<uint16_t>();
    r.envelope_rms = in.get<float>();
    r.repetition_hz = in.get<float>();
    r.evidence = in.get<uint8_t>();
    r.verdict = in.get<uint8_t>();
    in.skip(2);
    if (!in.ok() || in.offset() - body_start != fixed_body_bytes) {
        return DecodeError::length;
    }
    // Fields a later layout adds to the fixed part come before the bands.
    in.skip(fixed - fixed_body_bytes);

    r.bands.id = in.get<uint8_t>();
    r.bands.count = in.get<uint8_t>();
    for (auto &axis : r.band_rms) {
        axis.fill(not_available);
    }
    if (r.bands.count > max_bands) {
        return DecodeError::length;
    }
    for (size_t edge = 0; edge <= r.bands.count; ++edge) {
        r.bands.edges_hz[edge] = in.get<uint16_t>();
    }
    for (auto &axis : r.band_rms) {
        for (size_t band = 0; band < r.bands.count; ++band) {
            axis[band] = in.get<float>();
        }
    }
    if (!in.ok()) {
        return DecodeError::length;
    }
    out = r;
    return DecodeError::none;
}

std::array<uint8_t, status_bytes> encode_status(const Result &r)
{
    std::array<uint8_t, status_bytes> out{};
    size_t size = 0;
    auto put8 = [&](uint8_t v) { out[size++] = v; };
    auto put16 = [&](uint16_t v) {
        put8(static_cast<uint8_t>(v >> 8));
        put8(static_cast<uint8_t>(v));
    };
    auto put32 = [&](uint32_t v) {
        put16(static_cast<uint16_t>(v >> 16));
        put16(static_cast<uint16_t>(v));
    };

    float largest = not_available;
    for (float value : r.deviation) {
        if (std::isfinite(value) && !(std::fabs(value) <= std::fabs(largest))) {
            largest = value;
        }
    }

    put8(layout_version);
    put8(r.verdict);
    put16(r.flags);
    put16(static_cast<uint16_t>(r.cycle_number));
    put8(r.operating_state);
    put8(r.quality);
    put16(scaled_u16(r.speed_rpm, 0.2f));
    put16(static_cast<uint16_t>(scaled_i16(r.load, 0.01f)));
    put8(r.state_of_charge);
    for (const AxisFeatures &a : r.axis) {
        put16(scaled_u16(a.velocity_rms_mm_s, 0.01f));
    }
    for (const AxisFeatures &a : r.axis) {
        put16(scaled_u16(a.rms, 0.01f));
    }
    for (const AxisFeatures &a : r.axis) {
        put16(scaled_u16(a.peak, 0.01f));
    }
    for (const AxisFeatures &a : r.axis) {
        put16(scaled_u16(a.kurtosis, 0.01f));
    }
    put16(scaled_u16(r.envelope_rms, 0.001f));
    put16(static_cast<uint16_t>(scaled_i16(largest * 100.0f, 0.1f)));
    put32(r.config_id);
    return out;
}

}  // namespace cycle
