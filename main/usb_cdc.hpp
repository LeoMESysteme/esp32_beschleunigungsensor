#pragma once

#include <cstdint>

#include "esp_err.h"
#include "transport.hpp"

// The XIAO's native USB port with two CDC interfaces: MI_00 carries the data stream and MI_02
// the shell. This is the only module that uses TinyUSB.
namespace usb_cdc {

esp_err_t init();
transport::Port &data_port();
transport::Port &shell_port();

// Diagnostic USB gate for the IIS3DWB tag fault, see docs/diagnostics/spi-fifo-debugging.md
// section 15. When it is on, both ports start a USB IN transfer only in a short window after
// an SPI access of the capture task ends, at most `budget` bytes at a time, and only when the
// previous transfer has finished. Host-to-device (OUT) traffic is not gated.
struct GateStats {
    bool on;
    uint32_t window_us;
    uint32_t budget;
    uint32_t bursts;           // FIFO bursts since the last reset of the counters
    uint32_t bursts_usb_busy;  // of those, bursts that started while USB IN data was pending
    uint32_t writes_held;      // writes that the gate turned away
};

void set_gate(bool on, uint32_t window_us, uint32_t budget);
GateStats gate_stats();
void reset_gate_stats();

// Called by the capture task. spi_begin() and spi_end() bracket every SPI access of a running
// capture. note_burst() marks the start of a FIFO burst and counts whether USB was sending.
// They are counted with the gate off too, as a baseline.
void spi_begin();
void spi_end();
void note_burst();

}  // namespace usb_cdc
