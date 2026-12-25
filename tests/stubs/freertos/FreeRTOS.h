#pragma once

#include <cstdint>

// Stand-in for the FreeRTOS header in the host tests. They run in one thread, so critical
// sections do nothing.
using TickType_t = std::uint32_t;

struct portMUX_TYPE {};
#define portMUX_INITIALIZER_UNLOCKED \
    {                                \
    }
#define portENTER_CRITICAL(lock) static_cast<void>(lock)
#define portEXIT_CRITICAL(lock) static_cast<void>(lock)
#define portMAX_DELAY 0xffffffffu
#define pdTRUE 1
