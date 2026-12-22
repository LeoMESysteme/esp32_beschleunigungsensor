#include "cycle_record.hpp"

#include <bit>
#include <bitset>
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

// Every value that is not finite goes out as the same NaN.
float wire(float value)
{
    return std::isfinite(value) ? value : not_available;
}

void put_bearing(frames::Writer &w, const BearingSection &b)
{
    const size_t axes = b.axis_count <= b.axes.size() ? b.axis_count : b.axes.size();
    w.put(section_id::bearing);
    w.put(bearing_section_version);
    w.put(static_cast<uint16_t>(bearing_section_bytes(axes) - section_header_bytes));

    w.put(static_cast<uint8_t>(bearing_head_bytes));
    w.put(static_cast<uint8_t>(bearing_axis_bytes));
    w.put(static_cast<uint8_t>(bearing_line_bytes));
    w.put(static_cast<uint8_t>(axes));
    w.put(static_cast<uint8_t>(bearing_components));
    w.put(b.number);
    w.put(b.method);
    w.put(b.rules_revision);
    w.put(b.pulses_per_rev);
    w.put(b.rolling_elements);
    w.put(b.band_low_hz);
    w.put(b.band_high_hz);
    w.put(static_cast<uint16_t>(0));
    w.put(wire(b.ball_mm));
    w.put(wire(b.pitch_mm));
    w.put(wire(b.angle_deg));
    for (size_t i = 0; i < axes; ++i) {
        const BearingAxis &a = b.axes[i];
        w.put(a.axis);
        w.put(a.state);
        w.put(a.reason);
        w.put(a.signal_problems);
        w.put(a.revolutions);
        w.put(a.repaired_pulses);
        for (size_t component = 0; component < bearing_components; ++component) {
            const BearingLine &line = a.lines[component];
            w.put(static_cast<uint8_t>(component));
            w.put(line.status);
            w.put(line.owner);
            w.put(line.confidence_pct);
            w.put(wire(line.order));
            w.put(wire(line.score_db));
        }
    }
}

// The rules a reader enforces: every section with its own number, every axis once and known.
bool valid_bearings(const Result &r)
{
    std::bitset<256> numbers;
    for (size_t i = 0; i < r.bearing_count && i < max_bearings; ++i) {
        const BearingSection &b = r.bearings[i];
        if (b.axis_count == 0) {
            continue;  // not sent
        }
        if (b.axis_count > b.axes.size() || numbers.test(b.number)) {
            return false;
        }
        numbers.set(b.number);
        unsigned seen = 0;
        for (size_t a = 0; a < b.axis_count; ++a) {
            if (b.axes[a].axis >= b.axes.size() || (seen & (1U << b.axes[a].axis)) != 0) {
                return false;
            }
            seen |= 1U << b.axes[a].axis;
        }
    }
    return true;
}

// Decodes the data of a bearing section, version 1. `size` is its length.
bool get_bearing(Reader &in, size_t size, BearingSection &b)
{
    const size_t head = in.get<uint8_t>();
    const size_t axis_bytes = in.get<uint8_t>();
    const size_t line_bytes = in.get<uint8_t>();
    const size_t axes = in.get<uint8_t>();
    const size_t lines = in.get<uint8_t>();
    if (!in.ok() || head < bearing_head_bytes || axis_bytes < bearing_axis_bytes ||
        line_bytes < bearing_line_bytes || axes == 0 || axes > b.axes.size() ||
        size != head + axes * (axis_bytes + lines * line_bytes)) {
        return false;
    }
    b.number = in.get<uint8_t>();
    b.method = in.get<uint16_t>();
    b.rules_revision = in.get<uint16_t>();
    b.pulses_per_rev = in.get<uint16_t>();
    b.rolling_elements = in.get<uint16_t>();
    b.band_low_hz = in.get<uint16_t>();
    b.band_high_hz = in.get<uint16_t>();
    in.skip(2);
    b.ball_mm = in.get<float>();
    b.pitch_mm = in.get<float>();
    b.angle_deg = in.get<float>();
    in.skip(head - bearing_head_bytes);
    b.axis_count = static_cast<uint8_t>(axes);
    unsigned seen = 0;
    for (size_t i = 0; i < axes; ++i) {
        BearingAxis &a = b.axes[i];
        a.axis = in.get<uint8_t>();
        if (a.axis >= b.axes.size() || (seen & (1U << a.axis)) != 0) {
            return false;
        }
        seen |= 1U << a.axis;
        a.state = in.get<uint8_t>();
        a.reason = in.get<uint8_t>();
        a.signal_problems = in.get<uint8_t>();
        a.revolutions = in.get<uint16_t>();
        a.repaired_pulses = in.get<uint16_t>();
        in.skip(axis_bytes - bearing_axis_bytes);
        for (size_t n = 0; n < lines; ++n) {
            const uint8_t component = in.get<uint8_t>();
            BearingLine line;
            line.status = in.get<uint8_t>();
            line.owner = in.get<uint8_t>();
            line.confidence_pct = in.get<uint8_t>();
            line.order = in.get<float>();
            line.score_db = in.get<float>();
            in.skip(line_bytes - bearing_line_bytes);
            if (component < bearing_components) {
                a.lines[component] = line;
            }
        }
    }
    return in.ok();
}

}  // namespace

size_t encode_frame(const Result &r, uint8_t *buffer, size_t capacity)
{
    if (!valid_bearings(r)) {
        return 0;
    }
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
    for (size_t i = 0; i < r.bearing_count && i < max_bearings; ++i) {
        if (r.bearings[i].axis_count > 0) {
            put_bearing(w, r.bearings[i]);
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

    std::bitset<256> numbers;
    while (in.offset() < payload) {
        const uint8_t id = in.get<uint8_t>();
        const uint8_t version = in.get<uint8_t>();
        const size_t length = in.get<uint16_t>();
        if (!in.ok() || length > payload - in.offset()) {
            return DecodeError::section;
        }
        if (id == section_id::bearing && version == bearing_section_version) {
            Reader section(frame + 4 + in.offset(), length);
            BearingSection bearing;
            if (!get_bearing(section, length, bearing) || numbers.test(bearing.number)) {
                return DecodeError::section;
            }
            numbers.set(bearing.number);
            if (r.bearing_count < max_bearings) {
                r.bearings[r.bearing_count++] = bearing;
            } else {
                ++r.extra_bearings;  // at most 73 sections fit into a payload
            }
        } else if (r.skipped_sections < 255) {
            ++r.skipped_sections;
        }
        in.skip(length);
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
