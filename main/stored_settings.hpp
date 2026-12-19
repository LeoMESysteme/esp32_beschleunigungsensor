#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <string_view>

#include "monitor.hpp"
#include "settings_slots.hpp"
#include "setup_validation.hpp"

// What the node keeps in flash and how it reads it at boot, free of ESP-IDF calls so that the
// host test runs the real code. node_store.cpp maps it to NVS.
//
// Settings: format 4 adds the autonomous boot preference to format 3 in the same two slots.
// Restoring a format 3 slot selects the same values and revision, with autonomous boot disabled.
// Formats 1 (USB output) and 2 were stored in node/settings. They are migrated into the slots,
// leaving the old key intact.
//
// Format 5 adds monitor.impact_z (rule B). Formats 1 to 4 restore it as 0, so the node keeps
// stage A, the behaviour it had before the update. The next save writes format 5.
//
// Band: node/band layout 2 appends rule B: impact_z, and per channel the impact cluster
// statistics and the longest learned run. A band applies only to the range and the learning
// settings it was learned with. Layout 1 is still read, and applies only with rule B off.
namespace stored_settings {

inline constexpr uint32_t format = 5;  // layout number of the settings record, see describe
inline constexpr size_t settings_bytes = 85;
inline constexpr size_t band_bytes_layout1 = 4 + 1 + 4 + 1 + 4 + 4 + 4 + 4 + monitor::channels * 16;
inline constexpr size_t band_bytes = band_bytes_layout1 + 4 + monitor::channels * (2 + 16 + 1);

struct Settings {
    setup::Values values;
    std::array<char, 16> preset;  // last applied preset, "" for none
};

// Format 5 for the slots.
size_t encode(const Settings &settings, std::span<uint8_t, settings_bytes> out);
// Fills `out` with the slot record of `settings` at `revision`, with the apply request that made
// this revision ("" for none) and its content checksum. An out parameter: a record is too large
// for a temporary on a task stack.
void record(const Settings &settings, uint32_t revision, std::string_view request_id,
            uint32_t request_crc, settings_slots::Record &out);
// Formats 1 through 5. `found` is the format of the record. The values are not checked yet:
// setup::restore() replaces invalid ones by their defaults.
bool decode(std::span<const uint8_t> in, Settings &settings, uint32_t &found);

enum class BandFit : uint8_t { ok, unreadable, other_range, other_settings };
size_t encode_band(const monitor::Status &status, uint8_t range_g,
                   std::span<uint8_t, band_bytes> out);
// Whether a saved band may be restored for the requested range and monitor settings.
BandFit check_band(std::span<const uint8_t> in, uint8_t range_g, const monitor::Settings &settings,
                   monitor::SavedBand &band);
const char *name(BandFit fit);

// What the node found at boot.
enum class Source : uint8_t {
    none,        // nothing saved: firmware defaults
    slots,       // the slots
    migrated,    // node/settings of older firmware, copied into the slots at this boot
    unreadable,  // something is saved, but it cannot be read: defaults, saving blocked
    newer,       // saved by newer firmware: defaults, saving blocked
};
const char *name(Source source);

struct Boot {
    Source source = Source::none;
    settings_slots::Loaded slots = settings_slots::Loaded::empty;
    bool legacy_unreadable = false;                  // node/settings exists but has no known layout
    std::optional<settings_slots::Saved> migration;  // result of the copy into the slots
    Settings settings{};                             // valid for slots and migrated
    uint32_t revision = 0;                           // configRev of these settings
    settings_slots::Record record{};                 // the active record, for the next save
    // node/settings of older firmware next to the slots: its CRC-32, whether the slots hold a
    // mark of exactly this record, and whether older firmware changed it after the migration or
    // the last save. Its values are never taken over the slots.
    std::optional<uint32_t> legacy_crc;
    bool legacy_marked = false;
    bool legacy_changed = false;
};

// Loads the slots. When they are empty and `legacy` holds a readable older record, copies it
// into the slots as revision 1 and records its CRC-32 as the legacy mark. Writes nothing else.
// When the slots exist, compares `legacy` with the mark. Without a mark (slots of firmware
// before the mark, or a boot cut before it was written) it compares the values instead.
Boot boot(settings_slots::Store &store, std::optional<std::span<const uint8_t>> legacy);
// Whether the node may save settings after this boot.
bool may_save(const Boot &boot);

}  // namespace stored_settings
