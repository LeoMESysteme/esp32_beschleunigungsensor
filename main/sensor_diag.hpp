#pragma once

#include <array>
#include <cstdint>
#include <mutex>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "iis3dwb.hpp"
#include "xyz_capture.hpp"

// Sensor and SPI diagnostics. The capture task records them; the shell reads them. Every SPI
// access, including the ones the shell asks for, runs in the capture task.
// See docs/diagnostics/spi-fifo-debugging.md.
namespace capture {

enum class DumpPoint : uint8_t {
    before_init,         // at 1 MHz after WHO_AM_I, before any write
    after_init,          // at the capture clock after configure() or a sensor reset
    before_fifo_enable,  // each session, after the register check
    after_fifo_enable,   // each session, right after FIFO_CTRL4 = continuous
    after_error,         // after a failed check or session, before the FIFO is stopped
    after_fifo_disable,  // each session, after FIFO_CTRL4 = bypass
    manual,              // shell command spi regs
    after_reset,         // right after SW_RESET, before configure()
    count,
};
const char *dump_point_name(DumpPoint point);

enum class ErrorClass : uint8_t {
    none,
    spi_transport,           // driver error, wrong WHO_AM_I or every byte the same
    register_config,         // configuration differs, not as a whole reset pattern
    sensor_reset_suspected,  // configured registers read their reset values, WHO_AM_I is right
    fifo,                    // overrun, stall or impossible FIFO level
    tag_sequence,            // bad tag, parity or slot sequence in a FIFO burst
    dma,                     // a DMA burst did not complete
};
const char *error_class_name(ErrorClass kind);

struct DumpRecord {
    bool valid;
    bool fifo_on;  // FIFO_CTRL4 expected as continuous mode
    uint32_t session;
    uint64_t time_us;
    iis3dwb::RegisterDump dump;
};

struct ErrorRecord {
    bool valid;
    ErrorClass kind;
    ErrorClass dump_verdict;  // what the register dump after the error looked like
    esp_err_t error;
    uint32_t session;
    uint64_t time_us;
    std::array<char, 64> text;
};

struct TagFault {
    bool valid;
    uint32_t session;
    BurstMode mode;
    uint64_t time_us;
    uint64_t since_start_us;  // from FIFO enable to reading the bad burst
    uint64_t samples_before;  // valid samples of the session before the bad burst
    uint8_t buffer_slot;      // DMA buffer the burst landed in
    uint16_t fifo_entries;    // FIFO level read before the burst
    uint8_t entry;
    uint16_t offset;  // byte offset of the bad tag in the burst
    uint8_t tag;
    int8_t slot;
    int8_t expected_slot;  // -1 for the first entry of a session
    uint16_t bytes_from_offset;
    uint16_t zero_bytes_from_offset;
    uint16_t ff_bytes_from_offset;
    bool has_previous;
    iis3dwb::Burst bad;
    iis3dwb::Burst previous;  // last burst that passed the check
};

struct SessionRecord {
    bool valid;
    uint32_t number;
    BurstMode mode;
    int clock_khz;
    uint64_t start_us;  // FIFO enable
    uint64_t end_us;
    uint64_t samples;
    uint32_t fifo_overruns;
    uint32_t spi_errors;
    uint32_t tag_errors;
    uint16_t last_fifo_entries;
    std::array<char, 64> diagnostic;
};

struct Diagnostics {
    uint32_t sessions;
    uint32_t resets;  // sensor reset commands
    esp_err_t init_error;
    bool check_valid;
    uint64_t check_us;
    iis3dwb::CheckReport check;
    iis3dwb::WriteError write_error;
    SessionRecord last_session;
    ErrorRecord last_error;
    TagFault tag_fault;
    std::array<DumpRecord, static_cast<size_t>(DumpPoint::count)> dumps;
};

// Classifies a register dump: none, spi_transport, register_config or sensor_reset_suspected.
ErrorClass classify_dump(const iis3dwb::RegisterDump &dump, bool fifo_on);

enum class DiagRequest : uint8_t { none, dump, check, reset };

// Runs `request` in the capture task and waits for it. Refused with ESP_ERR_INVALID_STATE
// while a capture starts or records. One caller at a time.
esp_err_t request_diagnostics(DiagRequest request);

// Locks the diagnostics so the capture task cannot change them while they are read.
class DiagnosticsView {
public:
    DiagnosticsView();
    const Diagnostics &operator*() const;
    const Diagnostics *operator->() const;

private:
    std::unique_lock<std::mutex> lock_;
};

}  // namespace capture
