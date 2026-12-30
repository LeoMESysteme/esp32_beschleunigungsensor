#pragma once

#include <cstdint>
#include <functional>
#include <thread>
#include <utility>

#include "freertos/FreeRTOS.h"

// Stand-in for the FreeRTOS header in the host tests: one task that the test runs by hand.
// run() returns to the test when the task would wait without a notification. run_loop() is for a
// task that keeps its state in local variables: every wait calls the test instead, until the test
// ends the task with stop().
using TaskHandle_t = void *;
using TaskFunction_t = void (*)(void *);

namespace host_task {
struct Waits {};
inline TaskFunction_t function = nullptr;
inline bool notified = false;
inline std::function<void()> on_wait;
inline thread_local bool in_task = false;    // other threads wait for real
inline thread_local TickType_t delayed = 0;  // ticks another thread asked to wait

[[noreturn]] inline void stop()
{
    throw Waits{};
}

inline void run_loop(TaskFunction_t task, void *argument, std::function<void()> wait)
{
    on_wait = std::move(wait);
    in_task = true;
    try {
        task(argument);
    } catch (const Waits &) {
    }
    in_task = false;
    on_wait = nullptr;
}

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
    if (host_task::in_task) {
        host_task::on_wait();
        return std::exchange(host_task::notified, false) ? 1 : 0;
    }
    if (!host_task::notified) {
        throw host_task::Waits{};
    }
    host_task::notified = false;
    return 1;
}

inline TaskHandle_t xTaskGetCurrentTaskHandle()
{
    return &host_task::function;
}

inline void vTaskDelay(TickType_t ticks)
{
    if (host_task::in_task) {
        host_task::on_wait();
    } else {
        host_task::delayed += ticks;
        std::this_thread::yield();
    }
}
