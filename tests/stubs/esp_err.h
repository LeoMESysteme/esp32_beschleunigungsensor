#pragma once

// Stand-in for the ESP-IDF header in the host tests.
using esp_err_t = int;
inline constexpr esp_err_t ESP_OK = 0;
