#pragma once

#include <array>
#include <cstdint>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "xyz_capture.hpp"

// IIS3DWB driver. Every function here talks to the sensor over SPI2 and must run in the capture
// task. Only call one while no burst is in flight.
namespace iis3dwb {

inline constexpr size_t fifo_entry_bytes = 7;
using Burst = std::array<uint8_t, capture::samples_per_block * fifo_entry_bytes>;

struct FifoStatus {
    uint16_t entries;
    bool overrun;
};

inline constexpr int probe_clock_hz = 1'000'000;
inline constexpr int default_clock_hz = 5'000'000;
inline constexpr int max_clock_hz = 10'000'000;  // fc(SPC) in the datasheet

// Opens SPI2 with DMA, connects the sensor at 1 MHz and reads WHO_AM_I.
esp_err_t open(uint8_t &sensor_id);
// Writes the capture configuration and reads every write back. Leaves the accelerometer running
// and the FIFO in bypass mode. Reads the frequency trim.
esp_err_t configure(int8_t &frequency_trim);
// Routes the INT1 rising edge to `watermark_isr`.
esp_err_t attach_interrupt(void (*watermark_isr)(void *));
// Software reset as in AN5444 page 20: power down, SW_RESET, wait until it clears.
// Leaves every register at its reset value. Call configure() afterwards.
esp_err_t software_reset();

esp_err_t set_fifo(bool enabled);
esp_err_t fifo_status(FifoStatus &status);

// Reconnects the sensor at a new SPI clock. No register check.
esp_err_t set_clock(int clock_hz);
int clock_hz();
// Clock the driver actually set, in kHz.
int actual_clock_khz();
// Reinitialises SPI2 with or without a DMA channel. Without DMA the driver moves at most 64 bytes
// per transaction, so read_burst() then splits a burst into reads of whole FIFO entries.
esp_err_t set_bus_dma(bool enabled);
// Pad drive strength of SCK, MOSI and CS, 0 (weakest) to 3. ESP-IDF default is 2.
// Applied to the pins now. Call after set_bus_dma() and set_clock().
esp_err_t set_drive(int level);
int drive();
// Chip-select pin for diagnostics: GPIO4 (pad D3, default) or GPIO5 (pad D4). Reconnects the
// sensor on the new pin and releases the old one.
esp_err_t set_cs(int gpio);
int cs_gpio();
// SPI mode for diagnostics: 0 (default, SCK idles low) or 3 (SCK idles high). The sensor
// datasheet draws its SPI protocol in mode 3 (DS12569, page 12). Reconnects the sensor.
esp_err_t set_spi_mode(int mode);
int spi_mode();
bool bus_dma();

// Polling burst into buffer 0: the CPU waits for the transfer. With a DMA bus the driver still
// moves the payload by DMA. Only set_bus_dma(false) takes DMA out of the path.
esp_err_t read_burst(const Burst *&out);
// Interrupt burst through DMA into buffer slot (0 or 1). At most one burst may be in flight,
// and no other SPI call may start until finish_burst() has returned it.
esp_err_t start_burst(int slot);
esp_err_t finish_burst(const Burst *&out, TickType_t timeout);
const Burst &buffer(int slot);
void read_diagnostics(char *output, size_t capacity);

// Register diagnostics ----------------------------------------------------------------------

enum class RegisterKind : uint8_t {
    config,  // written by configure(), or left at its reset value on purpose
    fixed,   // read-only constant
    status,  // changes on its own, never compared
    trim,    // factory value, compared with the value read at configure()
};

struct RegisterSpec {
    const char *name;
    uint8_t address;
    uint8_t expected;  // configured value. FIFO_CTRL4 holds 0x06 while the FIFO records.
    uint8_t reset;     // after power-on or software reset, DS12569 table 8
    uint8_t mask;      // compared bits. Self-clearing command bits are left out.
    RegisterKind kind;
};

inline constexpr size_t register_count = 22;
const std::array<RegisterSpec, register_count> &registers();
// Expected value of registers()[index]. fifo_on selects FIFO_CTRL4 0x06 instead of 0x00.
uint8_t expected_value(size_t index, bool fifo_on);
// True if the masked value equals the expected value. Status registers always match.
bool register_matches(size_t index, uint8_t value, bool fifo_on);

struct RegisterDump {
    esp_err_t error;  // first driver error, ESP_OK if every read went through
    std::array<uint8_t, register_count> value;
};

// Reads every register in registers() once. It never reads FIFO_DATA_OUT (78h) or a
// clear-on-read interrupt source. Reading FIFO_STATUS2 clears FIFO_OVR_LATCHED and
// COUNTER_BDR_IA. The dump keeps the values read.
esp_err_t dump_registers(RegisterDump &dump);

struct DumpSummary {
    uint8_t mismatches;      // configured registers that differ from the expected value
    uint8_t at_reset_value;  // of those, how many hold exactly their reset value
    bool who_am_i_ok;
    bool uniform;  // all registers read the same byte, typically 0x00 or 0xFF
};
DumpSummary summarize(const RegisterDump &dump, bool fifo_on);

// Repeated reads of registers with known contents. A marginal clock shows up as scattered
// mismatches, lost configuration as every read of a register returning its reset value.
inline constexpr size_t check_register_count = 4;
inline constexpr uint32_t check_rounds = 256;
inline constexpr size_t check_histogram = 4;

struct ValueCount {
    uint8_t value;
    uint32_t count;
};

struct CheckRegister {
    uint8_t address;
    uint8_t expected;
    uint32_t mismatches;
    std::array<ValueCount, check_histogram> values;  // first distinct values received
    uint32_t other_values;                           // reads of values beyond the histogram
};

struct BadRead {
    bool valid;
    uint32_t round;
    uint8_t address;
    uint8_t value;
};

struct CheckReport {
    uint32_t rounds;
    uint32_t mismatches;
    esp_err_t driver_error;
    uint32_t driver_error_round;
    int actual_khz;
    int64_t duration_us;
    std::array<CheckRegister, check_register_count> reg;
    BadRead first_bad;
    BadRead last_bad;
};

esp_err_t check_registers(CheckReport &report);

// The last write that read back differently during configure() or software_reset().
struct WriteError {
    bool valid;
    uint8_t address;
    uint8_t written;
    uint8_t read;
    esp_err_t error;
};
WriteError last_write_error();

// Diagnostic sentinel: configure() sets TIMESTAMP_EN in CTRL10_C (19h), above CTRL3_C (12h).
// A power-on or software reset clears it. A run of zero writes from address 00h, as a CS
// glitch in a burst would cause, stops at CTRL3_C when IF_INC clears, and leaves it set.
void set_sentinel(bool enabled);
bool sentinel();
// I2C_disable in CTRL4_C (13h). The sensor powers up with I2C enabled next to SPI, and the CS
// pull-up on. configure() writes the bit, so call configure() or software_reset() afterwards.
void set_i2c_disabled(bool disabled);
bool i2c_disabled();

// Diagnostics for the INT1 hypothesis (docs/diagnostics/usb-rohdaten-int1-hypothese.md):
// whether the FIFO watermark drives INT1 (INT1_CTRL 0Dh = 0x08) or INT1 stays off (0x00), and
// the watermark WTM[8:0] in FIFO_CTRL1 (07h) and FIFO_CTRL2 (08h). Both apply at the next
// configure(). With INT1 off the capture task reads the FIFO on its 4 ms wait timeout.
void set_int1_enabled(bool enabled);
bool int1_enabled();
void set_watermark(uint16_t entries);
uint16_t watermark();

}  // namespace iis3dwb
