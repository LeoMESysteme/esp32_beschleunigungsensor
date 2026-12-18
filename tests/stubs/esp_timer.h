#pragma once

#include <cstdint>

// Host tests: a fixed device time.
inline int64_t esp_timer_get_time()
{
    return 1234567;
}
