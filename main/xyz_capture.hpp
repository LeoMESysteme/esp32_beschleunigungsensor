#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace capture {

inline constexpr size_t samples_per_block = 64;
inline constexpr size_t bytes_per_sample = 6;
inline constexpr size_t ring_blocks = 128;
inline constexpr uint32_t nominal_rate_hz = 26667;
inline constexpr uint8_t full_scale_g = 2;

using Block = std::array<uint8_t, samples_per_block * bytes_per_sample>;

enum class State { initialising, unavailable, idle, starting, recording, finished };

struct Result {
    uint64_t samples;
    uint64_t first_block_us;
    uint64_t last_block_us;
    uint32_t fifo_overruns;
    uint32_t spi_errors;
    uint32_t tag_errors;
    uint32_t dropped_blocks;
    uint32_t ring_high_water_blocks;
    uint32_t watermark_interrupts;
    std::array<char, 64> diagnostic;
};

struct Snapshot {
    uint8_t sensor_id;
    int8_t frequency_trim;
    bool has_sample;
    std::array<int16_t, 3> xyz;
    uint64_t latest_block_us;
    uint64_t samples;
    uint32_t fifo_overruns;
    uint32_t spi_errors;
    uint32_t tag_errors;
    uint32_t dropped_blocks;
    uint32_t ring_high_water_blocks;
};

void run(void *);
Snapshot snapshot();
uint32_t queued_blocks();
State state();
int8_t frequency_trim();
bool start();
void stop();
const Block *front();
// Uptime in us when the block returned by front() was read from the sensor.
uint64_t front_us();
void pop();
const Result &result();
void release_session();

}  // namespace capture
