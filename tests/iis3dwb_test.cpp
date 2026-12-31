// Host test of the sensor driver (main/iis3dwb.cpp) against a sensor with registers: a short loss
// of power sets them back, and a clock that is too fast makes some reads wrong.
#include "iis3dwb.hpp"

#include <array>
#include <cassert>
#include <cstdio>

#include "driver/spi_master.h"

namespace {

constexpr int CLOCK_HZ = iis3dwb::default_clock_hz;
constexpr uint8_t WHO_AM_I = 0x0F, CTRL1_XL = 0x10, CTRL3_C = 0x12, CTRL4_C = 0x13;
constexpr uint8_t FIFO_CTRL1 = 0x07, FIFO_CTRL3 = 0x09, FIFO_CTRL4 = 0x0A;

struct Sensor {
    std::array<uint8_t, 128> registers{};
    bool connected = true;
    int fastest_hz = 10'000'000;  // reads above this clock are wrong
    int devices = 0;
    int clock_hz = 0;
    int writes = 0;

    void power_up()
    {
        registers = {};
        registers[WHO_AM_I] = iis3dwb::who_am_i;
        registers[CTRL3_C] = 0x04;  // reset value: address increment
    }
} sensor;

}  // namespace

esp_err_t spi_bus_initialize(spi_host_device_t, const spi_bus_config_t *, int)
{
    return ESP_OK;
}

esp_err_t spi_bus_add_device(spi_host_device_t, const spi_device_interface_config_t *config,
                             spi_device_handle_t *handle)
{
    assert(sensor.devices == 0);
    ++sensor.devices;
    sensor.clock_hz = config->clock_speed_hz;
    *handle = reinterpret_cast<spi_device_handle_t>(&sensor);
    return ESP_OK;
}

esp_err_t spi_bus_remove_device(spi_device_handle_t)
{
    assert(sensor.devices == 1);
    --sensor.devices;
    return ESP_OK;
}

esp_err_t spi_device_polling_transmit(spi_device_handle_t, spi_transaction_t *transaction)
{
    assert(sensor.devices == 1);
    const uint8_t reg = transaction->cmd & 0x7F;
    if (transaction->cmd & 0x80) {
        const bool wrong = sensor.clock_hz > sensor.fastest_hz;
        for (size_t i = 0; i < transaction->length / 8; ++i) {
            transaction->rx_data[i] = !sensor.connected ? 0xFF
                                      : wrong           ? sensor.registers[reg + i] ^ 0x01
                                                        : sensor.registers[reg + i];
        }
    } else if (sensor.connected) {
        ++sensor.writes;
        sensor.registers[reg] = transaction->tx_data[0];
    }
    return ESP_OK;
}

esp_err_t spi_device_queue_trans(spi_device_handle_t, spi_transaction_t *, TickType_t)
{
    return ESP_FAIL;
}

esp_err_t spi_device_get_trans_result(spi_device_handle_t, spi_transaction_t **, TickType_t)
{
    return ESP_FAIL;
}

esp_err_t spi_device_get_actual_freq(spi_device_handle_t, int *khz)
{
    *khz = sensor.clock_hz / 1000;
    return ESP_OK;
}

namespace {

// As the capture task before a session. True when the capture can start. `restored` tells whether
// anything beyond the range was written.
bool prepare(uint8_t range, int clock_hz, bool &restored)
{
    const int before = sensor.writes;
    uint32_t mismatches = 0;
    const esp_err_t error = iis3dwb::prepare(range, clock_hz, mismatches);
    restored = sensor.writes > before + 1;
    assert(iis3dwb::clock_hz() == clock_hz && sensor.clock_hz == clock_hz);
    assert((error == ESP_OK) == (mismatches == 0) || !sensor.connected);
    return error == ESP_OK;
}

void start()
{
    sensor.power_up();
    int8_t trim = 0;
    uint8_t id = 0;
    assert(iis3dwb::init(trim, id) == ESP_OK && id == iis3dwb::who_am_i);
}

void a_configured_sensor_is_left_alone()
{
    const int writes = sensor.writes;
    bool restored = true;
    assert(prepare(2, CLOCK_HZ, restored) && !restored && sensor.writes == writes);
}

// The registers are back at their reset values: the next capture writes all of them again.
void a_sensor_that_lost_its_power_is_configured_again()
{
    const std::array<uint8_t, 128> configured = sensor.registers;
    bool restored = false;
    sensor.power_up();
    assert(prepare(2, CLOCK_HZ, restored) && restored);
    assert(sensor.registers == configured && sensor.registers[FIFO_CTRL4] == 0);
    assert(prepare(2, CLOCK_HZ, restored) && !restored);

    // Also with a new range at the same time, and at another clock.
    sensor.power_up();
    assert(prepare(8, 2'000'000, restored) && restored);
    assert(sensor.registers[CTRL1_XL] == 0xAC && iis3dwb::range_g() == 8);
    assert(sensor.registers[CTRL4_C] == 0x04 && sensor.registers[FIFO_CTRL3] == 0x0A &&
           sensor.registers[FIFO_CTRL1] == capture::samples_per_block);
    assert(prepare(2, CLOCK_HZ, restored) && !restored);
}

// A bad clock is no lost configuration. It must stay visible, and nothing is written.
void a_clock_that_is_too_fast_is_still_refused()
{
    sensor.fastest_hz = 6'000'000;
    const int writes = sensor.writes;
    bool restored = true;
    assert(!prepare(2, 10'000'000, restored) && !restored && sensor.writes == writes);
    assert(prepare(2, CLOCK_HZ, restored) && !restored);
    sensor.fastest_hz = 10'000'000;
}

void a_missing_sensor_is_refused_until_it_is_back()
{
    bool restored = true;
    sensor.connected = false;
    assert(!prepare(2, CLOCK_HZ, restored) && !restored);
    assert(!prepare(4, CLOCK_HZ, restored) && !restored);
    sensor.connected = true;
    sensor.power_up();
    assert(prepare(4, CLOCK_HZ, restored) && restored);
    assert(sensor.registers[CTRL1_XL] == 0xA8);
}

}  // namespace

int main()
{
    start();
    a_configured_sensor_is_left_alone();
    a_sensor_that_lost_its_power_is_configured_again();
    a_clock_that_is_too_fast_is_still_refused();
    a_missing_sensor_is_refused_until_it_is_back();
    std::puts("sensor driver tests passed");
    return 0;
}
