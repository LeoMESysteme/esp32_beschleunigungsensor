#pragma once

#include <cstddef>
#include <cstdint>

#include "esp_err.h"
#include "freertos/FreeRTOS.h"

// Stand-in for the ESP-IDF header in the host tests: the test defines the functions and plays the
// device on the bus.
enum spi_host_device_t { SPI2_HOST = 1 };
enum { SPI_DMA_CH_AUTO = 3 };
inline constexpr std::uint32_t SPI_TRANS_USE_RXDATA = 1 << 2;
inline constexpr std::uint32_t SPI_TRANS_USE_TXDATA = 1 << 3;

struct spi_bus_config_t {
    int mosi_io_num, miso_io_num, sclk_io_num, quadwp_io_num, quadhd_io_num;
    int data4_io_num, data5_io_num, data6_io_num, data7_io_num;
    int max_transfer_sz;
};
struct spi_device_interface_config_t {
    std::uint8_t command_bits;
    std::uint8_t mode;
    int clock_speed_hz;
    int spics_io_num;
    int queue_size;
};
struct spi_transaction_t {
    std::uint32_t flags;
    std::uint16_t cmd;
    std::size_t length;
    std::uint8_t tx_data[4];
    void *rx_buffer;
    std::uint8_t rx_data[4];
};
struct spi_device_t;
using spi_device_handle_t = spi_device_t *;

esp_err_t spi_bus_initialize(spi_host_device_t host, const spi_bus_config_t *config, int dma);
esp_err_t spi_bus_add_device(spi_host_device_t host, const spi_device_interface_config_t *config,
                             spi_device_handle_t *handle);
esp_err_t spi_bus_remove_device(spi_device_handle_t handle);
esp_err_t spi_device_polling_transmit(spi_device_handle_t handle, spi_transaction_t *transaction);
esp_err_t spi_device_queue_trans(spi_device_handle_t handle, spi_transaction_t *transaction,
                                 TickType_t wait);
esp_err_t spi_device_get_trans_result(spi_device_handle_t handle, spi_transaction_t **transaction,
                                      TickType_t wait);
esp_err_t spi_device_get_actual_freq(spi_device_handle_t handle, int *khz);
