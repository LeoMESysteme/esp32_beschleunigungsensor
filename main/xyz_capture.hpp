#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace capture {

inline constexpr size_t samples_per_block = 64;
inline constexpr size_t bytes_per_sample = 6;
// Bridges a pause of the receiver of about 4.9 s at full rate. A power of two, so that the slots
// stay in order when the 32-bit block counters wrap.
inline constexpr size_t ring_blocks = 2048;
static_assert((ring_blocks & (ring_blocks - 1)) == 0);
inline constexpr uint32_t nominal_rate_hz = 26667;
inline constexpr int64_t ring_duration_us =
    int64_t{ring_blocks} * samples_per_block * 1'000'000 / nominal_rate_hz;

using Block = std::array<uint8_t, samples_per_block * bytes_per_sample>;

enum class State { initialising, unavailable, idle, starting, recording, finished };
// True from the start request until the data task has released the session.
constexpr bool session_active(State state)
{
    return state == State::starting || state == State::recording || state == State::finished;
}
enum class Profile : uint8_t { full, monitoring };

struct Result {
    uint64_t samples;
    uint64_t first_block_us;
    uint64_t last_block_us;
    uint32_t fifo_overruns;
    uint32_t spi_errors;
    uint32_t tag_errors;
    uint32_t dropped_blocks;
    uint32_t ring_high_water_blocks;
    uint32_t fifo_wakeups;      // timed wake-ups that read at least one block
    uint32_t fifo_high_water;   // highest level of the sensor FIFO, in entries
    uint32_t longest_block_us;  // longest processing of one block, the FIFO fills meanwhile
    std::array<char, 64> diagnostic;
};

struct Snapshot {
    uint8_t sensor_id;
    int8_t frequency_trim;
    uint8_t range_g;   // full scale of the current or last session
    bool has_session;  // a capture has been started since boot
    Profile profile;   // profile of the current or last session
    bool has_sample;
    std::array<int16_t, 3> xyz;
    uint64_t first_block_us;  // read time of the first block of the current or last session
    uint64_t latest_block_us;
    uint64_t samples;
    uint32_t fifo_overruns;
    uint32_t spi_errors;
    uint32_t tag_errors;
    uint32_t dropped_blocks;
    uint32_t ring_high_water_blocks;
    uint32_t fifo_wakeups;  // as in Result, so far
    uint32_t fifo_high_water;
    uint32_t longest_block_us;
    // Core 1 use over the last second of a recording, in percent. Busy is the time the capture
    // task did not wait for the sensor. SPI is the CPU time spent in SPI driver calls.
    bool has_load;
    float core1_busy_percent;
    float spi_percent;
    float spi_us_per_block;
    // SPI setup of the last session: actual clock, burst mode and the register check result.
    int spi_clock_khz;
    bool spi_dma;
    uint32_t clock_check_mismatches;
    // The last session start set the range and the SPI clock of the sensor. False after a
    // failed setup: that session did not record.
    bool configured;
};

struct SpiSettings {
    int clock_hz;
    bool dma;
};

void run(void *);
Snapshot snapshot();
uint32_t queued_blocks();
State state();
int8_t frequency_trim();
bool start(Profile profile = Profile::full);
// Sets the SPI clock and burst mode for the next session. Not during a session.
bool set_spi(int clock_hz, bool dma);
SpiSettings spi_settings();
// Sets the full scale in g (2, 4, 8 or 16). It takes effect at the next session start.
bool set_range(uint8_t range_g);
uint8_t requested_range();
void stop();
// For the data task. Returns a pointer to the oldest ready block, or nullptr if none is ready.
// The pointer refers to a slot in the ring buffer. Use it before calling pop().
const Block *front();
// Time since boot in microseconds when the block was read from the sensor.
// Call after front() returns a block and before pop().
uint64_t front_us();
// Marks the block as read so the capture task can reuse its slot.
void pop();
const Result &result();
void release_session();

}  // namespace capture
