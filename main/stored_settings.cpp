#include "stored_settings.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <string_view>
#include <type_traits>

namespace stored_settings {
namespace {

// Record tags: "NS" and the format for settings, "NB" and the layout for the band.
constexpr uint32_t SETTINGS_TAG = 0x4E530000;
constexpr uint32_t SLOT_FORMAT_WITHOUT_AUTOSTART = 3;
constexpr uint32_t SLOT_FORMAT_WITHOUT_IMPACT = 4;
constexpr uint32_t BAND_TAG_LAYOUT1 = 0x4E420001;
constexpr uint32_t BAND_TAG = 0x4E420002;
constexpr const char *MODES[] = {"raw", "monitor", "gsvmulti"};

// Packs field by field in the byte order of the ESP32-S3 and the PC (little endian).
class Writer {
public:
    explicit Writer(std::span<uint8_t> out) : out_(out) {}

    template <typename T>
    void put(const T &value)
    {
        static_assert(std::is_trivially_copyable_v<T>);
        std::memcpy(out_.data() + size_, &value, sizeof(T));
        size_ += sizeof(T);
    }
    size_t size() const
    {
        return size_;
    }

private:
    std::span<uint8_t> out_;
    size_t size_ = 0;
};

class Reader {
public:
    explicit Reader(std::span<const uint8_t> in) : in_(in) {}

    template <typename T>
    bool get(T &value)
    {
        static_assert(std::is_trivially_copyable_v<T>);
        if (pos_ + sizeof(T) > in_.size()) {
            return false;
        }
        std::memcpy(&value, in_.data() + pos_, sizeof(T));
        pos_ += sizeof(T);
        return true;
    }
    bool done() const
    {
        return pos_ == in_.size();
    }

private:
    std::span<const uint8_t> in_;
    size_t pos_ = 0;
};

uint8_t mode_code(const char *mode)
{
    for (uint8_t i = 0; i < 3; ++i) {
        if (std::string_view(mode) == MODES[i]) {
            return i;
        }
    }
    return 0xFF;
}

}  // namespace

static_assert(settings_bytes <= settings_slots::max_payload, "a settings record fits a slot");

size_t encode(const Settings &settings, std::span<uint8_t, settings_bytes> out)
{
    const setup::Values &v = settings.values;
    const monitor::Settings &s = v.monitor;
    Writer w(out);
    w.put(SETTINGS_TAG + format);
    w.put(static_cast<uint8_t>(s.enabled));
    w.put(s.k);
    w.put(s.floor);
    w.put(s.learn_s);
    w.put(s.pre_s);
    w.put(s.post_s);
    w.put(s.max_s);
    w.put(s.rhythm_threshold);
    w.put(static_cast<uint8_t>(s.drop));
    w.put(static_cast<uint8_t>(s.fixed));
    w.put(s.horizon_s);
    w.put(s.quantile);
    w.put(v.spectrum_interval_s);
    w.put(static_cast<int32_t>(v.spi_clock_hz));
    w.put(static_cast<uint8_t>(v.spi_dma));
    w.put(static_cast<uint8_t>(v.resampler_dsp));
    w.put(v.range_g);
    w.put(mode_code(v.mode));
    w.put(static_cast<uint8_t>(std::string_view(v.output) == "tcp"));
    std::array<char, 16> preset = settings.preset;
    preset.back() = '\0';
    w.put(preset);
    w.put(static_cast<uint8_t>(v.autonomous_on_boot));
    w.put(s.impact_z);
    return w.size();
}

void record(const Settings &settings, uint32_t revision, std::string_view request_id,
            uint32_t request_crc, settings_slots::Record &out)
{
    out = {};
    out.revision = revision;
    request_id.copy(out.request_id.data(),
                    std::min(request_id.size(), settings_slots::request_id_bytes));
    out.request_crc = request_id.empty() ? 0 : request_crc;
    std::span<uint8_t, settings_bytes> bytes(out.payload.data(), settings_bytes);
    out.size = static_cast<uint16_t>(encode(settings, bytes));
}

bool decode(std::span<const uint8_t> in, Settings &settings, uint32_t &found)
{
    Reader r(in);
    uint32_t tag = 0;
    found = 0;
    if (!r.get(tag) || (tag & 0xFFFF0000u) != SETTINGS_TAG) {
        return false;
    }
    found = tag & 0xFFFFu;
    if (found < 1 || found > format) {
        return false;
    }
    setup::Values &v = settings.values;
    monitor::Settings &s = v.monitor;
    uint8_t enabled = 0, drop = 0, fixed = 0, dma = 0, dsp = 0, mode = 0, tcp = 0;
    uint8_t autostart = 0;
    int32_t clock = 0;
    s.impact_z = 0.0f;  // older formats: stage A, as before the update
    const bool ok = r.get(enabled) && r.get(s.k) && r.get(s.floor) && r.get(s.learn_s) &&
                    r.get(s.pre_s) && r.get(s.post_s) && r.get(s.max_s) &&
                    r.get(s.rhythm_threshold) && r.get(drop) && r.get(fixed) &&
                    r.get(s.horizon_s) && r.get(s.quantile) && r.get(v.spectrum_interval_s) &&
                    r.get(clock) && r.get(dma) && r.get(dsp) && r.get(v.range_g) && r.get(mode) &&
                    (found == 1 || r.get(tcp)) && r.get(settings.preset) &&
                    (found <= SLOT_FORMAT_WITHOUT_AUTOSTART || r.get(autostart)) &&
                    (found <= SLOT_FORMAT_WITHOUT_IMPACT || r.get(s.impact_z)) && r.done();
    if (!ok) {
        return false;
    }
    s.enabled = enabled != 0;
    s.drop = drop != 0;
    s.fixed = fixed != 0;
    v.spi_clock_hz = clock;
    v.spi_dma = dma != 0;
    v.resampler_dsp = dsp != 0;
    v.mode = mode < 3 ? MODES[mode] : "";  // "" is refused and replaced by the default
    v.output = tcp != 0 ? "tcp" : "usb";   // format 1 had no output: USB
    v.autonomous_on_boot = autostart == 1;
    settings.preset.back() = '\0';
    return true;
}

size_t encode_band(const monitor::Status &status, uint8_t range_g,
                   std::span<uint8_t, band_bytes> out)
{
    Writer w(out);
    w.put(BAND_TAG);
    w.put(range_g);
    w.put(status.settings.learn_s);
    w.put(static_cast<uint8_t>(status.settings.fixed));
    w.put(status.settings.horizon_s);
    w.put(status.settings.quantile);
    w.put(status.band_basis);
    w.put(status.set_size);
    for (const monitor::Channel &channel : status.channel) {
        w.put(channel.center);
        w.put(channel.spread);
        w.put(channel.lo);
        w.put(channel.hi);
    }
    w.put(status.settings.impact_z);
    for (const monitor::Channel &channel : status.channel) {
        const auto &cluster = channel.cluster;
        w.put(static_cast<uint16_t>(std::min<uint32_t>(cluster.members, UINT16_MAX)));
        w.put(cluster.a);
        w.put(cluster.b);
        w.put(cluster.c);
        w.put(cluster.body_hi);
        w.put(channel.run.longest);
    }
    return w.size();
}

BandFit check_band(std::span<const uint8_t> in, uint8_t range_g, const monitor::Settings &settings,
                   monitor::SavedBand &band)
{
    Reader r(in);
    uint32_t tag = 0;
    uint8_t range = 0, fixed = 0;
    band = {};
    bool ok = r.get(tag) && (tag == BAND_TAG || tag == BAND_TAG_LAYOUT1) && r.get(range) &&
              r.get(band.learn_s) && r.get(fixed) && r.get(band.horizon_s) &&
              r.get(band.quantile) && r.get(band.basis) && r.get(band.size);
    for (auto &channel : band.band) {
        ok = ok && r.get(channel);
        for (const float value : channel) {
            ok = ok && !std::isnan(value);
        }
    }
    if (ok && tag == BAND_TAG) {
        ok = r.get(band.impact_z);
        for (size_t c = 0; ok && c < monitor::channels; ++c) {
            uint16_t members = 0;
            auto &cluster = band.cluster[c];
            ok = r.get(members) && r.get(cluster.a) && r.get(cluster.b) && r.get(cluster.c) &&
                 r.get(cluster.body_hi) && r.get(band.longest[c]);
            cluster.members = members;
        }
    }
    if (!ok || !r.done()) {
        return BandFit::unreadable;
    }
    band.fixed = fixed != 0;
    if (range != range_g) {
        return BandFit::other_range;
    }
    if (band.learn_s != settings.learn_s || band.fixed != settings.fixed ||
        band.horizon_s != settings.horizon_s || band.quantile != settings.quantile ||
        band.impact_z != settings.impact_z) {
        return BandFit::other_settings;
    }
    return BandFit::ok;
}

const char *name(BandFit fit)
{
    switch (fit) {
        case BandFit::ok:
            return "ok";
        case BandFit::unreadable:
            return "unreadable";
        case BandFit::other_range:
            return "otherRange";
        case BandFit::other_settings:
            return "otherSettings";
    }
    return "unknown";
}

const char *name(Source source)
{
    switch (source) {
        case Source::none:
            return "none";
        case Source::slots:
            return "slots";
        case Source::migrated:
            return "migrated";
        case Source::unreadable:
            return "unreadable";
        case Source::newer:
            return "newer";
    }
    return "unknown";
}

Boot boot(settings_slots::Store &store, std::optional<std::span<const uint8_t>> legacy)
{
    using settings_slots::Loaded;
    Boot result;
    result.slots = store.load();
    switch (result.slots) {
        case Loaded::ok:
        case Loaded::fallback: {
            uint32_t found = 0;
            const settings_slots::Record &record = store.record();
            if (!decode(record.bytes(), result.settings, found) ||
                found < SLOT_FORMAT_WITHOUT_AUTOSTART) {
                // A complete slot with a payload this firmware does not know.
                result.source = found > format ? Source::newer : Source::unreadable;
                result.settings = {};
                return result;
            }
            result.source = Source::slots;
            result.revision = record.revision;
            result.record = record;
            if (legacy && !legacy->empty()) {
                result.legacy_crc = settings_slots::crc32(*legacy);
                const std::optional<uint32_t> mark = store.legacy_mark();
                result.legacy_marked = mark == result.legacy_crc;
                if (mark) {
                    result.legacy_changed = !result.legacy_marked;
                } else {
                    // No mark: does the old record still hold the saved values?
                    Settings old{};
                    uint32_t old_format = 0;
                    if (decode(*legacy, old, old_format) &&
                        old_format < SLOT_FORMAT_WITHOUT_AUTOSTART) {
                        std::array<uint8_t, settings_bytes> previous{}, current{};
                        encode(old, previous);
                        encode(result.settings, current);
                        result.legacy_changed = previous != current;
                    }
                }
            }
            return result;
        }
        case Loaded::unreadable:
            result.source = Source::unreadable;
            return result;
        case Loaded::newer:
            result.source = Source::newer;
            return result;
        case Loaded::empty:
            break;
    }
    if (!legacy) {
        return result;
    }
    uint32_t found = 0;
    if (!decode(*legacy, result.settings, found) || found >= SLOT_FORMAT_WITHOUT_AUTOSTART) {
        result.legacy_unreadable = true;
        result.settings = {};
        return result;
    }
    settings_slots::Record migrated;
    record(result.settings, 1, {}, 0, migrated);
    result.migration = store.save(migrated);
    result.source = Source::migrated;
    result.revision = 1;
    if (*result.migration == settings_slots::Saved::written) {
        result.record = migrated;
        // After the slots: a boot cut before the mark finds the same values and no mark.
        result.legacy_crc = settings_slots::crc32(*legacy);
        result.legacy_marked = store.set_legacy_mark(*result.legacy_crc);
    }
    return result;
}

bool may_save(const Boot &boot)
{
    return boot.source != Source::unreadable && boot.source != Source::newer;
}

}  // namespace stored_settings
