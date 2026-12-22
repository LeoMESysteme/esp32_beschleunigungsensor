#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "impact_rule.hpp"

namespace monitor::learned_set {

inline constexpr uint32_t hour_windows = 3600;
inline constexpr size_t max_blocks = 24;
// Values the writer may add while the band task copies a job. The band task runs at low
// priority and copies channel by channel, so allow for minutes of delay under Wi-Fi load.
inline constexpr uint32_t snapshot_margin = 600;
inline constexpr size_t bin_cap = 320;
inline constexpr size_t copy_chunk = 64;

struct Bin {
    uint16_t index;
    uint16_t count;
};

struct Block {
    std::array<Bin, bin_cap> bins;
    uint16_t size;
    uint8_t shift;

    void append(float value);
};

struct History {
    void append(float value);
    void copy_raw(uint32_t at, uint32_t offset, float *to, uint32_t count) const;
    // The value `back` places before the newest one, for back < hour_windows. Writer only.
    float newest(uint32_t back) const;
    const Block &block(uint32_t number) const;

    uint32_t seen;

private:
    // The writer can advance by snapshot_margin values before touching the requested raw
    // values. Allow for the current histogram and a change of block during that margin.
    std::array<float, hour_windows + snapshot_margin> raw;
    std::array<Block, max_blocks + 2> blocks;
};

struct Stats {
    float center;
    float spread;
    float lo;
    float hi;
    impact::Cluster cluster;  // members 0 unless requested and active
};

struct Snapshot {
    void prepare(uint32_t seen, uint32_t count);
    // With `cluster`, also the impact cluster statistics of impact_rule.hpp. The exact part is
    // sorted in place.
    Stats stats(float q, bool cluster = false);

    std::array<float, hour_windows> raw;
    std::array<Block, max_blocks> blocks;  // newest first
    uint32_t raw_count;
    uint32_t block_count;
    uint32_t next_block;  // completed blocks before the exact part

private:
    uint32_t count_;
};

}  // namespace monitor::learned_set
