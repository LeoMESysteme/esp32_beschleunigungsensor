#include "iis3dwb.hpp"

#include <cstdio>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace iis3dwb {
namespace {

constexpr char TAG[] = "iis3dwb";
constexpr gpio_num_t PIN_CS = GPIO_NUM_4;
constexpr gpio_num_t PIN_SCK = GPIO_NUM_7;
constexpr gpio_num_t PIN_MISO = GPIO_NUM_8;
constexpr gpio_num_t PIN_MOSI = GPIO_NUM_9;
// INT1 is no longer used. A wire left on D1 stays a plain input. See init().
constexpr gpio_num_t PIN_INT1 = GPIO_NUM_2;
// Chip select of a second device on the shared SPI bus: the SD NAND on carrier Rev A, the radio on
// a Wio-SX1262. No driver exists yet; init() only keeps the device deselected.
constexpr gpio_num_t SECOND_CS_GPIO = GPIO_NUM_41;

constexpr uint8_t REG_FIFO_CTRL1 = 0x07;
constexpr uint8_t REG_FIFO_CTRL2 = 0x08;
constexpr uint8_t REG_FIFO_CTRL3 = 0x09;
constexpr uint8_t REG_FIFO_CTRL4 = 0x0A;
constexpr uint8_t REG_INT1_CTRL = 0x0D;
constexpr uint8_t REG_WHO_AM_I = 0x0F;
constexpr uint8_t REG_CTRL1_XL = 0x10;
constexpr uint8_t REG_CTRL3_C = 0x12;
constexpr uint8_t REG_CTRL4_C = 0x13;
constexpr uint8_t REG_CTRL6_C = 0x15;
constexpr uint8_t REG_FIFO_STATUS1 = 0x3A;
constexpr uint8_t REG_INTERNAL_FREQ_FINE = 0x63;
constexpr uint8_t REG_FIFO_DATA_OUT_TAG = 0x78;

// CTRL1_XL: accelerometer on at 26.667 kHz (XL_EN = 101) and FS[1:0]_XL in bits 3 and 2:
// 00 = 2 g, 01 = 16 g, 10 = 4 g, 11 = 8 g (datasheet, table 30 on page 32).
constexpr uint8_t CTRL1_XL_ON = 0xA0;

// CTRL4_C: I2C_disable (bit 2) set. Bits 7, 6, 4 and 1 must be 0, and INT2_on_INT1 (bit 5),
// DRDY_MASK (bit 3) and 1AX_TO_3REGOUT (bit 0) keep their reset value 0 (datasheet, tables 33
// and 34 on page 34; reset value 0x00 in table 8 on page 26). The firmware uses none of them.
constexpr uint8_t CTRL4_C_I2C_DISABLE = 0x04;

constexpr uint8_t ctrl1_xl(uint8_t range_g)
{
    switch (range_g) {
        case 16:
            return CTRL1_XL_ON | 0x04;
        case 4:
            return CTRL1_XL_ON | 0x08;
        case 8:
            return CTRL1_XL_ON | 0x0C;
        default:
            return CTRL1_XL_ON;
    }
}

constexpr int PROBE_CLOCK_HZ = 1'000'000;
constexpr uint32_t CLOCK_CHECK_ROUNDS = 256;

spi_device_handle_t spi;
int current_clock_hz;
uint8_t current_range_g = default_range_g;
DMA_ATTR std::array<Burst, 2> bursts;
static_assert(sizeof(Burst) % 4 == 0, "each burst buffer must stay word-aligned for DMA");
std::array<spi_transaction_t, 2> burst_transactions;

esp_err_t add_device(int clock_hz)
{
    spi_device_interface_config_t config{};
    config.command_bits = 8;
    config.mode = 0;
    config.clock_speed_hz = clock_hz;
    config.spics_io_num = PIN_CS;
    config.queue_size = 1;
    const esp_err_t error = spi_bus_add_device(SPI2_HOST, &config, &spi);
    current_clock_hz = error == ESP_OK ? clock_hz : 0;
    return error;
}

esp_err_t read_inline(uint8_t reg, uint8_t length, spi_transaction_t &transaction)
{
    transaction = {};
    transaction.flags = SPI_TRANS_USE_RXDATA;
    transaction.cmd = reg | 0x80;
    transaction.length = length * 8;
    return spi_device_polling_transmit(spi, &transaction);
}

esp_err_t write_reg(uint8_t reg, uint8_t value)
{
    spi_transaction_t transaction{};
    transaction.flags = SPI_TRANS_USE_TXDATA;
    transaction.cmd = reg;
    transaction.length = 8;
    transaction.tx_data[0] = value;
    return spi_device_polling_transmit(spi, &transaction);
}

void prepare_burst(spi_transaction_t &transaction, Burst &buffer)
{
    // Keep the address in the command phase so the DMA payload is word-aligned.
    // The sensor wraps from FIFO_DATA_OUT_Z_H back to FIFO_DATA_OUT_TAG.
    transaction = {};
    transaction.cmd = REG_FIFO_DATA_OUT_TAG | 0x80;
    transaction.length = sizeof(Burst) * 8;
    transaction.rx_buffer = buffer.data();
}

// Reads registers with known contents many times. A marginal clock shows up as mismatches.
esp_err_t check_registers(uint32_t &mismatches)
{
    struct Expected {
        uint8_t reg;
        uint8_t value;
    };
    const Expected EXPECTED[] = {
        {REG_WHO_AM_I, 0x7B},   {REG_CTRL1_XL, ctrl1_xl(current_range_g)},
        {REG_CTRL3_C, 0x44},    {REG_CTRL4_C, CTRL4_C_I2C_DISABLE},
        {REG_FIFO_CTRL3, 0x0A}, {REG_INT1_CTRL, 0x00},
    };
    mismatches = 0;
    spi_transaction_t response{};
    for (uint32_t round = 0; round < CLOCK_CHECK_ROUNDS; ++round) {
        for (const auto &expected : EXPECTED) {
            ESP_RETURN_ON_ERROR(read_inline(expected.reg, 1, response), TAG, "register check");
            mismatches += response.rx_data[0] != expected.value;
        }
    }
    return mismatches == 0 ? ESP_OK : ESP_ERR_INVALID_RESPONSE;
}

// Writes every register the capture relies on. The FIFO stays off.
esp_err_t configure()
{
    spi_transaction_t response{};
    // Turn the sensor's I2C interface off. With CS high it otherwise watches SCK and MOSI as SCL
    // and SDA and could acknowledge traffic meant for another device on the shared bus. This also
    // disables the sensor's internal pull-up on CS: the ESP32 drives CS while the firmware runs,
    // and carrier Rev A pulls it up externally (R31). The bit is lost when the sensor loses
    // power, so it is set at every boot before another device uses the bus, and again when a
    // capture finds the sensor reset. See hardware/v1/verification/README.md, finding 5.
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL4_C, CTRL4_C_I2C_DISABLE), TAG, "I2C interface off");
    ESP_RETURN_ON_ERROR(read_inline(REG_CTRL4_C, 1, response), TAG, "read CTRL4_C back");
    ESP_RETURN_ON_FALSE(response.rx_data[0] == CTRL4_C_I2C_DISABLE, ESP_ERR_INVALID_RESPONSE, TAG,
                        "CTRL4_C read back as 0x%02X", response.rx_data[0]);
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, 0), TAG, "power down before configuration");
    ESP_RETURN_ON_ERROR(set_fifo(false), TAG, "FIFO bypass");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL3_C, 0x44), TAG, "BDU and address increment");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL6_C, 0), TAG, "enable XYZ");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL1, capture::samples_per_block), TAG,
                        "FIFO watermark");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL2, 0), TAG, "FIFO level high bit");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL3, 0x0A), TAG, "full FIFO sample rate");
    // Keep the INT1 output idle. When it switched with the watermark during a FIFO burst, the
    // burst returned corrupt FIFO tags. See docs/firmware/datenpfad-und-verarbeitung.md, "Why INT1
    // is off".
    ESP_RETURN_ON_ERROR(write_reg(REG_INT1_CTRL, 0x00), TAG, "INT1 output off");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, ctrl1_xl(current_range_g)), TAG,
                        "enable 26.667 kHz");
    return ESP_OK;
}

esp_err_t select_clock(int clock_hz)
{
    if (clock_hz == current_clock_hz) {
        return ESP_OK;
    }
    if (current_clock_hz != 0) {  // 0: the last add_device() failed, there is nothing to remove
        ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove device");
        spi = nullptr;  // the driver refuses transfers without a device
        current_clock_hz = 0;
    }
    ESP_RETURN_ON_ERROR(add_device(clock_hz), TAG, "add device at new clock");
    ESP_LOGI(TAG, "SPI clock %d kHz", actual_clock_khz());
    return ESP_OK;
}

// At the slow clock. Writes the registers again when they are not the ones of the capture.
esp_err_t configure_if_reset(uint8_t range_g, bool &restored)
{
    spi_transaction_t response{};
    ESP_RETURN_ON_ERROR(read_inline(REG_WHO_AM_I, 1, response), TAG, "WHO_AM_I after an error");
    ESP_RETURN_ON_FALSE(response.rx_data[0] == who_am_i, ESP_ERR_NOT_FOUND, TAG,
                        "no sensor, ID 0x%02X", response.rx_data[0]);
    current_range_g = range_g;
    uint32_t mismatches = 0;
    const esp_err_t before = check_registers(mismatches);
    if (before != ESP_ERR_INVALID_RESPONSE) {
        return before;  // the registers are right: the clock of the capture is the problem
    }
    ESP_RETURN_ON_ERROR(configure(), TAG, "configuration after a sensor reset");
    // The filter settles as after init().
    vTaskDelay(pdMS_TO_TICKS(2) + 1);
    ESP_RETURN_ON_ERROR(check_registers(mismatches), TAG, "registers after configuration");
    restored = true;
    ESP_LOGW(TAG, "the sensor had lost its registers and was configured again");
    return ESP_OK;
}

}  // namespace

esp_err_t init(int8_t &frequency_trim, uint8_t &sensor_id)
{
    // Pull the second chip select up before the shared SPI bus starts. GPIO41 (MTDI) has no pull
    // at reset, so a floating level could select that device while the IIS3DWB drives MISO. Only
    // the weak pull-up, not a driven high level: on carrier Rev A the SD NAND is without power
    // at boot, and a driven pin would feed it backwards. Its driver later takes the pin over.
    gpio_config_t second_cs{};
    second_cs.pin_bit_mask = 1ULL << SECOND_CS_GPIO;
    second_cs.mode = GPIO_MODE_INPUT;
    second_cs.pull_up_en = GPIO_PULLUP_ENABLE;
    second_cs.intr_type = GPIO_INTR_DISABLE;
    ESP_RETURN_ON_ERROR(gpio_config(&second_cs), TAG, "second chip select");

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
    bus.max_transfer_sz = sizeof(Burst);
    ESP_RETURN_ON_ERROR(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO), TAG, "SPI init");
    ESP_RETURN_ON_ERROR(add_device(PROBE_CLOCK_HZ), TAG, "probe device");
    vTaskDelay(pdMS_TO_TICKS(20) + 1);

    spi_transaction_t response{};
    ESP_RETURN_ON_ERROR(read_inline(REG_WHO_AM_I, 1, response), TAG, "WHO_AM_I at 1 MHz");
    sensor_id = response.rx_data[0];
    ESP_LOGI(TAG, "WHO_AM_I = 0x%02X", sensor_id);
    ESP_RETURN_ON_FALSE(response.rx_data[0] == who_am_i, ESP_ERR_NOT_FOUND, TAG,
                        "unexpected sensor ID");
    ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove probe device");
    ESP_RETURN_ON_ERROR(add_device(default_clock_hz), TAG, "capture device");
    ESP_RETURN_ON_ERROR(read_inline(REG_WHO_AM_I, 1, response), TAG, "WHO_AM_I at capture clock");
    ESP_RETURN_ON_FALSE(response.rx_data[0] == who_am_i, ESP_ERR_INVALID_RESPONSE, TAG,
                        "sensor ID at capture clock");
    ESP_RETURN_ON_ERROR(configure(), TAG, "configuration");
    ESP_RETURN_ON_ERROR(read_inline(REG_INTERNAL_FREQ_FINE, 1, response), TAG, "frequency trim");
    frequency_trim = static_cast<int8_t>(response.rx_data[0]);

    gpio_config_t input{};
    input.pin_bit_mask = 1ULL << PIN_INT1;
    input.mode = GPIO_MODE_INPUT;
    input.intr_type = GPIO_INTR_DISABLE;
    ESP_RETURN_ON_ERROR(gpio_config(&input), TAG, "unused INT1 input");
    // Allow at least 12 samples to settle with the default filter.
    vTaskDelay(pdMS_TO_TICKS(2) + 1);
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

esp_err_t set_clock(int clock_hz, uint32_t &mismatches)
{
    mismatches = 0;
    ESP_RETURN_ON_FALSE(clock_hz >= PROBE_CLOCK_HZ && clock_hz <= max_clock_hz, ESP_ERR_INVALID_ARG,
                        TAG, "clock out of range");
    ESP_RETURN_ON_ERROR(select_clock(clock_hz), TAG, "select clock");
    return check_registers(mismatches);
}

esp_err_t set_range(uint8_t range_g)
{
    ESP_RETURN_ON_FALSE(valid_range(range_g), ESP_ERR_INVALID_ARG, TAG, "range out of range");
    if (range_g == current_range_g) {
        return ESP_OK;
    }
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, ctrl1_xl(range_g)), TAG, "set range");
    spi_transaction_t response{};
    ESP_RETURN_ON_ERROR(read_inline(REG_CTRL1_XL, 1, response), TAG, "read range back");
    ESP_RETURN_ON_FALSE(response.rx_data[0] == ctrl1_xl(range_g), ESP_ERR_INVALID_RESPONSE, TAG,
                        "range read back as 0x%02X", response.rx_data[0]);
    current_range_g = range_g;
    // The FIFO is off. Let the samples from before the switch pass, as after init().
    vTaskDelay(pdMS_TO_TICKS(2) + 1);
    ESP_LOGI(TAG, "range +/-%u g", range_g);
    return ESP_OK;
}

esp_err_t prepare(uint8_t range_g, int clock_hz, uint32_t &mismatches)
{
    mismatches = 0;
    esp_err_t error = set_range(range_g);
    if (error == ESP_OK) {
        error = set_clock(clock_hz, mismatches);
    }
    if (error == ESP_OK || !valid_range(range_g)) {
        return error;
    }
    // Look at the slow clock whether the sensor has lost its registers. When they are right, the
    // error stays: the clock is too fast for the wires.
    bool restored = false;
    ESP_RETURN_ON_ERROR(select_clock(PROBE_CLOCK_HZ), TAG, "slow clock");
    const esp_err_t slow = configure_if_reset(range_g, restored);
    ESP_RETURN_ON_ERROR(select_clock(clock_hz), TAG, "clock of the capture");
    return slow == ESP_OK && restored ? set_clock(clock_hz, mismatches) : error;
}

uint8_t range_g()
{
    return current_range_g;
}

int clock_hz()
{
    return current_clock_hz;
}

int actual_clock_khz()
{
    int khz = 0;
    return spi != nullptr && spi_device_get_actual_freq(spi, &khz) == ESP_OK ? khz : 0;
}

esp_err_t read_burst(const Burst *&out)
{
    spi_transaction_t transaction{};
    prepare_burst(transaction, bursts[0]);
    out = &bursts[0];
    return spi_device_polling_transmit(spi, &transaction);
}

esp_err_t start_burst(int slot)
{
    prepare_burst(burst_transactions[slot], bursts[slot]);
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
    spi_transaction_t response{};
    uint8_t values[5];
    size_t i = 0;
    for (const uint8_t reg :
         {REG_WHO_AM_I, REG_CTRL1_XL, REG_CTRL4_C, REG_FIFO_CTRL3, REG_FIFO_CTRL4}) {
        values[i++] = read_inline(reg, 1, response) == ESP_OK ? response.rx_data[0] : 0xFF;
    }
    std::snprintf(output, capacity, "id=%02X xl=%02X c4=%02X bdr=%02X fifo=%02X", values[0],
                  values[1], values[2], values[3], values[4]);
}

}  // namespace iis3dwb
