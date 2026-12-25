#pragma once

#include <cstdint>

#include "freertos/FreeRTOS.h"

// Stand-in for the FreeRTOS header in the host tests: one task that the test runs by hand. It
// returns to the test when it would wait without a notification.
using TaskHandle_t = void *;
using TaskFunction_t = void (*)(void *);

namespace host_task {
struct Waits {};
inline TaskFunction_t function = nullptr;
inline bool notified = false;

inline void run()
{
    if (function == nullptr || !notified) {
        return;
    }
    try {
        function(nullptr);
    } catch (const Waits &) {
    }
}
}  // namespace host_task

inline int xTaskCreatePinnedToCore(TaskFunction_t function, const char *, std::uint32_t, void *,
                                   unsigned, TaskHandle_t *handle, int)
{
    host_task::function = function;
    *handle = &host_task::function;
    return pdTRUE;
}

inline void xTaskNotifyGive(TaskHandle_t)
{
    host_task::notified = true;
}

inline std::uint32_t ulTaskNotifyTake(int, TickType_t)
{
    if (!host_task::notified) {
        throw host_task::Waits{};
    }
    host_task::notified = false;
    return 1;
}
