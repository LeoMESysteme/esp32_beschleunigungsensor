#include "iis3dwb.hpp"

#include <algorithm>
#include <cstdio>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace iis3dwb {
namespace {

constexpr char TAG[] = "iis3dwb";
constexpr gpio_num_t PIN_CS_DEFAULT = GPIO_NUM_4;
constexpr gpio_num_t PIN_CS_ALTERNATE = GPIO_NUM_5;
constexpr gpio_num_t PIN_SCK = GPIO_NUM_7;
constexpr gpio_num_t PIN_MISO = GPIO_NUM_8;
constexpr gpio_num_t PIN_MOSI = GPIO_NUM_9;
constexpr gpio_num_t PIN_INT1 = GPIO_NUM_2;

constexpr uint8_t REG_FIFO_CTRL1 = 0x07;
constexpr uint8_t REG_FIFO_CTRL2 = 0x08;
constexpr uint8_t REG_FIFO_CTRL3 = 0x09;
constexpr uint8_t REG_FIFO_CTRL4 = 0x0A;
constexpr uint8_t REG_INT1_CTRL = 0x0D;
constexpr uint8_t REG_WHO_AM_I = 0x0F;
constexpr uint8_t REG_CTRL1_XL = 0x10;
constexpr uint8_t REG_CTRL3_C = 0x12;
constexpr uint8_t REG_CTRL6_C = 0x15;
constexpr uint8_t REG_FIFO_STATUS1 = 0x3A;
constexpr uint8_t REG_INTERNAL_FREQ_FINE = 0x63;
constexpr uint8_t REG_FIFO_DATA_OUT_TAG = 0x78;

constexpr uint8_t WHO_AM_I_VALUE = 0x7B;
constexpr uint8_t CTRL3_C_CONFIG = 0x44;  // BDU and IF_INC
constexpr uint8_t CTRL3_C_SW_RESET = 0x01;
constexpr uint8_t FIFO_CTRL3_CONFIG = 0x0A;  // batch at 26667 Hz
constexpr uint8_t INT1_CTRL_CONFIG = 0x08;   // FIFO threshold on INT1
constexpr uint8_t CTRL1_XL_CONFIG = 0xA0;    // 26.667 kHz, +/-2 g
// Without DMA the ESP-IDF SPI master moves at most 64 bytes per transaction.
// Nine FIFO entries are 63 bytes, so each read starts on an entry boundary at 78h.
constexpr size_t NODMA_ENTRIES = 9;
constexpr int64_t SW_RESET_TIMEOUT_US = 10'000;

// Indices into REGISTERS. Keep them in step with the table.
constexpr size_t INDEX_FIFO_CTRL1 = 1;
constexpr size_t INDEX_FIFO_CTRL2 = 2;
constexpr size_t INDEX_FIFO_CTRL4 = 4;
constexpr size_t INDEX_INT1_CTRL = 7;
constexpr size_t INDEX_WHO_AM_I = 9;
constexpr size_t INDEX_CTRL4_C = 12;
constexpr size_t INDEX_CTRL10_C = 17;
constexpr uint8_t CTRL4_C_I2C_DISABLE = 0x04;
constexpr size_t INDEX_TRIM = 21;
// Sentinel for diagnostics: TIMESTAMP_EN in CTRL10_C (19h). It starts the timestamp counter
// only. The timestamp is not batched in the FIFO, because DEC_TS_BATCH stays 00.
constexpr uint8_t CTRL10_C_SENTINEL = 0x20;

// DS12569 rev 8: register map (table 8, page 26) and register descriptions (pages 27-46).
// Bits marked "must be set to 0" are compared, because they read back what was written.
constexpr std::array<RegisterSpec, register_count> REGISTERS{{
    {"PIN_CTRL", 0x02, 0x3F, 0x3F, 0xFF, RegisterKind::config},
    {"FIFO_CTRL1", REG_FIFO_CTRL1, capture::samples_per_block, 0x00, 0xFF, RegisterKind::config},
    {"FIFO_CTRL2", REG_FIFO_CTRL2, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"FIFO_CTRL3", REG_FIFO_CTRL3, FIFO_CTRL3_CONFIG, 0x00, 0xFF, RegisterKind::config},
    {"FIFO_CTRL4", REG_FIFO_CTRL4, 0x00, 0x00, 0xFF, RegisterKind::config},
    // RST_COUNTER_BDR (bit 6) clears itself.
    {"COUNTER_BDR1", 0x0B, 0x00, 0x00, 0xBF, RegisterKind::config},
    {"COUNTER_BDR2", 0x0C, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"INT1_CTRL", REG_INT1_CTRL, INT1_CTRL_CONFIG, 0x00, 0xFF, RegisterKind::config},
    {"INT2_CTRL", 0x0E, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"WHO_AM_I", REG_WHO_AM_I, WHO_AM_I_VALUE, WHO_AM_I_VALUE, 0xFF, RegisterKind::fixed},
    {"CTRL1_XL", REG_CTRL1_XL, CTRL1_XL_CONFIG, 0x00, 0xFF, RegisterKind::config},
    // BOOT (bit 7) and SW_RESET (bit 0) clear themselves. IF_INC (bit 2) resets to 1.
    {"CTRL3_C", REG_CTRL3_C, CTRL3_C_CONFIG, 0x04, 0x7E, RegisterKind::config},
    {"CTRL4_C", 0x13, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"CTRL5_C", 0x14, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"CTRL6_C", REG_CTRL6_C, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"CTRL7_C", 0x16, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"CTRL8_XL", 0x17, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"CTRL10_C", 0x19, 0x00, 0x00, 0xFF, RegisterKind::config},
    {"STATUS_REG", 0x1E, 0x00, 0x00, 0x00, RegisterKind::status},
    {"FIFO_STATUS1", REG_FIFO_STATUS1, 0x00, 0x00, 0x00, RegisterKind::status},
    {"FIFO_STATUS2", 0x3B, 0x00, 0x00, 0x00, RegisterKind::status},
    {"FREQ_FINE", REG_INTERNAL_FREQ_FINE, 0x00, 0x00, 0xFF, RegisterKind::trim},
}};
static_assert(REGISTERS[INDEX_FIFO_CTRL1].address == REG_FIFO_CTRL1);
static_assert(REGISTERS[INDEX_FIFO_CTRL2].address == REG_FIFO_CTRL2);
static_assert(REGISTERS[INDEX_FIFO_CTRL4].address == REG_FIFO_CTRL4);
static_assert(REGISTERS[INDEX_INT1_CTRL].address == REG_INT1_CTRL);
static_assert(REGISTERS[INDEX_WHO_AM_I].address == REG_WHO_AM_I);
static_assert(REGISTERS[INDEX_TRIM].address == REG_INTERNAL_FREQ_FINE);
static_assert(REGISTERS[INDEX_CTRL10_C].address == 0x19);
static_assert(REGISTERS[INDEX_CTRL4_C].address == 0x13);

// Registers check_registers() reads in every round. CTRL3_C, FIFO_CTRL3 and INT1_CTRL differ
// from their reset value, so a sensor that lost its configuration fails 3 of 4 reads.
constexpr std::array<uint8_t, check_register_count> CHECK_ADDRESSES{REG_WHO_AM_I, REG_CTRL3_C,
                                                                    REG_FIFO_CTRL3, REG_INT1_CTRL};

spi_device_handle_t spi;
int current_clock_hz;
bool bus_open;
bool bus_has_dma;
uint8_t configured_trim;
bool trim_known;
bool sentinel_enabled;
bool i2c_off;
bool int1_on = true;
uint16_t watermark_entries = capture::samples_per_block;
gpio_num_t pin_cs = PIN_CS_DEFAULT;
int drive_level = 2;
int bus_mode = 0;
WriteError write_error;
DMA_ATTR std::array<Burst, 2> bursts;
static_assert(sizeof(Burst) % 4 == 0, "each burst buffer must stay word-aligned for DMA");
std::array<spi_transaction_t, 2> burst_transactions;

esp_err_t add_device(int clock_hz)
{
    spi_device_interface_config_t config{};
    config.command_bits = 8;
    config.mode = static_cast<uint8_t>(bus_mode);
    config.clock_speed_hz = clock_hz;
    config.spics_io_num = pin_cs;
    config.queue_size = 1;
    const esp_err_t error = spi_bus_add_device(SPI2_HOST, &config, &spi);
    current_clock_hz = error == ESP_OK ? clock_hz : 0;
    if (error != ESP_OK) {
        spi = nullptr;
    }
    return error;
}

esp_err_t initialise_bus(bool dma)
{
    spi_bus_config_t bus{};
    bus.sclk_io_num = PIN_SCK;
    bus.miso_io_num = PIN_MISO;
    bus.mosi_io_num = PIN_MOSI;
    bus.quadwp_io_num = -1;
    bus.quadhd_io_num = -1;
    bus.data4_io_num = -1;
    bus.data5_io_num = -1;
    bus.data6_io_num = -1;
    bus.data7_io_num = -1;
    bus.max_transfer_sz = dma ? sizeof(Burst) : 0;
    ESP_RETURN_ON_ERROR(
        spi_bus_initialize(SPI2_HOST, &bus, dma ? SPI_DMA_CH_AUTO : SPI_DMA_DISABLED), TAG,
        "SPI init");
    bus_open = true;
    bus_has_dma = dma;
    return ESP_OK;
}

esp_err_t read_inline(uint8_t reg, uint8_t length, spi_transaction_t &transaction)
{
    transaction = {};
    if (!spi) {
        return ESP_ERR_INVALID_STATE;
    }
    transaction.flags = SPI_TRANS_USE_RXDATA;
    transaction.cmd = reg | 0x80;
    transaction.length = length * 8;
    return spi_device_polling_transmit(spi, &transaction);
}

esp_err_t read_reg(uint8_t reg, uint8_t &value)
{
    spi_transaction_t transaction{};
    const esp_err_t error = read_inline(reg, 1, transaction);
    value = transaction.rx_data[0];
    return error;
}

esp_err_t write_reg(uint8_t reg, uint8_t value)
{
    if (!spi) {
        return ESP_ERR_INVALID_STATE;
    }
    spi_transaction_t transaction{};
    transaction.flags = SPI_TRANS_USE_TXDATA;
    transaction.cmd = reg;
    transaction.length = 8;
    transaction.tx_data[0] = value;
    return spi_device_polling_transmit(spi, &transaction);
}

// Writes a register and reads it back. `mask` leaves out self-clearing bits.
esp_err_t write_verified(uint8_t reg, uint8_t value, uint8_t mask = 0xFF)
{
    uint8_t read = 0;
    esp_err_t error = write_reg(reg, value);
    if (error == ESP_OK) {
        error = read_reg(reg, read);
    }
    if (error == ESP_OK && ((read ^ value) & mask) != 0) {
        error = ESP_ERR_INVALID_RESPONSE;
    }
    if (error != ESP_OK) {
        write_error = {true, reg, value, read, error};
        ESP_LOGE(TAG, "write 0x%02X = 0x%02X read back 0x%02X: %s", reg, value, read,
                 esp_err_to_name(error));
    }
    return error;
}

void prepare_burst(spi_transaction_t &transaction, uint8_t *buffer, size_t entries)
{
    // Keep the address in the command phase so the DMA payload is word-aligned.
    // The sensor wraps from FIFO_DATA_OUT_Z_H back to FIFO_DATA_OUT_TAG (AN5444, page 35).
    transaction = {};
    transaction.cmd = REG_FIFO_DATA_OUT_TAG | 0x80;
    transaction.length = entries * fifo_entry_bytes * 8;
    transaction.rx_buffer = buffer;
}

void count_value(CheckRegister &reg, uint8_t value)
{
    for (auto &seen : reg.values) {
        if (seen.count == 0) {
            seen = {value, 1};
            return;
        }
        if (seen.value == value) {
            ++seen.count;
            return;
        }
    }
    ++reg.other_values;
}

}  // namespace

esp_err_t open(uint8_t &sensor_id)
{
    sensor_id = 0;
    ESP_RETURN_ON_ERROR(initialise_bus(true), TAG, "SPI bus");
    ESP_RETURN_ON_ERROR(add_device(probe_clock_hz), TAG, "probe device");
    // Boot takes up to 10 ms after power-on (AN5444, page 6).
    vTaskDelay(pdMS_TO_TICKS(20) + 1);
    ESP_RETURN_ON_ERROR(read_reg(REG_WHO_AM_I, sensor_id), TAG, "WHO_AM_I at 1 MHz");
    ESP_LOGI(TAG, "WHO_AM_I = 0x%02X", sensor_id);
    ESP_RETURN_ON_FALSE(sensor_id == WHO_AM_I_VALUE, ESP_ERR_NOT_FOUND, TAG,
                        "unexpected sensor ID");
    return ESP_OK;
}

esp_err_t configure(int8_t &frequency_trim)
{
    ESP_RETURN_ON_ERROR(write_verified(REG_CTRL1_XL, 0), TAG, "power down before configuration");
    ESP_RETURN_ON_ERROR(write_verified(REG_FIFO_CTRL4, 0), TAG, "FIFO bypass");
    ESP_RETURN_ON_ERROR(write_verified(REG_CTRL3_C, CTRL3_C_CONFIG, 0x7E), TAG,
                        "BDU and address increment");
    ESP_RETURN_ON_ERROR(
        write_verified(REGISTERS[INDEX_CTRL4_C].address, i2c_off ? CTRL4_C_I2C_DISABLE : 0), TAG,
        "I2C_disable");
    ESP_RETURN_ON_ERROR(write_verified(REG_CTRL6_C, 0), TAG, "enable XYZ");
    ESP_RETURN_ON_ERROR(write_verified(REG_FIFO_CTRL1, expected_value(INDEX_FIFO_CTRL1, false)),
                        TAG, "FIFO watermark");
    ESP_RETURN_ON_ERROR(write_verified(REG_FIFO_CTRL2, expected_value(INDEX_FIFO_CTRL2, false)),
                        TAG, "FIFO watermark high bit");
    ESP_RETURN_ON_ERROR(write_verified(REG_FIFO_CTRL3, FIFO_CTRL3_CONFIG), TAG,
                        "full FIFO sample rate");
    ESP_RETURN_ON_ERROR(write_verified(REG_INT1_CTRL, expected_value(INDEX_INT1_CTRL, false)), TAG,
                        "route watermark to INT1");
    ESP_RETURN_ON_ERROR(write_verified(REG_CTRL1_XL, CTRL1_XL_CONFIG), TAG,
                        "enable 26.667 kHz at +/-2 g");
    ESP_RETURN_ON_ERROR(
        write_verified(REGISTERS[INDEX_CTRL10_C].address, sentinel_enabled ? CTRL10_C_SENTINEL : 0),
        TAG, "sentinel");
    uint8_t trim = 0;
    ESP_RETURN_ON_ERROR(read_reg(REG_INTERNAL_FREQ_FINE, trim), TAG, "frequency trim");
    configured_trim = trim;
    trim_known = true;
    frequency_trim = static_cast<int8_t>(trim);
    // Allow at least 12 samples to settle with the default filter.
    vTaskDelay(pdMS_TO_TICKS(2) + 1);
    return ESP_OK;
}

esp_err_t attach_interrupt(void (*watermark_isr)(void *))
{
    gpio_config_t input{};
    input.pin_bit_mask = 1ULL << PIN_INT1;
    input.mode = GPIO_MODE_INPUT;
    input.intr_type = GPIO_INTR_POSEDGE;
    ESP_RETURN_ON_ERROR(gpio_config(&input), TAG, "INT1 input");
    ESP_RETURN_ON_ERROR(gpio_install_isr_service(0), TAG, "install GPIO ISR");
    ESP_RETURN_ON_ERROR(gpio_isr_handler_add(PIN_INT1, watermark_isr, nullptr), TAG, "INT1 ISR");
    return ESP_OK;
}

esp_err_t software_reset()
{
    // AN5444 page 20: power down, set SW_RESET, then poll until the bit clears (about 50 us).
    ESP_RETURN_ON_ERROR(write_verified(REG_CTRL1_XL, 0), TAG, "power down before reset");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL3_C, 0x04 | CTRL3_C_SW_RESET), TAG, "SW_RESET");
    const int64_t start = esp_timer_get_time();
    uint8_t ctrl3 = CTRL3_C_SW_RESET;
    while (ctrl3 & CTRL3_C_SW_RESET) {
        ESP_RETURN_ON_ERROR(read_reg(REG_CTRL3_C, ctrl3), TAG, "SW_RESET status");
        ESP_RETURN_ON_FALSE(esp_timer_get_time() - start < SW_RESET_TIMEOUT_US, ESP_ERR_TIMEOUT,
                            TAG, "SW_RESET did not clear");
    }
    ESP_LOGI(TAG, "software reset done after %lld us",
             static_cast<long long>(esp_timer_get_time() - start));
    return ESP_OK;
}

esp_err_t set_fifo(bool enabled)
{
    return write_reg(REG_FIFO_CTRL4, enabled ? 0x06 : 0x00);
}

esp_err_t fifo_status(FifoStatus &status)
{
    spi_transaction_t response{};
    esp_err_t error = read_inline(REG_FIFO_STATUS1, 2, response);
    const uint8_t high = response.rx_data[1];
    status.entries = static_cast<uint16_t>(response.rx_data[0] | ((high & 3) << 8));
    status.overrun = (high & 0x48) != 0;  // Live and latched overrun flags.
    return error;
}

esp_err_t set_clock(int clock_hz)
{
    ESP_RETURN_ON_FALSE(clock_hz >= probe_clock_hz && clock_hz <= max_clock_hz, ESP_ERR_INVALID_ARG,
                        TAG, "clock out of range");
    if (clock_hz != current_clock_hz || !spi) {
        if (spi) {
            ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove device");
            spi = nullptr;
        }
        ESP_RETURN_ON_ERROR(add_device(clock_hz), TAG, "add device at new clock");
        ESP_LOGI(TAG, "SPI clock %d kHz", actual_clock_khz());
    }
    return ESP_OK;
}

int clock_hz()
{
    return current_clock_hz;
}

int actual_clock_khz()
{
    int khz = 0;
    return spi && spi_device_get_actual_freq(spi, &khz) == ESP_OK ? khz : 0;
}

esp_err_t set_bus_dma(bool enabled)
{
    if (bus_open && enabled == bus_has_dma && spi) {
        return ESP_OK;
    }
    const int clock = current_clock_hz ? current_clock_hz : probe_clock_hz;
    if (spi) {
        ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove device");
        spi = nullptr;
    }
    if (bus_open) {
        ESP_RETURN_ON_ERROR(spi_bus_free(SPI2_HOST), TAG, "free SPI bus");
        bus_open = false;
    }
    ESP_RETURN_ON_ERROR(initialise_bus(enabled), TAG, "SPI bus");
    ESP_RETURN_ON_ERROR(add_device(clock), TAG, "add device");
    ESP_LOGI(TAG, "SPI bus %s DMA", enabled ? "with" : "without");
    return ESP_OK;
}

bool bus_dma()
{
    return bus_has_dma;
}

esp_err_t set_drive(int level)
{
    ESP_RETURN_ON_FALSE(level >= 0 && level <= 3, ESP_ERR_INVALID_ARG, TAG, "drive level");
    const auto cap = static_cast<gpio_drive_cap_t>(level);
    for (const gpio_num_t pin : {PIN_SCK, PIN_MOSI, pin_cs}) {
        ESP_RETURN_ON_ERROR(gpio_set_drive_capability(pin, cap), TAG, "drive strength");
    }
    drive_level = level;
    return ESP_OK;
}

int drive()
{
    return drive_level;
}

esp_err_t set_cs(int gpio)
{
    ESP_RETURN_ON_FALSE(gpio == PIN_CS_DEFAULT || gpio == PIN_CS_ALTERNATE, ESP_ERR_INVALID_ARG,
                        TAG, "CS pin");
    if (gpio == pin_cs && spi) {
        return ESP_OK;
    }
    const int clock = current_clock_hz ? current_clock_hz : probe_clock_hz;
    if (spi) {
        ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove device");
        spi = nullptr;
    }
    if (gpio != pin_cs) {
        ESP_RETURN_ON_ERROR(gpio_reset_pin(pin_cs), TAG, "release old CS");
        pin_cs = static_cast<gpio_num_t>(gpio);
    }
    ESP_RETURN_ON_ERROR(add_device(clock), TAG, "add device on new CS");
    ESP_LOGI(TAG, "CS on GPIO%d", gpio);
    return ESP_OK;
}

int cs_gpio()
{
    return pin_cs;
}

esp_err_t set_spi_mode(int mode)
{
    ESP_RETURN_ON_FALSE(mode == 0 || mode == 3, ESP_ERR_INVALID_ARG, TAG, "SPI mode");
    if (mode == bus_mode && spi) {
        return ESP_OK;
    }
    const int clock = current_clock_hz ? current_clock_hz : probe_clock_hz;
    if (spi) {
        ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove device");
        spi = nullptr;
    }
    bus_mode = mode;
    ESP_RETURN_ON_ERROR(add_device(clock), TAG, "add device in new mode");
    ESP_LOGI(TAG, "SPI mode %d", mode);
    return ESP_OK;
}

int spi_mode()
{
    return bus_mode;
}

esp_err_t read_burst(const Burst *&out)
{
    out = &bursts[0];
    if (!spi) {
        return ESP_ERR_INVALID_STATE;
    }
    spi_transaction_t transaction{};
    if (bus_has_dma) {
        prepare_burst(transaction, bursts[0].data(), capture::samples_per_block);
        return spi_device_polling_transmit(spi, &transaction);
    }
    // Each read starts at FIFO_DATA_OUT_TAG and takes whole entries, so the FIFO sees the same
    // sequence of entry reads as in one long burst.
    for (size_t entry = 0; entry < capture::samples_per_block; entry += NODMA_ENTRIES) {
        const size_t count = std::min(NODMA_ENTRIES, capture::samples_per_block - entry);
        prepare_burst(transaction, bursts[0].data() + entry * fifo_entry_bytes, count);
        ESP_RETURN_ON_ERROR(spi_device_polling_transmit(spi, &transaction), TAG, "FIFO read");
    }
    return ESP_OK;
}

esp_err_t start_burst(int slot)
{
    if (!spi || !bus_has_dma) {
        return ESP_ERR_INVALID_STATE;
    }
    prepare_burst(burst_transactions[slot], bursts[slot].data(), capture::samples_per_block);
    return spi_device_queue_trans(spi, &burst_transactions[slot], 0);
}

esp_err_t finish_burst(const Burst *&out, TickType_t timeout)
{
    spi_transaction_t *done = nullptr;
    ESP_RETURN_ON_ERROR(spi_device_get_trans_result(spi, &done, timeout), TAG, "burst result");
    const int slot = done == &burst_transactions[1] ? 1 : 0;
    ESP_RETURN_ON_FALSE(done == &burst_transactions[slot], ESP_ERR_INVALID_STATE, TAG,
                        "unexpected transaction");
    out = &bursts[slot];
    return ESP_OK;
}

const Burst &buffer(int slot)
{
    return bursts[slot];
}

void read_diagnostics(char *output, size_t capacity)
{
    uint8_t values[4];
    size_t i = 0;
    for (const uint8_t reg : {REG_WHO_AM_I, REG_CTRL1_XL, REG_FIFO_CTRL3, REG_FIFO_CTRL4}) {
        uint8_t value = 0;
        values[i++] = read_reg(reg, value) == ESP_OK ? value : 0xFF;
    }
    std::snprintf(output, capacity, "id=%02X xl=%02X bdr=%02X fifo=%02X", values[0], values[1],
                  values[2], values[3]);
}

const std::array<RegisterSpec, register_count> &registers()
{
    return REGISTERS;
}

uint8_t expected_value(size_t index, bool fifo_on)
{
    if (index == INDEX_FIFO_CTRL4 && fifo_on) {
        return 0x06;
    }
    if (index == INDEX_TRIM) {
        return configured_trim;
    }
    if (index == INDEX_CTRL4_C && i2c_off) {
        return CTRL4_C_I2C_DISABLE;
    }
    if (index == INDEX_INT1_CTRL) {
        return int1_on ? INT1_CTRL_CONFIG : 0x00;
    }
    if (index == INDEX_FIFO_CTRL1) {
        return static_cast<uint8_t>(watermark_entries & 0xFF);
    }
    if (index == INDEX_FIFO_CTRL2) {
        return static_cast<uint8_t>(watermark_entries >> 8);  // WTM8 in bit 0
    }
    if (index == INDEX_CTRL10_C && sentinel_enabled) {
        return CTRL10_C_SENTINEL;
    }
    return REGISTERS[index].expected;
}

bool register_matches(size_t index, uint8_t value, bool fifo_on)
{
    const RegisterSpec &spec = REGISTERS[index];
    if (spec.kind == RegisterKind::status || (spec.kind == RegisterKind::trim && !trim_known)) {
        return true;
    }
    return ((value ^ expected_value(index, fifo_on)) & spec.mask) == 0;
}

esp_err_t dump_registers(RegisterDump &dump)
{
    dump.error = ESP_OK;
    for (size_t i = 0; i < register_count; ++i) {
        uint8_t value = 0;
        const esp_err_t error = read_reg(REGISTERS[i].address, value);
        dump.value[i] = value;
        if (error != ESP_OK && dump.error == ESP_OK) {
            dump.error = error;
        }
    }
    return dump.error;
}

DumpSummary summarize(const RegisterDump &dump, bool fifo_on)
{
    DumpSummary summary{};
    summary.who_am_i_ok = dump.value[INDEX_WHO_AM_I] == WHO_AM_I_VALUE;
    summary.uniform = std::all_of(dump.value.begin(), dump.value.end(),
                                  [&](uint8_t value) { return value == dump.value[0]; });
    for (size_t i = 0; i < register_count; ++i) {
        const RegisterSpec &spec = REGISTERS[i];
        if (spec.kind != RegisterKind::config || register_matches(i, dump.value[i], fifo_on)) {
            continue;
        }
        ++summary.mismatches;
        summary.at_reset_value += ((dump.value[i] ^ spec.reset) & spec.mask) == 0;
    }
    return summary;
}

esp_err_t check_registers(CheckReport &report)
{
    report = {};
    for (size_t i = 0; i < check_register_count; ++i) {
        const uint8_t address = CHECK_ADDRESSES[i];
        report.reg[i].address = address;
        for (size_t index = 0; index < register_count; ++index) {
            if (REGISTERS[index].address == address) {
                report.reg[i].expected = expected_value(index, false);
            }
        }
    }
    report.actual_khz = actual_clock_khz();
    report.driver_error = ESP_OK;
    const int64_t start = esp_timer_get_time();
    for (uint32_t round = 0; round < check_rounds; ++round) {
        for (auto &reg : report.reg) {
            uint8_t value = 0;
            const esp_err_t error = read_reg(reg.address, value);
            if (error != ESP_OK) {
                report.driver_error = error;
                report.driver_error_round = round;
                report.duration_us = esp_timer_get_time() - start;
                return error;
            }
            count_value(reg, value);
            if (value != reg.expected) {
                ++reg.mismatches;
                ++report.mismatches;
                report.last_bad = {true, round, reg.address, value};
                if (!report.first_bad.valid) {
                    report.first_bad = report.last_bad;
                }
            }
        }
        report.rounds = round + 1;
    }
    report.duration_us = esp_timer_get_time() - start;
    return report.mismatches == 0 ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

WriteError last_write_error()
{
    return write_error;
}

void set_sentinel(bool enabled)
{
    sentinel_enabled = enabled;
}

bool sentinel()
{
    return sentinel_enabled;
}

void set_int1_enabled(bool enabled)
{
    int1_on = enabled;
}

bool int1_enabled()
{
    return int1_on;
}

void set_watermark(uint16_t entries)
{
    watermark_entries = entries;
}

uint16_t watermark()
{
    return watermark_entries;
}

void set_i2c_disabled(bool disabled)
{
    i2c_off = disabled;
}

bool i2c_disabled()
{
    return i2c_off;
}

}  // namespace iis3dwb
