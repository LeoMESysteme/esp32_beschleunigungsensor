#pragma once

#include <cstddef>
#include <cstdint>

#include "esp_err.h"

// Stand-in for the ESP-IDF header in the host tests: there is no partition.
enum esp_partition_type_t { ESP_PARTITION_TYPE_DATA };
enum esp_partition_subtype_t { ESP_PARTITION_SUBTYPE_ANY };
struct esp_partition_t {
    std::uint32_t size;
};

inline const esp_partition_t *esp_partition_find_first(esp_partition_type_t,
                                                       esp_partition_subtype_t, const char *)
{
    return nullptr;
}
inline esp_err_t esp_partition_erase_range(const esp_partition_t *, std::size_t, std::size_t)
{
    return ESP_FAIL;
}
inline esp_err_t esp_partition_write(const esp_partition_t *, std::size_t, const void *,
                                     std::size_t)
{
    return ESP_FAIL;
}
