#pragma once

// Stand-in for the ESP-IDF header in the host tests.
using esp_err_t = int;
inline constexpr esp_err_t ESP_OK = 0;
inline constexpr esp_err_t ESP_FAIL = -1;
inline constexpr esp_err_t ESP_ERR_INVALID_STATE = 0x103;
inline constexpr esp_err_t ESP_ERR_NOT_FOUND = 0x105;

inline const char *esp_err_to_name(esp_err_t)
{
    return "error";
}
