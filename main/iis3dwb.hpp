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

// Full scale in g: 2, 4, 8 or 16. The sensitivity doubles with every step, from 0.061 mg per
// count at +/-2 g (datasheet DS12569, table 2 on page 5 and table 30 on page 32).
inline constexpr uint8_t default_range_g = 2;
inline constexpr std::array<uint8_t, 4> ranges_g{2, 4, 8, 16};
constexpr bool valid_range(uint32_t range_g)
{
    for (const uint8_t range : ranges_g) {
        if (range == range_g) {
            return true;
        }
    }
    return false;
}
constexpr float m_s2_per_count(uint8_t range_g)
{
    return 0.061e-3f * static_cast<float>(range_g / 2) * 9.80665f;
}
static_assert(m_s2_per_count(2) == 0.061e-3f * 9.80665f);
// Selects the full scale and checks it by reading CTRL1_XL back. Only while the FIFO is off.
esp_err_t set_range(uint8_t range_g);
uint8_t range_g();
inline constexpr uint8_t who_am_i = 0x7B;
inline constexpr int min_clock_hz = 1'000'000;
inline constexpr int max_clock_hz = 10'000'000;  // fc(SPC) in the datasheet

// Reconnects the sensor at a new SPI clock and checks it with repeated register reads.
// Only call it while no burst is in flight. Returns the register mismatches in mismatches.
esp_err_t set_clock(int clock_hz, uint32_t &mismatches);
// Range and clock for a capture, checked. A sensor that has lost its registers, as after a short
// loss of power, is configured again first. Only while the FIFO is off.
esp_err_t prepare(uint8_t range_g, int clock_hz, uint32_t &mismatches);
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
