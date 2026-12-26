#pragma once

#include <cstdint>

// Stand-in for the ESP-IDF header in the host tests: a counter, so that a test can repeat.
inline std::uint32_t esp_random()
{
    static std::uint32_t next = 0x5f3e9a01;
    return next++;
}
