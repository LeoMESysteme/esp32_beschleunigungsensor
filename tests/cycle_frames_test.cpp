// Host tests of the cycle frame with its optional sections, and of the shared frame files in
// tests/fixtures/cycle_frames. scripts/cycle_reader.py checks the same files against the same
// JSON (tests/test_cycle_reader.py). Format: docs/firmware/can-edge-protocol.md.
//
//   cycle_frames_test <folder>           check
//   cycle_frames_test <folder> --write   simulate the signals and write the .bin files again
//
// All signals are simulated here. After --write, run "python tests/test_cycle_reader.py --write"
// for the JSON files and review the diff.

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <limits>
#include <map>
#include <memory>
#include <numbers>
#include <string>
#include <vector>

#include "../tools/bearing_cases.hpp"
#include "bearing.hpp"
#include "cycle.hpp"
#include "cycle_bearing.hpp"
#include "cycle_record.hpp"
#include "frames.hpp"
#include "resampler.hpp"
#include "signal_check.hpp"

namespace {

using Bytes = std::vector<uint8_t>;

constexpr double kPi = std::numbers::pi;
constexpr double kSensorHz = 80'000.0 / 3.0;
constexpr size_t kBody = 4 + frames::header_bytes;                  // frame offset of the body
constexpr size_t kSections = kBody + cycle::fixed_body_bytes + 60;  // with the band set machine
constexpr float kNan = std::numeric_limits<float>::quiet_NaN();
constexpr float kInf = std::numeric_limits<float>::infinity();

int checks = 0;
int failures = 0;

void check(bool ok, const std::string &what)
{
    ++checks;
    if (!ok) {
        ++failures;
        std::printf("FAILED: %s\n", what.c_str());
    }
}

// ---------------------------------------------------------------------------------------------
// Frames as bytes.

Bytes encode(const cycle::Result &r)
{
    Bytes out(cycle::max_frame_bytes);
    out.resize(cycle::encode_frame(r, out.data(), out.size()));
    return out;
}

cycle::DecodeError decode(const Bytes &f, cycle::Result &out)
{
    return cycle::decode_frame(f.data(), f.size(), out);
}

// Sets the length field and the CRC after an edit of the payload.
void reseal(Bytes &f)
{
    const size_t payload = f.size() - frames::envelope_bytes;
    f[2] = static_cast<uint8_t>(payload >> 8);
    f[3] = static_cast<uint8_t>(payload);
    const uint16_t crc = frames::crc16(f.data() + 1, f.size() - 4);
    f[f.size() - 3] = static_cast<uint8_t>(crc >> 8);
    f[f.size() - 2] = static_cast<uint8_t>(crc);
}

void insert(Bytes &f, size_t offset, const Bytes &data)
{
    f.insert(f.begin() + static_cast<std::ptrdiff_t>(offset), data.begin(), data.end());
}

void append(Bytes &out, const Bytes &data)
{
    out.insert(out.end(), data.begin(), data.end());
}

void set_u16(Bytes &f, size_t offset, size_t value)
{
    f[offset] = static_cast<uint8_t>(value >> 8);
    f[offset + 1] = static_cast<uint8_t>(value);
}

// ---------------------------------------------------------------------------------------------
// Simulated machine: shaft, gear mesh, noise and one bearing fault, seen by three axes.

struct Machine {
    double rpm = 1500.0;
    double fault_order = 0.0;  // impacts per revolution, 0 for a healthy bearing
    double cage_order = 0.0;   // strength follows this order, for a rolling element
    std::array<double, 3> impact_g{};
    double blow_g = 0.0;  // one blow against the housing in the middle of the window
    bool pulses = true;
};

constexpr uint8_t kRange = 8;
constexpr double kCountG = 0.000244;
const bearing::Config kBearing{{9, 7.94, 39.04, 0.0}, 1, 2'000.0, 4'000.0, 600.0, 3'000.0};

struct Measured {
    cycle::Result result;
    std::array<signal_check::Report, 3> reports;
    std::array<std::vector<float>, 3> samples_g;
    std::vector<double> pulses;
};

Measured measure(const Machine &m, uint32_t seed)
{
    const auto processor = std::make_unique<cycle::Processor>();
    const float scale = static_cast<float>(kCountG * 9.80665);
    processor->begin(scale);
    const uint32_t window = processor->config().window_samples;
    const uint32_t preroll = processor->config().preroll_outputs;
    const double turns_per_s = m.rpm / 60.0;

    processing::Resampler resampler;
    resampler.reset();
    Measured out;
    const auto uniform = [&seed] {
        seed = seed * 1664525U + 1013904223U;
        return static_cast<double>(seed >> 8) / 8388608.0 - 1.0;
    };
    const double start_s = preroll / 10'000.0;
    const double blow_s = start_s + 5.0;
    std::array<std::array<int16_t, 3>, 64> block;
    size_t sample = 0;
    while (!processor->complete()) {
        for (auto &xyz : block) {
            const double t = static_cast<double>(sample++) / kSensorHz;
            const double turns = turns_per_s * t;
            double impact = 0.0;
            if (m.fault_order > 0.0) {
                const double hits = turns * m.fault_order;
                const double since = (hits - std::floor(hits)) / (m.fault_order * turns_per_s);
                const double zone =
                    m.cage_order > 0.0 ? 0.6 + 0.4 * std::cos(2 * kPi * turns * m.cage_order) : 1.0;
                impact = zone * std::exp(-since * 900.0) * std::sin(2 * kPi * 3'000.0 * since);
            }
            double blow = 0.0;
            if (m.blow_g > 0.0 && t >= blow_s) {
                const double since = t - blow_s;
                blow = m.blow_g * std::exp(-since * 60.0) * std::sin(2 * kPi * 180.0 * since);
            }
            for (size_t axis = 0; axis < 3; ++axis) {
                const double phase = 0.7 * static_cast<double>(axis);
                const double g = (axis == 2 ? 1.0 : 0.0) +
                                 0.05 * std::sin(2 * kPi * turns + phase) +
                                 0.02 * std::sin(2 * kPi * 17.0 * turns + phase) +
                                 0.02 * uniform() + m.impact_g[axis] * impact + blow;
                xyz[axis] =
                    static_cast<int16_t>(std::clamp(std::lround(g / kCountG), -32'768L, 32'767L));
            }
            std::array<float, 3> output;
            if (resampler.push({static_cast<float>(xyz[0]), static_cast<float>(xyz[1]),
                                static_cast<float>(xyz[2])},
                               output, processing::PlainDot{}) &&
                resampler.outputs() > preroll && out.samples_g[0].size() < window) {
                for (size_t axis = 0; axis < 3; ++axis) {
                    out.samples_g[axis].push_back(output[axis] * static_cast<float>(kCountG));
                }
            }
        }
        processor->feed(block.data(), block.size());
    }
    processor->finish(out.result);
    for (size_t axis = 0; axis < 3; ++axis) {
        out.reports[axis] = processor->signal_report(axis);
    }
    if (m.pulses) {
        for (double turn = std::ceil(turns_per_s * start_s);; turn += 1.0) {
            const double t = turn / turns_per_s - start_s;
            if (t > window / 10'000.0) {
                break;
            }
            out.pulses.push_back(t);
        }
    }
    return out;
}

void diagnose(Measured &m, std::initializer_list<uint8_t> axes)
{
    bearing_cases::Buffers buffers;
    cycle::Result &r = m.result;
    cycle::BearingSection section = cycle::make_bearing(kBearing);
    for (const uint8_t axis : axes) {
        const bearing::Result d = bearing::diagnose(m.reports[axis].problems, m.samples_g[axis],
                                                    m.pulses, kBearing, buffers.work());
        check(cycle::add_axis(section, axis, d), "axis added");
        if (d.state != bearing::State::kInvalid) {
            r.speed_rpm = static_cast<float>(d.speed_rpm);
            r.speed_variation_pct = 0.0f;
            r.flags |= cycle::flag::speed_valid | cycle::flag::state_steady;
        }
    }
    r.bearings[r.bearing_count++] = section;
}

// Identity, time and operating state are assigned, not simulated.
void identify(cycle::Result &r, uint32_t cycle_number)
{
    r.sequence = 0;
    r.done_us = 13'204'518;
    r.flags |= cycle::flag::utc_valid;
    r.node_id = 0x1A2B3C4D;
    r.firmware_version = (0U << 16) | (9U << 8) | 2U;
    r.boot_id = 0x5EED0001;
    r.cycle_number = cycle_number;
    r.config_id = 17;
    r.utc_s = 1'797'933'600 + 600 * cycle_number;  // 2026-12-22T10:00:00Z + cycles
    r.utc_age_s = 3'600;
    r.range_g = kRange;
    r.temperature_c = 31.5f;
    r.battery_mv = 3'712;
    r.state_of_charge = 78;
    r.operating_state = 1;
    r.state_map_version = 1;
}

cycle::Result normal_cycle(uint32_t number)
{
    Measured m = measure({}, 1'000 + number);
    identify(m.result, number);
    m.result.speed_rpm = 1500.0f;
    m.result.speed_variation_pct = 0.0f;
    m.result.flags |= cycle::flag::speed_valid | cycle::flag::state_steady;
    m.result.verdict = 2;
    return m.result;
}

cycle::Result bearing_cycle()
{
    std::array<double, bearing::kComponents> orders{};
    check(bearing::fault_orders(kBearing.geometry, orders), "geometry of the simulation");
    Machine machine;
    machine.fault_order = orders[bearing::kBpfo];
    machine.impact_g = {0.15, 0.05, 0.05};
    Measured m = measure(machine, 7);
    identify(m.result, 43);
    diagnose(m, {0});
    // The health reference does not run on the node yet: assigned values.
    m.result.flags |= cycle::flag::health_reference;
    m.result.health_status = 3;
    m.result.notice_mask = 0b10;
    m.result.reference_revision = 3;
    m.result.baseline_revision = 11;
    m.result.deviation = {0.06f, 0.31f, 0.12f, 0.02f, 0.04f, -0.01f, 0.03f, 0.05f, 0.0f};
    m.result.verdict = 4;
    return m.result;
}

cycle::Result hint_cycle()
{
    std::array<double, bearing::kComponents> orders{};
    bearing::fault_orders(kBearing.geometry, orders);
    Machine machine;
    machine.fault_order = 2.0 * orders[bearing::kBsf];
    machine.cage_order = orders[bearing::kFtf];
    machine.impact_g = {0.2, 0.15, 0.0};
    Measured m = measure(machine, 8);
    identify(m.result, 44);
    diagnose(m, {0, 1, 2});
    m.result.verdict = 2;
    return m.result;
}

cycle::Result rejected_cycle()
{
    Machine machine;
    machine.blow_g = 14.0;
    Measured m = measure(machine, 9);
    identify(m.result, 45);
    // The pulses are fine, only the vibration signal is not.
    m.result.speed_rpm = 1500.0f;
    m.result.speed_variation_pct = 0.0f;
    m.result.flags |= cycle::flag::speed_valid | cycle::flag::state_steady;
    diagnose(m, {0});
    m.result.verdict = 0;
    return m.result;
}

cycle::Result no_speed_cycle()
{
    Machine machine;
    machine.pulses = false;
    Measured m = measure(machine, 10);
    identify(m.result, 46);
    diagnose(m, {0});
    // This node has never had the time: its own clock since power-on.
    m.result.flags &= static_cast<uint16_t>(~cycle::flag::utc_valid);
    m.result.utc_s = 27'660;
    m.result.utc_age_s = 0xFFFFFFFF;
    m.result.operating_state = 255;
    return m.result;
}

// ---------------------------------------------------------------------------------------------
// Frames of a later node and damaged streams, built from the bytes.

Bytes future_frame()
{
    Bytes f = encode(bearing_cycle());
    // From the back: a later version of the bearing section and two unknown sections.
    const Bytes later = {1, 2, 0, 5, 9, 9, 9, 9, 9};
    const Bytes unknown = {200, 1, 0, 6, 0xAA, 0xE7, 0x01, 0x40, 0x85, 0x00};
    const Bytes empty = {60, 1, 0, 0};
    insert(f, f.size() - 3, later);
    insert(f, f.size() - 3, unknown);
    insert(f, f.size() - 3, empty);
    // The known section grows: 4 more bytes in the head and in the axis, 2 in every line and a
    // fifth line with the unknown component 4.
    const size_t data = kSections + cycle::section_header_bytes;
    const size_t lines = data + cycle::bearing_head_bytes + cycle::bearing_axis_bytes;
    insert(f, lines + 4 * cycle::bearing_line_bytes,
           {4, 1, 255, 0, 0x40, 0x20, 0, 0, 0x40, 0x80, 0, 0, 0xEE, 0xEE});
    for (size_t line = 4; line-- > 0;) {
        insert(f, lines + (line + 1) * cycle::bearing_line_bytes, {0xEE, 0xEE});
    }
    insert(f, lines, {0xEE, 0xEE, 0xEE, 0xEE});
    insert(f, data + cycle::bearing_head_bytes, {0xEE, 0xEE, 0xEE, 0xEE});
    f[data + 0] = 36;
    f[data + 1] = 12;
    f[data + 2] = 14;
    f[data + 4] = 5;
    set_u16(f, kSections + 2, 36 + 12 + 5 * 14);
    // Two more fields of 4 bytes in the fixed part, and codes no reader of today knows.
    insert(f, kBody + cycle::fixed_body_bytes, {1, 2, 3, 4, 5, 6, 7, 8});
    set_u16(f, kBody + 2, cycle::fixed_body_bytes + 8);
    f[kBody + 4] |= 0x40;  // flag bit 14
    f[kBody + 233] = 9;    // verdict
    reseal(f);
    return f;
}

// The bearing section of the test frame "bearing" under another number.
Bytes numbered_section(const Bytes &bearing, uint8_t number)
{
    Bytes section(bearing.begin() + static_cast<std::ptrdiff_t>(kSections), bearing.end() - 3);
    section[cycle::section_header_bytes + 5] = number;
    return section;
}

// A frame with a correct CRC and further sections at the end.
Bytes with_sections(const Bytes &frame, const std::vector<Bytes> &sections, uint8_t cycle_number)
{
    Bytes f = frame;
    for (const Bytes &section : sections) {
        insert(f, f.size() - 3, section);
    }
    f[kBody + 23] = cycle_number;
    reseal(f);
    return f;
}

// Frames with a correct CRC that every reader has to refuse, and a good one after them.
Bytes refused_frames(const Bytes &normal, const Bytes &bearing)
{
    Bytes later_layout = with_sections(normal, {}, 50);
    later_layout[kBody] = 2;
    reseal(later_layout);
    Bytes broken_section = numbered_section(bearing, 2);
    broken_section[cycle::section_header_bytes + 3] = 9;  // nine axes
    Bytes no_identity(normal.begin(), normal.begin() + 4 + 47);
    no_identity.insert(no_identity.end(), {0, 0, frames::suffix});
    reseal(no_identity);

    Bytes out = later_layout;
    append(out, with_sections(bearing, {numbered_section(bearing, 0)}, 51));
    append(out, with_sections(bearing, {numbered_section(bearing, 1), broken_section}, 52));
    append(out, no_identity);
    append(out, normal);
    return out;
}

struct File {
    const char *name;
    Bytes bytes;
};

std::vector<File> simulate()
{
    const Bytes normal = encode(normal_cycle(42));
    const Bytes bearing = encode(bearing_cycle());

    Bytes damaged = bearing;
    damaged[200] ^= 0x10;
    append(damaged, normal);

    // A reader joins in the middle of a frame; two whole frames follow.
    cycle::Result second = normal_cycle(47);
    second.sequence = 1;
    Bytes split(bearing.end() - 57, bearing.end());
    append(split, normal);
    append(split, encode(second));

    cycle::Result skipped = normal_cycle(48);
    skipped.speed_rpm = 0.0f;
    skipped.flags &= static_cast<uint16_t>(~cycle::flag::state_steady);
    cycle::mark_not_measured(skipped, false);
    cycle::Result failed = skipped;
    failed.sequence = 1;
    failed.cycle_number = 49;
    failed.utc_s += 600;
    failed.speed_rpm = 1500.0f;
    cycle::mark_not_measured(failed, true);
    failed.verdict = 0;
    Bytes missing = encode(skipped);
    append(missing, encode(failed));

    return {
        {"normal", normal},
        {"bearing", bearing},
        {"bearing-hint", encode(hint_cycle())},
        {"rejected", encode(rejected_cycle())},
        {"no-speed", encode(no_speed_cycle())},
        {"not-measured", missing},
        {"future", future_frame()},
        {"damaged-crc", damaged},
        {"split-reads", split},
        {"three-bearings",
         with_sections(bearing, {numbered_section(bearing, 1), numbered_section(bearing, 7)}, 43)},
        {"refused", refused_frames(normal, bearing)},
    };
}

// ---------------------------------------------------------------------------------------------
// Expected JSON: flattened to path -> value.

struct Value {
    enum Kind { text, number, real, boolean, null } kind = null;
    std::string s;
    float f = 0.0f;
};
using Flat = std::map<std::string, Value>;

class Json {
public:
    Json(const std::string &text, Flat &out) : t_(text), out_(out) {}
    bool parse()
    {
        return value("") && (space(), at_ == t_.size());
    }

private:
    void space()
    {
        while (at_ < t_.size() && std::strchr(" \r\n\t", t_[at_]) != nullptr) {
            ++at_;
        }
    }
    bool take(char c)
    {
        space();
        if (at_ < t_.size() && t_[at_] == c) {
            ++at_;
            return true;
        }
        return false;
    }
    bool string(std::string &s)
    {
        if (!take('"')) {
            return false;
        }
        while (at_ < t_.size() && t_[at_] != '"') {
            s += t_[at_++];  // the files hold no escapes
        }
        return take('"');
    }
    bool value(const std::string &path)
    {
        if (take('{')) {
            if (take('}')) {
                return true;
            }
            do {
                std::string key;
                if (!string(key) || !take(':') || !value(path.empty() ? key : path + "." + key)) {
                    return false;
                }
            } while (take(','));
            return take('}');
        }
        if (take('[')) {
            size_t count = 0;
            if (!take(']')) {
                do {
                    if (!value(path + "[" + std::to_string(count++) + "]")) {
                        return false;
                    }
                } while (take(','));
                if (!take(']')) {
                    return false;
                }
            }
            out_[path + ".length"] = {Value::number, std::to_string(count), 0.0f};
            return true;
        }
        Value v;
        space();
        if (at_ < t_.size() && t_[at_] == '"') {
            v.kind = Value::text;
            if (!string(v.s)) {
                return false;
            }
        } else {
            while (at_ < t_.size() && std::strchr(",]} \r\n\t", t_[at_]) == nullptr) {
                v.s += t_[at_++];
            }
            if (v.s == "null") {
                v = {};
            } else if (v.s == "true" || v.s == "false") {
                v.kind = Value::boolean;
            } else {
                v.kind = Value::number;
            }
        }
        out_[path] = v;
        return true;
    }

    const std::string &t_;
    Flat &out_;
    size_t at_ = 0;
};

// The decoded record under the names of the JSON. The tables repeat the documentation on
// purpose, so an error in one of the two readers shows.
class Flattener {
public:
    Flattener(Flat &out, std::string prefix) : out_(out), prefix_(std::move(prefix)) {}

    void frame(const cycle::Result &r)
    {
        number("header.config_number", r.config_number);
        number("header.sequence", r.sequence);
        number("header.first_index", r.first_index);
        number("header.done_us", r.done_us);
        number("layout", 1);
        name("kind", static_cast<uint8_t>(r.kind), {"interval", "shadow", "command", "replay"});
        bits("flags", r.flags,
             {"utc_valid", "rate_measured", "speed_valid", "load_valid", "state_steady",
              "health_reference", "learning", "envelope_valid", "window_short"});
        number("algorithm", r.algorithm);
        text("node", hex(r.node_id));
        text("firmware", std::to_string(r.firmware_version >> 16) + "." +
                             std::to_string((r.firmware_version >> 8) & 0xFF) + "." +
                             std::to_string(r.firmware_version & 0xFF));
        text("boot", hex(r.boot_id));
        number("cycle", r.cycle_number);
        number("config_id", r.config_id);
        time(r);

        number("window.samples", r.window_samples);
        real("window.sensor_rate_hz", r.sensor_rate_hz);
        number("window.fft_size", r.fft_size);
        number("window.velocity_fft_size", r.velocity_fft_size);
        number("window.segments", r.segments);
        number("window.range_g", r.range_g);
        bits("window.quality", r.quality, {"gap", "saturation", "capture_error"});
        number("window.clipped_samples", r.clipped_samples);
        number("window.lost_blocks", r.lost_blocks);
        number("window.bus_errors", r.bus_errors);

        real("state.speed_rpm", r.speed_rpm);
        real("state.speed_variation_pct", r.speed_variation_pct);
        real("state.load", r.load);
        name("state.load_unit", r.load_unit, {"none", "N", "kN", "N*m", "mV/V", "%"});
        unless("state.class", r.operating_state, 255);
        number("state.map_version", r.state_map_version);
        real("state.temperature_c", r.temperature_c);
        unless("state.battery_mv", r.battery_mv, 0);
        unless("state.charge_pct", r.state_of_charge, 255);

        for (size_t a = 0; a < 3; ++a) {
            const cycle::AxisFeatures &f = r.axis[a];
            const std::string base = "axes." + axes[a] + ".";
            real(base + "mean", f.mean);
            real(base + "rms", f.rms);
            real(base + "peak", f.peak);
            real(base + "crest", f.crest);
            real(base + "kurtosis", f.kurtosis);
            real(base + "velocity_rms_mm_s", f.velocity_rms_mm_s);
            number(base + "strongest_bin", f.strongest_bin);
            real(base + "strongest_amplitude", f.strongest_amplitude);
        }

        const std::vector<std::string> channels = {"x_rms", "x_peak", "x_kurtosis",
                                                   "y_rms", "y_peak", "y_kurtosis",
                                                   "z_rms", "z_peak", "z_kurtosis"};
        name("health.status", r.health_status, {"none", "learning", "normal", "notice"});
        bits("health.notices", r.notice_mask, channels);
        number("health.reference_revision", r.reference_revision);
        number("health.baseline_revision", r.baseline_revision);
        for (size_t i = 0; i < channels.size(); ++i) {
            real("health.deviation." + channels[i], r.deviation[i]);
        }
        number("envelope.low_hz", r.carrier_low_hz);
        number("envelope.high_hz", r.carrier_high_hz);
        real("envelope.rms", r.envelope_rms);
        real("envelope.repetition_hz", r.repetition_hz);
        name("envelope.evidence", r.evidence, {"none", "single_line", "harmonics", "ambiguous"});
        name("verdict", r.verdict, {"unknown", "learning", "normal", "notice", "warning", "alarm"});

        number("bands.set", r.bands.id);
        number("bands.edges_hz.length", r.bands.count + 1U);
        for (size_t edge = 0; edge <= r.bands.count; ++edge) {
            number("bands.edges_hz[" + std::to_string(edge) + "]", r.bands.edges_hz[edge]);
        }
        for (size_t a = 0; a < 3; ++a) {
            number("bands.rms." + axes[a] + ".length", r.bands.count);
            for (size_t band = 0; band < r.bands.count; ++band) {
                real("bands.rms." + axes[a] + "[" + std::to_string(band) + "]",
                     r.band_rms[a][band]);
            }
        }

        number("bearings.length", r.bearing_count + r.extra_bearings);
        for (size_t i = 0; i < r.bearing_count; ++i) {
            bearing("bearings[" + std::to_string(i) + "].", r.bearings[i]);
        }
        number("unknown_sections.length", r.skipped_sections);
    }

private:
    static std::string hex(uint32_t value)
    {
        char s[9];
        std::snprintf(s, sizeof s, "%08x", static_cast<unsigned>(value));
        return s;
    }
    void put(const std::string &path, Value v)
    {
        out_[prefix_ + path] = std::move(v);
    }
    void text(const std::string &path, const std::string &s)
    {
        put(path, {Value::text, s, 0.0f});
    }
    void number(const std::string &path, uint64_t v)
    {
        put(path, {Value::number, std::to_string(v), 0.0f});
    }
    void unless(const std::string &path, uint64_t v, uint64_t missing)
    {
        if (v == missing) {
            put(path, {});
        } else {
            number(path, v);
        }
    }
    void real(const std::string &path, float v)
    {
        put(path, std::isfinite(v) ? Value{Value::real, "", v} : Value{});
    }
    void name(const std::string &path, size_t code, const std::vector<std::string> &names)
    {
        text(path, code < names.size() ? names[code] : "code_" + std::to_string(code));
    }
    void bits(const std::string &path, unsigned mask, const std::vector<std::string> &names)
    {
        size_t count = 0;
        for (size_t bit = 0; bit < 16; ++bit) {
            if ((mask & (1U << bit)) != 0) {
                text(path + "[" + std::to_string(count++) + "]",
                     bit < names.size() ? names[bit] : "bit_" + std::to_string(bit));
            }
        }
        number(path + ".length", count);
    }
    void time(const cycle::Result &r)
    {
        const bool utc = (r.flags & cycle::flag::utc_valid) != 0;
        if (utc) {
            number("time.utc_s", r.utc_s);
            put("time.clock_s", {});
        } else {
            put("time.utc_s", {});
            unless("time.clock_s", r.utc_s, 0);
        }
        unless("time.sync_age_s", r.utc_age_s, 0xFFFFFFFF);
    }
    void bearing(const std::string &base, const cycle::BearingSection &b)
    {
        number(base + "number", b.number);
        bits(base + "method", b.method, {"shaft_locked_removed"});
        number(base + "rules_revision", b.rules_revision);
        number(base + "pulses_per_rev", b.pulses_per_rev);
        number(base + "rolling_elements", b.rolling_elements);
        number(base + "band_low_hz", b.band_low_hz);
        number(base + "band_high_hz", b.band_high_hz);
        real(base + "ball_mm", b.ball_mm);
        real(base + "pitch_mm", b.pitch_mm);
        real(base + "angle_deg", b.angle_deg);
        for (size_t i = 0; i < b.axis_count; ++i) {
            const cycle::BearingAxis &a = b.axes[i];
            const std::string axis = base + "axes." + axes[a.axis] + ".";
            name(axis + "state", a.state, {"ok", "degraded", "invalid"});
            name(axis + "reason", a.reason,
                 {"none", "geometry", "band", "acceleration", "pulse_train", "pulse_coverage",
                  "pulse_spacing", "speed_step", "revolutions", "speed_range", "configured_speed",
                  "signal", "work_buffer"});
            bits(axis + "signal_problems", a.signal_problems,
                 {"too_short", "flat", "clipped", "dropout", "low_level", "knock"});
            number(axis + "revolutions", a.revolutions);
            number(axis + "repaired_pulses", a.repaired_pulses);
            for (size_t c = 0; c < cycle::bearing_components; ++c) {
                const cycle::BearingLine &line = a.lines[c];
                const std::string l = axis + "lines." + components[c] + ".";
                name(l + "status", line.status, {"not_scored", "clear", "hint", "suspect"});
                if (line.owner == cycle::owner_none) {
                    put(l + "owner", {});
                } else if (line.owner == cycle::owner_shaft) {
                    text(l + "owner", "shaft");
                } else {
                    name(l + "owner", line.owner, components);
                }
                unless(l + "confidence_pct", line.confidence_pct, cycle::confidence_unknown);
                real(l + "order", line.order);
                real(l + "score_db", line.score_db);
            }
        }
    }

    const std::vector<std::string> axes = {"x", "y", "z"};
    const std::vector<std::string> components = {"bpfo", "bpfi", "bsf", "ftf"};
    Flat &out_;
    std::string prefix_;
};

// ---------------------------------------------------------------------------------------------
// Stream splitter as in the documentation: on an error drop the 0xAA and search on.

struct Stream {
    std::vector<Bytes> frames;
    size_t bad = 0;
    size_t discarded = 0;
};

Stream split(const Bytes &data)
{
    Stream s;
    size_t at = 0;
    while (at < data.size()) {
        if (data[at] != frames::prefix) {
            ++s.discarded;
            ++at;
            continue;
        }
        const size_t left = data.size() - at;
        size_t size = 0;
        if (left >= 4) {
            size = ((static_cast<size_t>(data[at + 2]) << 8) | data[at + 3]) + 7;
        }
        if (size == 0 || size > 4096 + 7 || size > left || data[at + size - 1] != frames::suffix ||
            frames::crc16(&data[at + 1], size - 4) !=
                ((data[at + size - 3] << 8) | data[at + size - 2])) {
            ++s.bad;
            ++s.discarded;
            ++at;
            continue;
        }
        s.frames.emplace_back(data.begin() + static_cast<std::ptrdiff_t>(at),
                              data.begin() + static_cast<std::ptrdiff_t>(at + size));
        at += size;
    }
    return s;
}

bool read_file(const std::string &path, Bytes &out)
{
    std::ifstream file(path, std::ios::binary);
    out.assign(std::istreambuf_iterator<char>(file), {});
    return static_cast<bool>(file) || file.eof();
}

bool known(const std::string &path)
{
    // The C++ reader counts these but does not keep them.
    return path.find(".unknown_sections[") == std::string::npos &&
           path.find(".lines.code_") == std::string::npos &&
           path.find(".bearings[" + std::to_string(cycle::max_bearings) + "]") ==
               std::string::npos &&
           (!path.starts_with("refused[") ||
            (!path.ends_with(".error") && !path.ends_with(".payload")));
}

// Node, boot and cycle number stand at the same offsets in every layout.
void refusal(Flat &out, const std::string &prefix, const Bytes &f)
{
    const auto u32 = [&](size_t body_offset) {
        uint32_t v = 0;
        for (size_t i = 0; i < 4; ++i) {
            v = (v << 8) | f[kBody + body_offset + i];
        }
        return v;
    };
    const bool named = f.size() >= kBody + 24 + 3;
    char s[9];
    for (const auto &[key, offset] : {std::pair<const char *, size_t>{"node", 8}, {"boot", 16}}) {
        if (named) {
            std::snprintf(s, sizeof s, "%08x", static_cast<unsigned>(u32(offset)));
        }
        out[prefix + key] = named ? Value{Value::text, s, 0.0f} : Value{};
    }
    out[prefix + "cycle"] = named ? Value{Value::number, std::to_string(u32(20)), 0.0f} : Value{};
}

void check_file(const std::string &folder, const std::string &name, size_t expected_frames,
                size_t expected_refused)
{
    Bytes data;
    Bytes json;
    if (!read_file(folder + "/" + name + ".bin", data) || data.empty() ||
        !read_file(folder + "/" + name + ".json", json) || json.empty()) {
        check(false, name + ": files missing");
        return;
    }
    const std::string text(json.begin(), json.end());
    Flat expected;
    if (!Json(text, expected).parse()) {
        check(false, name + ": JSON");
        return;
    }
    const Stream s = split(data);
    Flat actual;
    const auto number = [&](const char *path, size_t v) {
        actual[path] = {Value::number, std::to_string(v), 0.0f};
    };
    number("stream.bytes", data.size());
    number("stream.other_frames", 0);
    number("stream.bad_frames", s.bad);
    number("stream.discarded_bytes", s.discarded);
    size_t good = 0;
    size_t refused = 0;
    for (const Bytes &f : s.frames) {
        cycle::Result r;
        if (decode(f, r) != cycle::DecodeError::none) {
            refusal(actual, "refused[" + std::to_string(refused++) + "].", f);
            continue;
        }
        Flattener(actual, "frames[" + std::to_string(good++) + "].").frame(r);
        if (r.skipped_sections == 0 && r.extra_bearings == 0) {
            check(encode(r) == f, name + ": the same bytes after decode and encode");
        }
    }
    check(good == expected_frames && refused == expected_refused, name + ": number of frames");
    number("frames.length", good);
    number("refused.length", refused);
    number("stream.cycle_frames", good);
    number("stream.rejected_frames", refused);
    for (const auto &[path, e] : expected) {
        if (!known(path)) {
            continue;
        }
        const auto found = actual.find(path);
        if (found == actual.end()) {
            check(false, name + ": " + path + " is only in the JSON");
            continue;
        }
        const Value &a = found->second;
        const bool same = a.kind == Value::real
                              ? e.kind == Value::number &&
                                    static_cast<float>(std::strtod(e.s.c_str(), nullptr)) == a.f
                              : e.kind == a.kind && e.s == a.s;
        check(same, name + ": " + path + " is " + e.s + " in the JSON, " +
                        (a.kind == Value::real ? std::to_string(a.f) : a.s) + " here");
    }
    for (const auto &[path, a] : actual) {
        check(expected.count(path) == 1, name + ": " + path + " is missing in the JSON");
    }
}

// ---------------------------------------------------------------------------------------------
// Sections from hand-made values.

cycle::Result plain_record()
{
    cycle::Result r;
    r.window_samples = 106496;
    r.bands = cycle::machine_bands;
    return r;
}

bearing::Result plain_diagnosis()
{
    bearing::Result d;
    d.state = bearing::State::kDegraded;
    d.revolutions = 266;
    d.repaired = 2;
    d.components[bearing::kBpfo] = {3.584631, 89.6f, 24.25f, 0.66f, true, bearing::kNoOwner};
    d.components[bearing::kBpfi] = {5.415369, 135.4f, 11.0f, 0.0f, false, bearing::kBpfo};
    d.components[bearing::kBsf] = {2.3567, 58.9f, 21.0f, 0.51f, true, bearing::kNoOwner};
    d.components[bearing::kFtf] = {0.398292, 9.96f, 12.0f, 0.0f, false, bearing::kShaftOwner};
    return d;
}

void test_round_trip()
{
    cycle::Result r = plain_record();
    const Bytes without = encode(r);
    check(without.size() == 327, "327 bytes without a section");

    r.bearing_count = 1;
    r.bearings[0] = cycle::make_bearing(kBearing);
    check(cycle::add_axis(r.bearings[0], 1, plain_diagnosis()), "Y added");
    Bytes f = encode(r);
    check(f.size() == 419, "419 bytes with one axis");
    // Only the length, the CRC and the section differ from the frame without it.
    check(std::equal(without.begin() + 4, without.end() - 3, f.begin() + 4),
          "the part before the section is unchanged");
    check(f[kSections] == 1 && f[kSections + 1] == 1 && f[kSections + 3] == 88, "section header");

    cycle::Result d;
    check(decode(f, d) == cycle::DecodeError::none, "decode");
    check(d.bearing_count == 1 && d.skipped_sections == 0, "one bearing");
    const cycle::BearingSection &b = d.bearings[0];
    check(b.rolling_elements == 9 && b.pulses_per_rev == 1 && b.band_low_hz == 2000 &&
              b.band_high_hz == 4000 && b.ball_mm == 7.94f && b.pitch_mm == 39.04f &&
              b.angle_deg == 0.0f && b.method == 1 && b.rules_revision == 1,
          "settings of the diagnosis");
    const cycle::BearingAxis &a = b.axes[0];
    check(b.axis_count == 1 && a.axis == 1 && a.state == 1 && a.reason == 0 &&
              a.revolutions == 266 && a.repaired_pulses == 2,
          "axis");
    check(a.lines[0].status == cycle::line_status::suspect && a.lines[0].confidence_pct == 66 &&
              a.lines[0].score_db == 24.25f && a.lines[0].order == 3.584631f &&
              a.lines[0].owner == cycle::owner_none,
          "outer race is a suspect");
    check(a.lines[1].status == cycle::line_status::clear && a.lines[1].owner == 0, "owned line");
    check(a.lines[2].status == cycle::line_status::hint && a.lines[2].confidence_pct == 25 &&
              a.lines[2].score_db == 21.0f,
          "a rolling element is only a hint with at most 25 %");
    check(a.lines[3].status == cycle::line_status::clear && a.lines[3].owner == cycle::owner_shaft,
          "line of the shaft");

    // Largest frame: two bearings with three axes each.
    r.bearing_count = 2;
    for (cycle::BearingSection &section : r.bearings) {
        section = cycle::make_bearing(kBearing);
        for (uint8_t axis = 0; axis < 3; ++axis) {
            check(cycle::add_axis(section, axis, plain_diagnosis()), "axis added");
        }
        check(!cycle::add_axis(section, 0, plain_diagnosis()), "no fourth axis");
    }
    r.bearings[1].number = 1;
    f = encode(r);
    check(f.size() == 327 + 2 * 204, "two sections of 204 bytes");
    check(decode(f, d) == cycle::DecodeError::none && d.bearing_count == 2 &&
              d.bearings[1].number == 1 && d.bearings[1].axes[2].axis == 2,
          "two bearings");
    check(encode(d) == f, "round trip of the bytes");
    Bytes small(f.size() - 1);
    check(cycle::encode_frame(r, small.data(), small.size()) == 0, "buffer one byte too small");
}

void test_limits_and_nan()
{
    bearing::Config config = kBearing;
    config.pulses_per_rev = 100'000;
    config.geometry.balls = -3;
    config.geometry.ball_mm = std::nan("");
    config.geometry.pitch_mm = std::numeric_limits<double>::infinity();
    cycle::BearingSection section = cycle::make_bearing(config);
    check(section.pulses_per_rev == 65'535 && section.rolling_elements == 0, "settings saturate");

    bearing::Result d = plain_diagnosis();
    d.revolutions = 70'000;
    d.repaired = 70'000;
    d.components[0].score_db = kInf;
    d.components[0].confidence = kNan;
    d.components[1].confidence = 1.7f;
    d.components[3].score_db = -kInf;
    check(!cycle::add_axis(section, 3, d), "no fourth axis number");
    check(cycle::add_axis(section, 2, d) && !cycle::add_axis(section, 2, d), "an axis once");

    cycle::Result r = plain_record();
    r.bearing_count = 1;
    r.bearings[0] = section;
    cycle::Result back;
    const Bytes f = encode(r);
    check(decode(f, back) == cycle::DecodeError::none, "decode the limits");
    const cycle::BearingSection &b = back.bearings[0];
    check(std::isnan(b.ball_mm) && std::isnan(b.pitch_mm), "geometry NaN");
    check(b.axes[0].revolutions == 65'535 && b.axes[0].repaired_pulses == 65'535,
          "counts saturate");
    check(std::isnan(b.axes[0].lines[0].score_db) && b.axes[0].lines[0].confidence_pct == 255,
          "infinite score and NaN confidence are not available");
    check(b.axes[0].lines[1].confidence_pct == 100 && std::isnan(b.axes[0].lines[3].score_db),
          "confidence at most 100 %");
    const size_t score = kSections + 4 + 32 + 8 + 8;
    check(std::bit_cast<uint32_t>(kNan) == 0x7FC00000U && f[score] == 0x7F &&
              f[score + 1] == 0xC0 && f[score + 2] == 0 && f[score + 3] == 0,
          "one NaN on the wire");

    // An invalid diagnosis has the orders only, also with stray values in the components.
    d.state = bearing::State::kInvalid;
    d.reason = bearing::Reason::kSignal;
    d.signal_problems = signal_check::problem::knock;
    d.components[3].order = 0.0;
    section = cycle::make_bearing(kBearing);
    check(cycle::add_axis(section, 0, d), "invalid axis added");
    for (const cycle::BearingLine &line : section.axes[0].lines) {
        check(std::isnan(line.score_db) && line.confidence_pct == 255 && line.status == 0 &&
                  line.owner == 255,
              "no result without a diagnosis");
    }
    check(section.axes[0].lines[0].order == 3.584631f && std::isnan(section.axes[0].lines[3].order),
          "orders of an invalid diagnosis");

    // A section without an axis is not sent.
    r.bearings[0] = cycle::make_bearing(kBearing);
    check(encode(r).size() == 327, "empty section left out");
}

void test_damaged_sections()
{
    cycle::Result r = plain_record();
    r.bearing_count = 1;
    r.bearings[0] = cycle::make_bearing(kBearing);
    cycle::add_axis(r.bearings[0], 0, plain_diagnosis());
    cycle::add_axis(r.bearings[0], 2, plain_diagnosis());
    const Bytes good = encode(r);
    cycle::Result out;
    out.sequence = 999;

    // Every shorter payload is refused, except the one that ends exactly before the section.
    for (size_t size = 0; size < good.size() - frames::envelope_bytes; ++size) {
        Bytes f(good.begin(), good.begin() + static_cast<std::ptrdiff_t>(4 + size));
        f.insert(f.end(), {0, 0, frames::suffix});
        reseal(f);
        cycle::Result scratch;
        const bool whole = 4 + size == kSections;
        check((decode(f, scratch) == cycle::DecodeError::none) == whole,
              "payload cut to " + std::to_string(size));
    }
    // Every single changed byte is found by the CRC or the envelope.
    for (size_t at = 0; at < good.size(); ++at) {
        Bytes f = good;
        f[at] ^= 0x5A;
        check(decode(f, out) != cycle::DecodeError::none, "changed byte " + std::to_string(at));
    }
    const auto edited = [&](size_t offset, uint8_t value) {
        Bytes f = good;
        f[offset] = value;
        reseal(f);
        return decode(f, out);
    };
    const size_t data = kSections + 4;
    using cycle::DecodeError;
    check(edited(kSections + 3, 143) == DecodeError::section, "section length 1 too short");
    check(edited(kSections + 3, 145) == DecodeError::section, "section length beyond the end");
    check(edited(data + 0, 31) == DecodeError::section, "head too short");
    check(edited(data + 0, 255) == DecodeError::section, "head too long");
    check(edited(data + 1, 7) == DecodeError::section, "axis entry too short");
    check(edited(data + 2, 11) == DecodeError::section, "line entry too short");
    check(edited(data + 3, 0) == DecodeError::section, "no axis");
    check(edited(data + 3, 4) == DecodeError::section, "four axes");
    check(edited(data + 4, 5) == DecodeError::section, "a line too many");
    check(edited(data + 32, 3) == DecodeError::section, "axis number 3");
    check(edited(data + 32, 2) == DecodeError::section, "the same axis twice");
    check(out.sequence == 999, "errors leave the output untouched");
    // The same data under an unknown ID or version is skipped.
    check(edited(kSections, 77) == DecodeError::none && out.skipped_sections == 1 &&
              out.bearing_count == 0,
          "unknown ID");
    check(edited(kSections + 1, 2) == DecodeError::none && out.skipped_sections == 1 &&
              out.bearing_count == 0,
          "unknown version");

    // Three bearings: the first two are kept, the third is checked and counted.
    const auto more = [&](std::vector<Bytes> sections) {
        return decode(with_sections(good, sections, 1), out);
    };
    check(more({numbered_section(good, 1), numbered_section(good, 2)}) == DecodeError::none &&
              out.bearing_count == 2 && out.extra_bearings == 1 && out.skipped_sections == 0,
          "at most two bearings are kept");
    Bytes broken = numbered_section(good, 2);
    broken[4 + 3] = 4;
    check(more({numbered_section(good, 1), broken}) == DecodeError::section,
          "a damaged third section");
    check(more({numbered_section(good, 0)}) == DecodeError::section, "a repeated bearing number");
    check(more({numbered_section(good, 1), numbered_section(good, 1)}) == DecodeError::section,
          "a third section with a repeated number");

    // The encoder does not produce what a reader refuses.
    r.bearing_count = 2;
    r.bearings[1] = r.bearings[0];
    check(encode(r).empty(), "repeated bearing number not encoded");
    r.bearings[1].number = 1;
    check(encode(r).size() == 327 + 2 * 148, "two bearings encoded");
    r.bearings[1].axes[1].axis = r.bearings[1].axes[0].axis;
    check(encode(r).empty(), "repeated axis not encoded");
    r.bearings[1].axes[1].axis = 3;
    check(encode(r).empty(), "unknown axis not encoded");
    // An empty section is not sent, so its number does not count.
    r.bearings[1] = cycle::make_bearing(kBearing);
    check(encode(r) == good, "empty section with the same number");
}

// What the simulated files must say, independent of the readers.
void test_meaning(const std::string &folder)
{
    const auto load = [&](const char *name) {
        Bytes data;
        cycle::Result r;
        check(read_file(folder + "/" + name + ".bin", data) &&
                  decode(split(data).frames.at(0), r) == cycle::DecodeError::none,
              std::string("load ") + name);
        return r;
    };
    using namespace cycle::line_status;
    cycle::Result r = load("normal");
    check(r.bearing_count == 0 && r.quality == 0 && r.speed_rpm == 1500.0f, "normal cycle");
    r = load("bearing");
    const auto &x = r.bearings[0].axes[0];
    check(x.state == 0 && x.lines[0].status == suspect && x.lines[1].status != suspect &&
              x.lines[2].status != hint && x.lines[3].status != hint,
          "simulated outer race damage is the only finding");
    r = load("bearing-hint");
    check(r.bearings[0].axis_count == 3 && r.bearings[0].axes[0].lines[2].status == hint &&
              r.bearings[0].axes[2].lines[2].status == clear,
          "simulated rolling element damage is a hint on X, nothing on Z");
    r = load("rejected");
    check(r.bearings[0].axes[0].state == 2 && r.bearings[0].axes[0].reason == 11 &&
              (r.bearings[0].axes[0].signal_problems & signal_check::problem::knock) != 0 &&
              std::isfinite(r.axis[0].rms),
          "blow rejected, features kept");
    r = load("no-speed");
    check(std::isnan(r.speed_rpm) && r.bearings[0].axes[0].reason == 4, "no pulses");
    r = load("not-measured");
    check(r.window_samples == 0 && r.quality == 0 && std::isnan(r.axis[0].rms), "not measured");
}

}  // namespace

int main(int argc, char **argv)
{
    if (argc < 2) {
        std::puts("usage: cycle_frames_test <folder> [--write]");
        return 2;
    }
    const std::string folder = argv[1];
    if (argc > 2 && std::strcmp(argv[2], "--write") == 0) {
        for (const File &file : simulate()) {
            std::ofstream out(folder + "/" + file.name + ".bin", std::ios::binary);
            out.write(reinterpret_cast<const char *>(file.bytes.data()),
                      static_cast<std::streamsize>(file.bytes.size()));
            std::printf("%s.bin: %zu bytes\n", file.name, file.bytes.size());
            check(static_cast<bool>(out), std::string("write ") + file.name);
        }
        return failures == 0 ? 0 : 1;
    }
    test_round_trip();
    test_limits_and_nan();
    test_damaged_sections();
    test_meaning(folder);
    check_file(folder, "refused", 1, 4);
    for (const auto &[name, count] : {std::pair<const char *, size_t>{"normal", 1},
                                      {"bearing", 1},
                                      {"bearing-hint", 1},
                                      {"rejected", 1},
                                      {"no-speed", 1},
                                      {"not-measured", 2},
                                      {"future", 1},
                                      {"damaged-crc", 1},
                                      {"split-reads", 2},
                                      {"three-bearings", 1}}) {
        check_file(folder, name, count, 0);
    }
    std::printf("%d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
