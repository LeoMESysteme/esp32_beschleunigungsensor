#include "bearing_reference.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <limits>

namespace bearing_reference {
namespace {

constexpr uint16_t MAGIC = 0x5242;  // "BR"
constexpr float NOT_AVAILABLE = std::numeric_limits<float>::quiet_NaN();
constexpr float LINE_REFERENCE_G = 1e-6f;
constexpr float LEAST_LINE_G = 1e-12f;

bool all_finite(std::span<const float> values)
{
    return std::all_of(values.begin(), values.end(), [](float v) { return std::isfinite(v); });
}

bool complete_input(const Cycle &cycle)
{
    return cycle.usable && std::isfinite(cycle.rpm) && cycle.rpm > 0.0f &&
           std::isfinite(cycle.rms) && cycle.rms > 0.0f && all_finite(cycle.line_db);
}

Extra compare_with(const Band &band, const Cycle &cycle)
{
    Extra extra;
    extra.status = !band.complete() ? Status::learning
                   : band.confirmed ? Status::confirmed
                                    : Status::unconfirmed;
    if (!band.complete()) {
        return extra;
    }
    extra.level_ratio = cycle.rms / band.rms;
    extra.level_low = extra.level_ratio < level_low_ratio;
    if (extra.level_low) {
        return extra;
    }
    extra.level_high = extra.level_ratio >= level_high_ratio;
    // Spread of one new cycle against a mean of n cycles.
    const float widen = std::sqrt(1.0f + 1.0f / static_cast<float>(band.learned));
    for (size_t part = 0; part < extra.rise.size(); ++part) {
        const float spread = std::max(band.spread(part), spread_floor_db) * widen;
        extra.rise[part] = (cycle.line_db[part] - band.mean[part]) / spread;
        extra.changed = extra.changed || extra.rise[part] >= rise_limit;
    }
    extra.notice = band.confirmed && (extra.changed || extra.level_high);
    return extra;
}

// Running mean and squares, so that no list of cycles is kept.
void learn(Band &band, const Cycle &cycle)
{
    ++band.learned;
    band.findings += cycle.finding ? 1 : 0;
    const float n = static_cast<float>(band.learned);
    band.rms += (cycle.rms - band.rms) / n;
    for (size_t part = 0; part < band.mean.size(); ++part) {
        const float before = cycle.line_db[part] - band.mean[part];
        band.mean[part] += before / n;
        band.squares[part] += before * (cycle.line_db[part] - band.mean[part]);
    }
}

bool plausible(const Band &band)
{
    return std::isfinite(band.rpm) && band.rpm > 0.0f && std::isfinite(band.rms) &&
           band.rms > 0.0f && all_finite(band.mean) && all_finite(band.squares) &&
           std::all_of(band.squares.begin(), band.squares.end(), [](float v) { return v >= 0; }) &&
           band.learned >= 1 && band.learned <= learn_cycles && band.findings <= band.learned &&
           (!band.confirmed || band.complete());
}

uint32_t crc32(std::span<const uint8_t> bytes)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (const uint8_t byte : bytes) {
        crc ^= byte;
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

// Little-endian fields one after another, so struct padding never reaches flash.
class Writer {
public:
    explicit Writer(std::span<uint8_t> out) : out_(out) {}
    void byte(uint8_t value)
    {
        out_[at_++] = value;
    }
    void word(uint32_t value)
    {
        for (int i = 0; i < 4; ++i) {
            byte(static_cast<uint8_t>(value >> (8 * i)));
        }
    }
    void number(float value)
    {
        word(std::bit_cast<uint32_t>(value));
    }

private:
    std::span<uint8_t> out_;
    size_t at_ = 0;
};

class Reader {
public:
    explicit Reader(std::span<const uint8_t> in) : in_(in) {}
    uint8_t byte()
    {
        return in_[at_++];
    }
    uint32_t word()
    {
        uint32_t value = 0;
        for (int i = 0; i < 4; ++i) {
            value |= uint32_t{byte()} << (8 * i);
        }
        return value;
    }
    float number()
    {
        return std::bit_cast<float>(word());
    }

private:
    std::span<const uint8_t> in_;
    size_t at_ = 0;
};

}  // namespace

Extra::Extra() : level_ratio(NOT_AVAILABLE)
{
    rise.fill(NOT_AVAILABLE);
}

float Band::spread(size_t part) const
{
    return learned > 1 ? std::sqrt(squares[part] / static_cast<float>(learned - 1)) : 0.0f;
}

Cycle make_cycle(const bearing::Result &diagnosis, float rms)
{
    Cycle cycle;
    cycle.usable = diagnosis.state == bearing::State::kOk;
    cycle.rpm = static_cast<float>(diagnosis.speed_rpm);
    cycle.rms = rms;
    for (size_t part = 0; part < cycle.line_db.size(); ++part) {
        const bearing::ComponentResult &c = diagnosis.components[part];
        // A plain max() would turn a NaN into a very small line.
        cycle.line_db[part] =
            std::isfinite(c.line_g)
                ? 20.0f * std::log10(std::max(c.line_g, LEAST_LINE_G) / LINE_REFERENCE_G)
                : NOT_AVAILABLE;
        cycle.finding = cycle.finding || c.suspect;
    }
    return cycle;
}

// The first band that fits, in the order of learning. Two bands can overlap.
int Reference::find(float rpm) const
{
    for (size_t i = 0; i < count_; ++i) {
        if (std::fabs(rpm / bands_[i].rpm - 1.0f) <= band_width) {
            return static_cast<int>(i);
        }
    }
    return -1;
}

Extra Reference::compare(const Cycle &cycle) const
{
    if (!complete_input(cycle)) {
        return {};
    }
    const int band = find(cycle.rpm);
    Extra extra;
    extra.status = Status::no_band;
    if (band >= 0) {
        extra = compare_with(bands_[static_cast<size_t>(band)], cycle);
        extra.band = static_cast<int8_t>(band);
    }
    return extra;
}

Extra Reference::update(const Cycle &cycle)
{
    if (!complete_input(cycle)) {
        return {};
    }
    if (find(cycle.rpm) < 0 && count_ < max_bands) {
        bands_[count_++].rpm = cycle.rpm;
    }
    const Extra extra = compare(cycle);
    if (extra.status == Status::learning) {
        learn(bands_[static_cast<size_t>(extra.band)], cycle);
    }
    return extra;
}

size_t Reference::confirm(uint32_t version, uint8_t seen)
{
    size_t confirmed = 0;
    const uint32_t bands = version == version_ ? seen & complete_bands() : 0U;
    for (size_t i = 0; i < bands_.size(); ++i) {
        if ((bands >> i & 1U) != 0 && !bands_[i].confirmed) {
            bands_[i].confirmed = true;
            ++confirmed;
        }
    }
    return confirmed;
}

uint8_t Reference::complete_bands() const
{
    uint32_t mask = 0;
    for (size_t i = 0; i < count_; ++i) {
        mask |= bands_[i].complete() ? 1U << i : 0U;
    }
    return static_cast<uint8_t>(mask);
}

void Reference::new_bearing()
{
    bands_ = {};
    count_ = 0;
    ++version_;
}

void Reference::change_setup(uint32_t setup)
{
    if (setup != setup_) {
        setup_ = setup;
        new_bearing();
    }
}

Bytes Reference::save() const
{
    Bytes bytes{};
    Writer out(bytes);
    out.byte(MAGIC & 0xFF);
    out.byte(MAGIC >> 8);
    out.byte(layout);
    out.byte(count_);
    out.word(version_);
    out.word(setup_);
    for (const Band &band : bands_) {
        out.number(band.rpm);
        out.number(band.rms);
        for (const float value : band.mean) {
            out.number(value);
        }
        for (const float value : band.squares) {
            out.number(value);
        }
        out.byte(band.learned);
        out.byte(band.findings);
        out.byte(band.confirmed ? 1 : 0);
        out.byte(0);
    }
    out.word(crc32(std::span(bytes).first(saved_bytes - 4)));
    return bytes;
}

Loaded Reference::load(std::span<const uint8_t> bytes, uint32_t setup)
{
    // Every layout starts with magic and layout and ends with the CRC-32 of all bytes before it.
    if (bytes.size() < 8 || Reader(bytes.last(4)).word() != crc32(bytes.first(bytes.size() - 4))) {
        return Loaded::damaged;
    }
    Reader in(bytes);
    const uint8_t low = in.byte();
    const uint16_t magic = static_cast<uint16_t>(low | in.byte() << 8);
    const uint8_t found = in.byte();
    if (magic != MAGIC) {
        return Loaded::damaged;
    }
    if (found > layout) {
        return Loaded::newer;
    }
    if (found != layout || bytes.size() != saved_bytes) {
        return Loaded::damaged;
    }
    Reference read;
    read.count_ = in.byte();
    read.version_ = in.word();
    read.setup_ = in.word();
    if (read.count_ > max_bands) {
        return Loaded::damaged;
    }
    for (size_t i = 0; i < read.count_; ++i) {
        Band &band = read.bands_[i];
        band.rpm = in.number();
        band.rms = in.number();
        for (float &value : band.mean) {
            value = in.number();
        }
        for (float &value : band.squares) {
            value = in.number();
        }
        band.learned = in.byte();
        band.findings = in.byte();
        band.confirmed = in.byte() != 0;
        in.byte();
        if (!plausible(band)) {
            return Loaded::damaged;
        }
    }
    *this = read;
    if (setup_ != setup) {
        change_setup(setup);
        return Loaded::other_setup;
    }
    return Loaded::ok;
}

}  // namespace bearing_reference
