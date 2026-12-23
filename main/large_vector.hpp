#pragma once

#include <vector>

#ifdef ESP_PLATFORM
#include <cstdlib>

#include "esp_heap_caps.h"
#endif

// Vector for the large buffers of the cycle computation. On the node they lie in PSRAM, because
// plain malloc() stays in internal RAM there. On the PC it is an ordinary vector.
namespace processing {

#ifdef ESP_PLATFORM
template <typename T>
struct PsramAllocator {
    using value_type = T;

    PsramAllocator() = default;
    template <typename U>
    PsramAllocator(const PsramAllocator<U> &)
    {}

    T *allocate(size_t count)
    {
        // The caller checks the free PSRAM first (shadow_cycle.cpp). There are no exceptions.
        void *memory = heap_caps_malloc(count * sizeof(T), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        if (memory == nullptr) {
            std::abort();
        }
        return static_cast<T *>(memory);
    }
    void deallocate(T *memory, size_t)
    {
        heap_caps_free(memory);
    }
    template <typename U>
    bool operator==(const PsramAllocator<U> &) const
    {
        return true;
    }
};
template <typename T>
using LargeVector = std::vector<T, PsramAllocator<T>>;
#else
template <typename T>
using LargeVector = std::vector<T>;
#endif

}  // namespace processing
