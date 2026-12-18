#pragma once

#include <cstdint>

// Host tests: the device time. Fixed unless a test moves it.
inline int64_t host_time_us = 1234567;

inline int64_t esp_timer_get_time()
{
    return host_time_us;
}
