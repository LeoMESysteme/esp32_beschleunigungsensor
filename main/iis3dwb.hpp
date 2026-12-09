#pragma once

#include <array>
#include <cstdint>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "xyz_capture.hpp"

namespace iis3dwb {

inline constexpr size_t fifo_entry_bytes = 7;
using Burst = std::array<uint8_t, capture::samples_per_block * fifo_entry_bytes>;

struct FifoStatus {
    uint16_t entries;
    bool overrun;
};

// Sets up the sensor with its FIFO watermark at one block. The INT1 output stays off, so the
// caller polls the FIFO level.
esp_err_t init(int8_t &frequency_trim, uint8_t &sensor_id);
esp_err_t set_fifo(bool enabled);
esp_err_t fifo_status(FifoStatus &status);
inline constexpr int default_clock_hz = 5'000'000;
inline constexpr int max_clock_hz = 10'000'000;  // fc(SPC) in the datasheet

// Reconnects the sensor at a new SPI clock and checks it with repeated register reads.
// Only call it while no burst is in flight. Returns the register mismatches in mismatches.
esp_err_t set_clock(int clock_hz, uint32_t &mismatches);
int clock_hz();
// Clock the driver actually set, in kHz.
int actual_clock_khz();

// Polling burst into buffer 0: the CPU waits for the transfer.
esp_err_t read_burst(const Burst *&out);
// Interrupt burst through DMA into buffer slot (0 or 1). At most one burst may be in flight,
// and no other SPI call may start until finish_burst() has returned it.
esp_err_t start_burst(int slot);
esp_err_t finish_burst(const Burst *&out, TickType_t timeout);
const Burst &buffer(int slot);
void read_diagnostics(char *output, size_t capacity);

}  // namespace iis3dwb
