#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "esp_err.h"

namespace capture {

inline constexpr size_t samples_per_block = 64;
inline constexpr size_t bytes_per_sample = 6;
inline constexpr size_t ring_blocks = 128;
inline constexpr uint32_t nominal_rate_hz = 26667;
inline constexpr uint8_t full_scale_g = 2;

using Block = std::array<uint8_t, samples_per_block * bytes_per_sample>;

enum class State { initialising, unavailable, idle, starting, recording, finished };
enum class Profile : uint8_t { full, monitoring };
// dma: queued DMA bursts. poll: polling bursts, DMA still moves the payload.
// nodma: SPI bus without a DMA channel, bursts split into 63-byte reads.
enum class BurstMode : uint8_t { dma, poll, nodma };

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
    // Core 1 use over the last second of a recording, in percent. Busy is the time the capture
    // task did not wait for the sensor. SPI is the CPU time spent in SPI driver calls.
    bool has_load;
    float core1_busy_percent;
    float spi_percent;
    float spi_us_per_block;
    // SPI setup of the last session: actual clock, burst mode and the register check result.
    int spi_clock_khz;
    BurstMode spi_mode;
    uint32_t clock_check_mismatches;
};

struct SpiSettings {
    int clock_hz;
    BurstMode mode;
    int drive;     // pad drive strength 0..3 of SCK, MOSI and CS
    int cs_gpio;   // 4 (pad D3) or 5 (pad D4)
    int spi_mode;  // 0 or 3
};

// Diagnostic self-test without a host. Armed from the shell, it runs once after the next boot:
// a number of sessions of fixed length, each after a sensor reset, with the monitoring profile
// so that no host has to read the data. The user LED blinks while it runs. The result is kept
// in NVS, so it survives the power cut between a power bank and the PC.
inline constexpr size_t selftest_max_runs = 20;

struct SelfTestRun {
    uint32_t samples;     // samples stored before the session ended
    uint32_t tag_errors;  // 0 or 1, every session stops at its first tag error
    uint8_t error;        // ErrorClass that ended the session, none if it ran to the end
    uint8_t verdict;      // ErrorClass of the register dump after that error
    uint8_t reset_ok;     // 1 if the sensor reset before the session passed
};

struct SelfTestResult {
    uint8_t armed;  // 1 until the test starts after the next boot
    uint8_t runs_planned;
    uint8_t runs_done;
    uint8_t cs_gpio;
    uint16_t seconds;
    std::array<SelfTestRun, selftest_max_runs> runs;
};

// Stores an armed self-test with the CS pin set now. Touches NVS only, never the SPI bus.
esp_err_t arm_selftest(int runs, int seconds);

// Diagnostic "quiet burst" modes for the IIS3DWB tag fault, see
// docs/diagnostics/spi-fifo-debugging.md section 16. Bits of the mask:
inline constexpr uint8_t quiet_defer = 1;     // process the previous block after the burst
inline constexpr uint8_t quiet_usb_task = 2;  // suspend the TinyUSB task (core 1) during the burst
inline constexpr uint8_t quiet_core0 = 4;     // hold core 0 in a spin loop during the burst
struct QuietStats {
    uint8_t mask;
    uint32_t bursts;           // bursts run with a non-zero mask since the last change
    uint32_t core0_late;       // bursts that started before core 0 was held
    uint32_t longest_hold_us;  // longest time core 0 was held
};
void set_quiet(uint8_t mask);
QuietStats quiet_stats();
esp_err_t read_selftest(SelfTestResult &result);

void run(void *);
Snapshot snapshot();
uint32_t queued_blocks();
State state();
int8_t frequency_trim();
bool start(Profile profile = Profile::full);
// Sets the SPI clock and burst mode for the next session. Only while idle.
bool set_spi(int clock_hz, BurstMode mode, int drive, int cs_gpio, int spi_mode);
const char *burst_mode_name(BurstMode mode);
SpiSettings spi_settings();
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
