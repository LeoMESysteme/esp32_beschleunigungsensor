#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

// Two-slot storage of the settings record, free of ESP-IDF calls so that the host test
// (tests/setup_transaction_test.cpp) runs the real code.
//
// A save writes the inactive slot, reads it back and checks it. Only then does it write the
// selection record that makes the new slot active, and reads that back too. A restart or a
// failed write at any step therefore leaves either the complete old or the complete new record.
// After a write whose result is unclear the store reads everything again and reports what is
// really active. Nothing here erases data: an unreadable or newer record is reported and left
// as it is, and saving is blocked so that it cannot hide it.
namespace settings_slots {

inline constexpr uint16_t layout = 1;  // layout number of the slot and selection records
inline constexpr size_t max_payload = 192;
inline constexpr size_t request_id_bytes = 32;
inline constexpr size_t header_bytes = 16 + request_id_bytes;
inline constexpr size_t slot_bytes = header_bytes + max_payload + 4;
inline constexpr size_t marker_bytes = 16;
inline constexpr size_t legacy_mark_bytes = 16;

// legacy_mark: the CRC-32 of node/settings of older firmware as it was at the migration or at the
// last save. Only a hint: when older firmware changed that record later, the node says so.
enum class Key : uint8_t { slot_a, slot_b, marker, legacy_mark };

enum class Read : uint8_t { found, missing, failed };

// Storage the slots live in. The firmware maps it to NVS blobs, the host test to a simulation
// that can fail or stop at any step.
class Backend {
public:
    virtual ~Backend() = default;
    // Copies the value into `out` and sets `size`. A value larger than `out` is `failed`.
    virtual Read read(Key key, std::span<uint8_t> out, size_t &size) = 0;
    // Writes and commits. False on any failure, including a full partition. After false the
    // stored value may be the old one, the new one or damaged.
    virtual bool write(Key key, std::span<const uint8_t> data) = 0;
};

struct Record {
    uint32_t revision = 0;                                // configRev of the stored set point
    std::array<char, request_id_bytes + 1> request_id{};  // last applied request, "" for none
    uint32_t request_crc = 0;                             // content checksum of that request
    uint16_t size = 0;
    std::array<uint8_t, max_payload> payload{};

    std::span<const uint8_t> bytes() const
    {
        return {payload.data(), size};
    }
    bool operator==(const Record &other) const;
};

enum class Loaded : uint8_t {
    empty,       // nothing was ever saved
    ok,          // the selected slot is valid
    fallback,    // the selection record or its slot was damaged or missing, a valid slot was used
    unreadable,  // data exists, but no slot is valid
    newer,       // the selection record or its slot has a newer layout
};

enum class Saved : uint8_t {
    written,        // stored, read back and selected
    unchanged,      // equals the active record, nothing written
    write_failed,   // writing the inactive slot failed, the old record stays
    verify_failed,  // the inactive slot reads back different, the old record stays
    select_failed,  // the selection could not be confirmed, the old record stays
    blocked,        // the state is unreadable or newer, saving would hide it
    too_large,
};

class Store {
public:
    explicit Store(Backend &backend) : backend_(backend) {}

    // Reads both slots and the selection record. Writes nothing.
    Loaded load();
    // Stores `record` as the new active record. Call load() first.
    Saved save(const Record &record);
    // The CRC-32 of node/settings that was recorded last. nullopt when missing or damaged.
    std::optional<uint32_t> legacy_mark();
    // Records the CRC-32 of node/settings. True once it reads back.
    bool set_legacy_mark(uint32_t legacy_crc);

    Loaded loaded() const
    {
        return loaded_;
    }
    // Valid for ok and fallback.
    const Record &record() const
    {
        return record_;
    }
    // 0 for slot a, 1 for slot b, -1 for none.
    int active() const
    {
        return active_;
    }

private:
    Backend &backend_;
    Loaded loaded_ = Loaded::empty;
    Record record_{};
    int active_ = -1;
    Record other_{};  // scratch: the slot read back or the second slot at load
    std::array<uint8_t, slot_bytes> buffer_{};
};

// CRC-32 (IEEE 802.3, as zlib).
uint32_t crc32(std::span<const uint8_t> data, uint32_t crc = 0);
const char *name(Loaded loaded);
const char *name(Saved saved);

}  // namespace settings_slots
