#pragma once

#include "esp_err.h"
#include "esp_log.h"

// Stand-in for the ESP-IDF header in the host tests.
#define ESP_RETURN_ON_ERROR(call, tag, ...)                              \
    do {                                                                 \
        if (const esp_err_t host_error = (call); host_error != ESP_OK) { \
            ESP_LOGE(tag, __VA_ARGS__);                                  \
            return host_error;                                           \
        }                                                                \
    } while (false)
#define ESP_RETURN_ON_FALSE(condition, error, tag, ...) \
    do {                                                \
        if (!(condition)) {                             \
            ESP_LOGE(tag, __VA_ARGS__);                 \
            return error;                               \
        }                                               \
    } while (false)
