#pragma once

#include <cstdint>

#include "esp_err.h"

// Stand-in for the ESP-IDF header in the host tests: pins do nothing.
enum gpio_num_t {
    GPIO_NUM_2 = 2,
    GPIO_NUM_4 = 4,
    GPIO_NUM_7 = 7,
    GPIO_NUM_8 = 8,
    GPIO_NUM_9 = 9,
    GPIO_NUM_41 = 41
};
enum gpio_mode_t { GPIO_MODE_INPUT = 1 };
enum gpio_pullup_t { GPIO_PULLUP_DISABLE, GPIO_PULLUP_ENABLE };
enum gpio_int_type_t { GPIO_INTR_DISABLE };
struct gpio_config_t {
    std::uint64_t pin_bit_mask;
    gpio_mode_t mode;
    gpio_pullup_t pull_up_en;
    gpio_int_type_t intr_type;
};
inline esp_err_t gpio_config(const gpio_config_t *)
{
    return ESP_OK;
}
