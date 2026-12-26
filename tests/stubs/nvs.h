#pragma once

#include <cstddef>
#include <cstdint>

#include "esp_err.h"

// Stand-in for the ESP-IDF header in the host tests. The test that needs NVS defines the
// functions.
using nvs_handle_t = std::uint32_t;
enum nvs_open_mode_t { NVS_READONLY, NVS_READWRITE };
struct nvs_stats_t {
    std::size_t used_entries;
    std::size_t total_entries;
};
inline constexpr esp_err_t ESP_ERR_NVS_NOT_FOUND = 0x1102;
inline constexpr esp_err_t ESP_ERR_NVS_INVALID_LENGTH = 0x110c;
inline constexpr esp_err_t ESP_ERR_NVS_NO_FREE_PAGES = 0x110d;
inline constexpr esp_err_t ESP_ERR_NVS_NEW_VERSION_FOUND = 0x1110;

esp_err_t nvs_open(const char *space, nvs_open_mode_t mode, nvs_handle_t *handle);
esp_err_t nvs_get_blob(nvs_handle_t handle, const char *key, void *out, std::size_t *size);
esp_err_t nvs_set_blob(nvs_handle_t handle, const char *key, const void *data, std::size_t size);
esp_err_t nvs_erase_key(nvs_handle_t handle, const char *key);
esp_err_t nvs_erase_all(nvs_handle_t handle);
esp_err_t nvs_commit(nvs_handle_t handle);
esp_err_t nvs_get_stats(const char *partition, nvs_stats_t *stats);
