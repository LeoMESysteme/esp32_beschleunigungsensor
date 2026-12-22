#include "settings_slots.hpp"

#include <cstring>

namespace settings_slots {
namespace {

constexpr uint32_t SLOT_MAGIC = 0x534C4E31;    // "1NLS" in flash: node settings slot
constexpr uint32_t MARKER_MAGIC = 0x534D4E31;  // "1NMS": node settings selection
constexpr uint32_t LEGACY_MAGIC = 0x4C4D4E31;  // "1NML": node settings, mark of the legacy key

enum class Item : uint8_t { missing, valid, damaged, newer };

// Little-endian field access, so struct padding and alignment never reach flash.
void put32(uint8_t *at, uint32_t value)
{
    for (int i = 0; i < 4; ++i) {
        at[i] = static_cast<uint8_t>(value >> (8 * i));
    }
}

void put16(uint8_t *at, uint16_t value)
{
    at[0] = static_cast<uint8_t>(value);
    at[1] = static_cast<uint8_t>(value >> 8);
}

uint32_t get32(const uint8_t *at)
{
    return uint32_t{at[0]} | uint32_t{at[1]} << 8 | uint32_t{at[2]} << 16 | uint32_t{at[3]} << 24;
}

uint16_t get16(const uint8_t *at)
{
    return static_cast<uint16_t>(at[0] | at[1] << 8);
}

// magic, layout, payload size, revision, request crc, request id, payload, crc of all before.
size_t encode(const Record &record, std::span<uint8_t> out)
{
    uint8_t *at = out.data();
    put32(at, SLOT_MAGIC);
    put16(at + 4, layout);
    put16(at + 6, record.size);
    put32(at + 8, record.revision);
    put32(at + 12, record.request_crc);
    std::memcpy(at + 16, record.request_id.data(), request_id_bytes);
    std::memcpy(at + header_bytes, record.payload.data(), record.size);
    const size_t body = header_bytes + record.size;
    put32(at + body, crc32({at, body}));
    return body + 4;
}

// Every layout, also a future one, starts with magic and layout and ends with the CRC-32 of all
// bytes before it. So a newer layout is recognised, and a damaged byte never looks like one.
Item sealed(std::span<const uint8_t> in, uint32_t magic)
{
    if (in.size() < 12 || get32(in.data() + in.size() - 4) != crc32(in.first(in.size() - 4)) ||
        get32(in.data()) != magic) {
        return Item::damaged;
    }
    const uint16_t found = get16(in.data() + 4);
    return found > layout ? Item::newer : found == layout ? Item::valid : Item::damaged;
}

Item decode(std::span<const uint8_t> in, Record &record)
{
    const Item item = sealed(in, SLOT_MAGIC);
    if (item != Item::valid) {
        return item;
    }
    const size_t size = in.size() < header_bytes + 4 ? 0 : get16(in.data() + 6);
    if (in.size() < header_bytes + 4 || size > max_payload ||
        in.size() != header_bytes + size + 4) {
        return Item::damaged;
    }
    record = {};
    record.revision = get32(in.data() + 8);
    record.request_crc = get32(in.data() + 12);
    std::memcpy(record.request_id.data(), in.data() + 16, request_id_bytes);
    if (record.request_id.back() != '\0') {
        return Item::damaged;
    }
    record.size = static_cast<uint16_t>(size);
    std::memcpy(record.payload.data(), in.data() + header_bytes, size);
    return Item::valid;
}

struct Marker {
    int slot;
    uint32_t revision;
};

Item decode(std::span<const uint8_t> in, Marker &marker)
{
    const Item item = sealed(in, MARKER_MAGIC);
    if (item != Item::valid) {
        return item;
    }
    if (in.size() != marker_bytes || in[6] > 1) {
        return Item::damaged;
    }
    marker = {in[6], get32(in.data() + 8)};
    return Item::valid;
}

Key slot_key(int slot)
{
    return slot == 0 ? Key::slot_a : Key::slot_b;
}

}  // namespace

bool Record::operator==(const Record &other) const
{
    return revision == other.revision && request_crc == other.request_crc &&
           request_id == other.request_id && size == other.size &&
           std::memcmp(payload.data(), other.payload.data(), size) == 0;
}

uint32_t crc32(std::span<const uint8_t> data, uint32_t crc)
{
    crc = ~crc;
    for (const uint8_t byte : data) {
        crc ^= byte;
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

Loaded Store::load()
{
    size_t size = 0;
    Marker marker{-1, 0};
    Item marker_item = Item::missing;
    const Read marker_read = backend_.read(Key::marker, buffer_, size);
    if (marker_read != Read::missing) {
        marker_item =
            marker_read == Read::found ? decode({buffer_.data(), size}, marker) : Item::damaged;
    }

    // Slot a goes to record_, slot b to other_.
    Item item[2] = {Item::missing, Item::missing};
    for (int slot = 0; slot < 2; ++slot) {
        Record &into = slot == 0 ? record_ : other_;
        const Read read = backend_.read(slot_key(slot), buffer_, size);
        if (read != Read::missing) {
            item[slot] = read == Read::found ? decode({buffer_.data(), size}, into) : Item::damaged;
        }
    }

    active_ = -1;
    const auto use = [&](int slot) {
        active_ = slot;
        if (slot == 1) {
            record_ = other_;
        }
    };
    const bool marked = marker_item == Item::valid;
    if (marker_item == Item::newer || (marked && item[marker.slot] == Item::newer)) {
        loaded_ = Loaded::newer;
    } else if (marked && item[marker.slot] == Item::valid &&
               (marker.slot == 0 ? record_ : other_).revision == marker.revision) {
        use(marker.slot);
        loaded_ = Loaded::ok;
    } else if (item[0] == Item::valid || item[1] == Item::valid) {
        // The newest complete slot: after a cut during the selection write that is the new one.
        const bool b = item[1] == Item::valid &&
                       (item[0] != Item::valid || other_.revision > record_.revision);
        use(b ? 1 : 0);
        loaded_ = Loaded::fallback;
    } else if (item[0] == Item::newer || item[1] == Item::newer) {
        loaded_ = Loaded::newer;
    } else if (marker_item == Item::missing) {
        // Nothing was ever selected. A damaged slot is a first save that was cut off.
        loaded_ = Loaded::empty;
    } else {
        loaded_ = Loaded::unreadable;
    }
    if (active_ < 0) {
        record_ = {};
    }
    return loaded_;
}

Saved Store::save(const Record &record)
{
    if (loaded_ == Loaded::unreadable || loaded_ == Loaded::newer) {
        return Saved::blocked;
    }
    if (active_ >= 0 && record == record_) {
        return Saved::unchanged;
    }
    if (record.size > max_payload || record.request_id.back() != '\0') {
        return Saved::too_large;
    }
    // After a failure, report what a restart would find: read everything again.
    const auto failed = [&](Saved reason) {
        load();
        return active_ >= 0 && record_ == record ? Saved::written : reason;
    };

    const int target = active_ == 0 ? 1 : 0;
    const size_t length = encode(record, buffer_);
    if (!backend_.write(slot_key(target), {buffer_.data(), length})) {
        return failed(Saved::write_failed);
    }
    size_t size = 0;
    if (backend_.read(slot_key(target), buffer_, size) != Read::found ||
        decode({buffer_.data(), size}, other_) != Item::valid || !(other_ == record)) {
        return failed(Saved::verify_failed);
    }

    uint8_t marker[marker_bytes] = {};
    put32(marker, MARKER_MAGIC);
    put16(marker + 4, layout);
    marker[6] = static_cast<uint8_t>(target);
    put32(marker + 8, record.revision);
    put32(marker + 12, crc32({marker, 12}));
    if (!backend_.write(Key::marker, marker)) {
        return failed(Saved::select_failed);
    }
    Marker check{-1, 0};
    if (backend_.read(Key::marker, buffer_, size) != Read::found ||
        decode({buffer_.data(), size}, check) != Item::valid || check.slot != target ||
        check.revision != record.revision) {
        return failed(Saved::select_failed);
    }
    record_ = record;
    active_ = target;
    loaded_ = Loaded::ok;
    return Saved::written;
}

std::optional<uint32_t> Store::legacy_mark()
{
    std::array<uint8_t, legacy_mark_bytes> bytes{};
    size_t size = 0;
    if (backend_.read(Key::legacy_mark, bytes, size) != Read::found || size != legacy_mark_bytes ||
        sealed({bytes.data(), size}, LEGACY_MAGIC) != Item::valid) {
        return std::nullopt;
    }
    return get32(bytes.data() + 8);
}

bool Store::set_legacy_mark(uint32_t legacy_crc)
{
    uint8_t mark[legacy_mark_bytes] = {};
    put32(mark, LEGACY_MAGIC);
    put16(mark + 4, layout);
    put32(mark + 8, legacy_crc);
    put32(mark + 12, crc32({mark, 12}));
    return backend_.write(Key::legacy_mark, mark) && legacy_mark() == legacy_crc;
}

const char *name(Loaded loaded)
{
    switch (loaded) {
        case Loaded::empty:
            return "empty";
        case Loaded::ok:
            return "ok";
        case Loaded::fallback:
            return "fallback";
        case Loaded::unreadable:
            return "unreadable";
        case Loaded::newer:
            return "newer";
    }
    return "unknown";
}

const char *name(Saved saved)
{
    switch (saved) {
        case Saved::written:
            return "written";
        case Saved::unchanged:
            return "unchanged";
        case Saved::write_failed:
            return "writeFailed";
        case Saved::verify_failed:
            return "verifyFailed";
        case Saved::select_failed:
            return "selectFailed";
        case Saved::blocked:
            return "blocked";
        case Saved::too_large:
            return "tooLarge";
    }
    return "unknown";
}

}  // namespace settings_slots
