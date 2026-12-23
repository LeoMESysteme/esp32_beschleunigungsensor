#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

#include "bearing.hpp"

// Learned healthy level of one bearing on one axis, beside the bearing core: how far does each
// line stand above its level when the bearing was healthy? Port of the frozen rule in
// tools/research/detection_improvements/relative_alarm.py (DEFAULTS) with the speed bands of
// Learner in tools/research/factory_data/evaluate_sca.py.
//
// ONLY EXTRA INFORMATION. On factory machines the learned level removed no false alarm and delayed
// a real one by 8 days (docs/research/factory-bearing-data.md). So nothing here takes or returns a
// finding: a caller must never use it to suppress, delay or weaken a finding of the present rules,
// and it is worth a notice at most.
//
// Portable, no heap, float32. Not connected to the firmware tasks, see
// docs/firmware/bearing-core.md.
namespace bearing_reference {

inline constexpr uint8_t learn_cycles = 10;  // usable cycles per speed band
// The factory data needed one to three bands on motors and pumps and up to six on slow machines.
inline constexpr size_t max_bands = 6;
inline constexpr float band_width = 0.05f;  // around the speed of the first cycle of a band
inline constexpr float rise_limit = 2.5f;   // in units of the spread
inline constexpr float spread_floor_db = 2.0f;
inline constexpr float level_high_ratio = 2.0f;
inline constexpr float level_low_ratio = 0.3f;  // as signal_check::low_ratio

struct Cycle {
    bool usable = false;   // accepted by the signal check and the core, no repaired pulses
    bool finding = false;  // the present rules named a part
    float rpm = 0.0f;
    float rms = 0.0f;  // of the axis at 10 kHz, always in the same unit
    std::array<float, bearing::kComponents> line_db{};  // own line, dB over 1 micro-g
};

// rms: of the same axis and window as the diagnosis.
Cycle make_cycle(const bearing::Result &diagnosis, float rms);

enum class Status : uint8_t {
    not_usable,   // rejected cycle or a value missing, ignored
    no_band,      // no learned speed near this one
    learning,     // the band has fewer than learn_cycles cycles
    unconfirmed,  // learned, but nobody has confirmed that the bearing was healthy
    confirmed,
};

struct Extra {
    Status status = Status::not_usable;
    int8_t band = -1;
    // The values below exist from `unconfirmed` on, else NaN and false.
    std::array<float, bearing::kComponents> rise;  // in units of the spread
    float level_ratio;                             // RMS over the learned RMS
    bool changed = false;                          // a line rose by rise_limit or more
    bool level_high = false;
    bool level_low = false;  // machine off or sensor loose: the rise is not computed
    // changed or level_high against a confirmed reference. Never more than a notice.
    bool notice = false;

    Extra();
};

struct Band {
    float rpm = 0.0f;  // of the first cycle
    float rms = 0.0f;  // mean
    std::array<float, bearing::kComponents> mean{};
    std::array<float, bearing::kComponents> squares{};  // sum of squared deviations from the mean
    uint8_t learned = 0;
    uint8_t findings = 0;  // learning cycles with a finding, to be shown before a confirmation
    bool confirmed = false;

    bool complete() const
    {
        return learned >= learn_cycles;
    }
    float spread(size_t part) const;  // sample standard deviation in dB, without the floor
};

enum class Loaded : uint8_t {
    ok,
    damaged,      // wrong size, checksum or content, nothing changed
    newer,        // written by a newer layout, nothing changed
    other_setup,  // learned with another setup: started empty with the next version
};

// magic u16, layout u8, bands u8, version u32, setup u32, the bands, CRC-32. Little-endian, always
// the same size. A changed rule or feature needs a new layout number.
inline constexpr uint8_t layout = 1;
inline constexpr size_t band_bytes = 4 * (2 + 2 * bearing::kComponents) + 4;
inline constexpr size_t saved_bytes = 12 + max_bands * band_bytes + 4;
using Bytes = std::array<uint8_t, saved_bytes>;

class Reference {
public:
    // setup: the caller's number for everything the level depends on: geometry, envelope band,
    // axis, range and mounting.
    explicit Reference(uint32_t setup = 0) : setup_(setup) {}

    // Compares a cycle and changes nothing. A speed outside all bands gives `no_band`.
    Extra compare(const Cycle &cycle) const;
    // Compares a cycle, and learns from it while its band is incomplete. A new speed opens a band
    // as long as there is room. A complete band never changes again.
    Extra update(const Cycle &cycle);

    // A person confirms that the bearing was healthy while `version` was learned. `seen` is the
    // value of complete_bands() that the person was shown: a band completed in the meantime needs
    // its own confirmation. Returns the number of newly confirmed bands, 0 for another version than
    // the present one.
    size_t confirm(uint32_t version, uint8_t seen);
    // One bit per completely learned band.
    uint8_t complete_bands() const;
    // After a bearing change, or to learn again: forgets everything, next version.
    void new_bearing();
    // Another setup makes the learned values meaningless: like new_bearing(). No effect when equal.
    void change_setup(uint32_t setup);

    uint32_t version() const
    {
        return version_;
    }
    uint32_t setup() const
    {
        return setup_;
    }
    std::span<const Band> bands() const
    {
        return {bands_.data(), count_};
    }

    Bytes save() const;
    Loaded load(std::span<const uint8_t> bytes, uint32_t setup);

private:
    int find(float rpm) const;

    std::array<Band, max_bands> bands_{};
    uint32_t version_ = 1;
    uint32_t setup_ = 0;
    uint8_t count_ = 0;
};

}  // namespace bearing_reference
