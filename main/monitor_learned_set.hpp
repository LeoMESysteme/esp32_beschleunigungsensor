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
// Values the writer may add between the request of a RunScan and its use.
inline constexpr uint32_t scan_margin = 60;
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

// Runs of values above `level` at the positions first to end - 1 of a history, counted in advance.
struct RunScan {
    float level;
    uint32_t first;
    uint32_t end;
    uint32_t lead;     // run that starts at `first`
    uint32_t trail;    // run that ends at `end`
    uint32_t longest;  // longest run, not limited to impact::run_limit
};

struct History {
    void append(float value);
    void copy_raw(uint32_t at, uint32_t offset, float *to, uint32_t count) const;
    // The value `back` places before the newest one, for back < hour_windows. Writer only.
    float newest(uint32_t back) const;
    // The longest run of values above `level` among the hour_windows values before position `end`,
    // which may be up to snapshot_margin - part values behind the newest one. Counted as
    // impact::advance does, for finite values. Writer only. The values are in PSRAM, and reading an
    // hour of them for every channel takes so long that the sensor FIFO can overrun. This passes
    // over quiet parts, but regular impacts leave no quiet part.
    uint8_t longest_run(float level, uint32_t end) const;
    // Whether a scan prepared in another task has this level and is new enough.
    bool covers(float level, const RunScan &prepared) const;
    // The result of longest_run(level, seen) from a scan that covers it. Reads at most
    // 2 * scan_margin values.
    uint8_t longest_run(float level, const RunScan &prepared) const;
    // An empty scan for the values before position `at`. It leaves out the oldest scan_margin
    // values of a full hour, which may leave the hour before the scan is used.
    static RunScan begin_scan(uint32_t at, float level);
    // Counts the values up to position `to`.
    void extend(RunScan &scan, uint32_t to) const;
    const Block &block(uint32_t number) const;

    uint32_t seen;

private:
    // The writer can advance by snapshot_margin values before touching the requested raw
    // values. Allow for the current histogram and a change of block during that margin.
    std::array<float, hour_windows + snapshot_margin> raw;
    // Largest value of each part of `raw`, so that longest_run() can pass over quiet parts.
    static constexpr uint32_t part = 60;
    static_assert((hour_windows + snapshot_margin) % part == 0 && snapshot_margin >= part);
    std::array<float, (hour_windows + snapshot_margin) / part> part_max;
    std::array<Block, max_blocks + 2> blocks;
};

struct Stats {
    float center;
    float spread;
    float lo;
    float hi;
    impact::Cluster cluster;  // members 0 unless requested and active
};

// A place between two values of a snapshot block: `rank` values of `bin` and all earlier bins are
// before it, `full` values together. For the exact part only `full` counts.
struct Place {
    uint16_t bin;
    uint16_t rank;
    uint16_t full;
};

// Limits of the places a search can still find, and those it found last. One per block, the last
// one for the exact part.
struct Places {
    std::array<Place, max_blocks + 1> low;
    std::array<Place, max_blocks + 1> high;
    std::array<Place, max_blocks + 1> found;
};

// The band task's copy of one channel, in buffers of the caller. It sorts `raw` in place, so that
// one belongs in internal memory: high FIFO levels were more frequent with the sort in PSRAM
// (measured 2027-01-01). The hourly blocks can lie in PSRAM.
struct Snapshot {
    constexpr Snapshot(std::array<float, hour_windows> &values,
                       std::array<Block, max_blocks> &hours)
        : raw(values), blocks(hours)
    {}
    void prepare(uint32_t seen, uint32_t count);
    // With `cluster`, also the impact cluster statistics of impact_rule.hpp. The exact part is
    // sorted in place.
    Stats stats(float q, bool cluster = false);

    std::array<float, hour_windows> &raw;
    std::array<Block, max_blocks> &blocks;  // newest first
    uint32_t raw_count = 0;
    uint32_t block_count = 0;
    uint32_t next_block = 0;  // completed blocks before the exact part

private:
    uint32_t count_ = 0;
    std::array<Places, 2> places_{};  // in internal memory with the snapshot
};

}  // namespace monitor::learned_set
