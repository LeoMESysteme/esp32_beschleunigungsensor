#pragma once

#include <array>
#include <cstdint>

#include "esp_err.h"
#include "xyz_capture.hpp"

namespace iis3dwb {

inline constexpr size_t fifo_entry_bytes = 7;
using Burst = std::array<uint8_t, capture::samples_per_block * fifo_entry_bytes>;

struct FifoStatus {
    uint16_t entries;
    bool overrun;
};

esp_err_t init(void (*watermark_isr)(void *), int8_t &frequency_trim, uint8_t &sensor_id);
esp_err_t set_fifo(bool enabled);
esp_err_t fifo_status(FifoStatus &status);
esp_err_t read_burst(const Burst *&out);
void read_diagnostics(char *output, size_t capacity);

}  // namespace iis3dwb
