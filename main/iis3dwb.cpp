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

spi_device_handle_t spi;
DMA_ATTR Burst burst;
static_assert(sizeof(burst) % 4 == 0);

esp_err_t add_device(int clock_hz)
{
    spi_device_interface_config_t config{};
    config.command_bits = 8;
    config.mode = 0;
    config.clock_speed_hz = clock_hz;
    config.spics_io_num = PIN_CS;
    config.queue_size = 1;
    return spi_bus_add_device(SPI2_HOST, &config, &spi);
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

}  // namespace

esp_err_t init(void (*watermark_isr)(void *), int8_t &frequency_trim, uint8_t &sensor_id)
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
    bus.max_transfer_sz = sizeof(burst);
    ESP_RETURN_ON_ERROR(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO), TAG, "SPI init");
    ESP_RETURN_ON_ERROR(add_device(1'000'000), TAG, "probe device");
    vTaskDelay(pdMS_TO_TICKS(20) + 1);

    spi_transaction_t response{};
    ESP_RETURN_ON_ERROR(read_inline(REG_WHO_AM_I, 1, response), TAG, "WHO_AM_I at 1 MHz");
    sensor_id = response.rx_data[0];
    ESP_LOGI(TAG, "WHO_AM_I = 0x%02X", sensor_id);
    ESP_RETURN_ON_FALSE(response.rx_data[0] == 0x7B, ESP_ERR_NOT_FOUND, TAG,
                        "unexpected sensor ID");
    ESP_RETURN_ON_ERROR(spi_bus_remove_device(spi), TAG, "remove probe device");
    ESP_RETURN_ON_ERROR(add_device(5'000'000), TAG, "capture device");
    ESP_RETURN_ON_ERROR(read_inline(REG_WHO_AM_I, 1, response), TAG, "WHO_AM_I at 5 MHz");
    ESP_RETURN_ON_FALSE(response.rx_data[0] == 0x7B, ESP_ERR_INVALID_RESPONSE, TAG,
                        "5 MHz sensor ID");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, 0), TAG, "power down before configuration");
    ESP_RETURN_ON_ERROR(set_fifo(false), TAG, "FIFO bypass");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL3_C, 0x44), TAG, "BDU and address increment");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL6_C, 0), TAG, "enable XYZ");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL1, capture::samples_per_block), TAG,
                        "FIFO watermark");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL2, 0), TAG, "FIFO level high bit");
    ESP_RETURN_ON_ERROR(write_reg(REG_FIFO_CTRL3, 0x0A), TAG, "full FIFO sample rate");
    ESP_RETURN_ON_ERROR(write_reg(REG_INT1_CTRL, 0x08), TAG, "route watermark to INT1");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, 0xA0), TAG, "enable 26.667 kHz at +/-2 g");
    ESP_RETURN_ON_ERROR(read_inline(REG_INTERNAL_FREQ_FINE, 1, response), TAG, "frequency trim");
    frequency_trim = static_cast<int8_t>(response.rx_data[0]);

    gpio_config_t input{};
    input.pin_bit_mask = 1ULL << PIN_INT1;
    input.mode = GPIO_MODE_INPUT;
    input.intr_type = GPIO_INTR_POSEDGE;
    ESP_RETURN_ON_ERROR(gpio_config(&input), TAG, "INT1 input");
    ESP_RETURN_ON_ERROR(gpio_install_isr_service(0), TAG, "install GPIO ISR");
    ESP_RETURN_ON_ERROR(gpio_isr_handler_add(PIN_INT1, watermark_isr, nullptr), TAG, "INT1 ISR");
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

esp_err_t read_burst(const Burst *&out)
{
    // Keep the address in the command phase so the DMA payload is word-aligned.
    // The sensor wraps from FIFO_DATA_OUT_Z_H back to FIFO_DATA_OUT_TAG.
    spi_transaction_t transaction{};
    transaction.cmd = REG_FIFO_DATA_OUT_TAG | 0x80;
    transaction.length = sizeof(burst) * 8;
    transaction.rx_buffer = burst.data();
    out = &burst;
    return spi_device_polling_transmit(spi, &transaction);
}

void read_diagnostics(char *output, size_t capacity)
{
    spi_transaction_t response{};
    uint8_t values[4];
    size_t i = 0;
    for (const uint8_t reg : {REG_WHO_AM_I, REG_CTRL1_XL, REG_FIFO_CTRL3, REG_FIFO_CTRL4}) {
        values[i++] = read_inline(reg, 1, response) == ESP_OK ? response.rx_data[0] : 0xFF;
    }
    std::snprintf(output, capacity, "id=%02X xl=%02X bdr=%02X fifo=%02X", values[0], values[1],
                  values[2], values[3]);
}

}  // namespace iis3dwb
