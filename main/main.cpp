// Read the IIS3DWB (STEVAL-MKI208V1) over SPI and report via USB-Serial/JTAG.
// Use direct register access. See docs/hardware/xiao-esp32s3-pinout.md for wiring.

#include <cstdint>

#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {

constexpr char TAG[] = "iis3dwb";

// XIAO ESP32S3: D3=GPIO4 (CS), D8=GPIO7 (SCK), D9=GPIO8 (MISO), D10=GPIO9 (MOSI)
constexpr gpio_num_t PIN_CS = GPIO_NUM_4;
constexpr gpio_num_t PIN_SCK = GPIO_NUM_7;
constexpr gpio_num_t PIN_MISO = GPIO_NUM_8;
constexpr gpio_num_t PIN_MOSI = GPIO_NUM_9;

constexpr int SPI_CLOCK_HZ = 1'000'000;

// Registers
constexpr uint8_t REG_WHO_AM_I = 0x0F;
constexpr uint8_t REG_CTRL1_XL = 0x10;
constexpr uint8_t REG_CTRL3_C = 0x12;
constexpr uint8_t REG_CTRL6_C = 0x15;
constexpr uint8_t REG_STATUS = 0x1E;
constexpr uint8_t REG_OUTX_L_A = 0x28;

constexpr uint8_t WHO_AM_I_VALUE = 0x7B;
constexpr uint8_t STATUS_XLDA = 0x01;
constexpr uint8_t CTRL3_C_BDU_IF_INC = 0x44;  // BDU (bit 6) + IF_INC (bit 2)
constexpr uint8_t CTRL1_XL_26K7_2G = 0xA0;    // 26.667 kHz, ±2 g
constexpr uint8_t CTRL6_C_XYZ = 0x00;         // Default filter, ±2 g

constexpr float MG_PER_LSB = 0.061f;  // ±2 g
constexpr int SETTLE_SAMPLES = 12;    // Allow the filter to settle
constexpr TickType_t PRINT_PERIOD = pdMS_TO_TICKS(100);

spi_device_handle_t g_spi = nullptr;

esp_err_t read_regs(uint8_t reg, uint8_t *out, size_t len)
{
    // One address byte plus len data bytes, up to 64 bytes without DMA.
    if (len == 0 || len > 63) {
        return ESP_ERR_INVALID_ARG;
    }
    uint8_t tx[64] = {};
    uint8_t rx[64] = {};
    tx[0] = reg | 0x80;  // Bit 7 selects a read.

    spi_transaction_t t{};
    t.length = (len + 1) * 8;
    t.tx_buffer = tx;
    t.rx_buffer = rx;
    ESP_RETURN_ON_ERROR(spi_device_polling_transmit(g_spi, &t), TAG, "SPI read");

    for (size_t i = 0; i < len; ++i) {
        out[i] = rx[i + 1];  // Discard the first RX byte.
    }
    return ESP_OK;
}

esp_err_t write_reg(uint8_t reg, uint8_t value)
{
    spi_transaction_t t{};
    t.flags = SPI_TRANS_USE_TXDATA;
    t.length = 16;
    t.tx_data[0] = reg & 0x7F;
    t.tx_data[1] = value;
    return spi_device_polling_transmit(g_spi, &t);
}

esp_err_t spi_setup()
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
    bus.max_transfer_sz = 64;
    ESP_RETURN_ON_ERROR(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_DISABLED), TAG, "bus init");

    spi_device_interface_config_t dev{};
    dev.mode = 0;
    dev.clock_speed_hz = SPI_CLOCK_HZ;
    dev.spics_io_num = PIN_CS;
    dev.queue_size = 1;
    return spi_bus_add_device(SPI2_HOST, &dev, &g_spi);
}

esp_err_t sensor_setup()
{
    vTaskDelay(pdMS_TO_TICKS(20));  // Sensor power-up delay.

    uint8_t id = 0;
    ESP_RETURN_ON_ERROR(read_regs(REG_WHO_AM_I, &id, 1), TAG, "WHO_AM_I");
    ESP_LOGI(TAG, "WHO_AM_I = 0x%02X (erwartet 0x%02X)", id, WHO_AM_I_VALUE);
    if (id != WHO_AM_I_VALUE) {
        ESP_LOGE(TAG, "Sensor nicht erkannt - Versorgung und Verdrahtung pruefen");
        return ESP_ERR_NOT_FOUND;
    }

    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL3_C, CTRL3_C_BDU_IF_INC), TAG, "CTRL3_C");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL6_C, CTRL6_C_XYZ), TAG, "CTRL6_C");
    ESP_RETURN_ON_ERROR(write_reg(REG_CTRL1_XL, CTRL1_XL_26K7_2G), TAG, "CTRL1_XL");

    uint8_t c1 = 0, c3 = 0, c6 = 0;
    ESP_RETURN_ON_ERROR(read_regs(REG_CTRL1_XL, &c1, 1), TAG, "readback");
    ESP_RETURN_ON_ERROR(read_regs(REG_CTRL3_C, &c3, 1), TAG, "readback");
    ESP_RETURN_ON_ERROR(read_regs(REG_CTRL6_C, &c6, 1), TAG, "readback");
    ESP_LOGI(TAG, "CTRL1_XL=0x%02X CTRL3_C=0x%02X CTRL6_C=0x%02X", c1, c3, c6);
    return ESP_OK;
}

// Wait for new data with a timeout and return raw XYZ counts.
esp_err_t read_sample(int16_t &x, int16_t &y, int16_t &z)
{
    uint8_t status = 0;
    for (int i = 0; i < 20; ++i) {  // At most 20 wait ticks. The sample interval is about 37.5 us.
        ESP_RETURN_ON_ERROR(read_regs(REG_STATUS, &status, 1), TAG, "STATUS");
        if (status & STATUS_XLDA) {
            break;
        }
        vTaskDelay(1);
    }
    if (!(status & STATUS_XLDA)) {
        return ESP_ERR_TIMEOUT;
    }

    uint8_t d[6];
    ESP_RETURN_ON_ERROR(read_regs(REG_OUTX_L_A, d, sizeof d), TAG, "OUT");
    x = static_cast<int16_t>(d[0] | (d[1] << 8));
    y = static_cast<int16_t>(d[2] | (d[3] << 8));
    z = static_cast<int16_t>(d[4] | (d[5] << 8));
    return ESP_OK;
}

}  // namespace

extern "C" void app_main()
{
    ESP_LOGI(TAG, "ESP32-S3 + IIS3DWB, SPI %d Hz", SPI_CLOCK_HZ);

    if (spi_setup() != ESP_OK || sensor_setup() != ESP_OK) {
        ESP_LOGE(TAG, "Initialisierung fehlgeschlagen");
        return;
    }

    int16_t x = 0, y = 0, z = 0;
    for (int i = 0; i < SETTLE_SAMPLES; ++i) {
        read_sample(x, y, z);
    }

    TickType_t last = xTaskGetTickCount();
    while (true) {
        esp_err_t err = read_sample(x, y, z);
        if (err == ESP_OK) {
            printf("x=%8.2f mg  y=%8.2f mg  z=%8.2f mg\n", x * MG_PER_LSB, y * MG_PER_LSB,
                   z * MG_PER_LSB);
        } else {
            ESP_LOGW(TAG, "Lesefehler: %s", esp_err_to_name(err));
        }
        vTaskDelayUntil(&last, PRINT_PERIOD);
    }
}
