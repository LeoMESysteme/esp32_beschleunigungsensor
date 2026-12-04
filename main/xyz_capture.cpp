#include "xyz_capture.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdio>
#include <cstring>

#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "iis3dwb.hpp"
#include "processing.hpp"

namespace capture {
namespace {

constexpr uint32_t WAKE_WATERMARK = 1U;
constexpr uint32_t WAKE_CONTROL = 2U;
constexpr uint32_t FIFO_STALL_US = 100'000;
constexpr uint16_t FIFO_CAPACITY = 512;

std::array<Block, ring_blocks> ring;
std::array<uint64_t, ring_blocks> ring_us;  // uptime when each block was read
std::atomic<uint32_t> write_block{0};
std::atomic<uint32_t> read_block{0};
std::atomic<uint32_t> interrupts{0};
std::atomic<State> capture_state{State::initialising};
std::atomic<bool> stop_requested{false};
TaskHandle_t sensor_task;
int8_t trim;
Result run_result;
portMUX_TYPE snapshot_lock = portMUX_INITIALIZER_UNLOCKED;
Snapshot current_status;
bool fifo_usable = true;

// With PSRAM, ESP-IDF builds with -mdisable-hardware-atomics, so std::atomic is not lock-free
// at compile time. The runtime helpers use S32C1I for internal RAM and a critical section
// otherwise, both safe in the watermark ISR. Keep every atomic in internal RAM.
static_assert(sizeof(std::atomic<uint32_t>) == sizeof(uint32_t));

void watermark_isr(void *)
{
    BaseType_t woken = pdFALSE;
    interrupts.fetch_add(1, std::memory_order_relaxed);
    xTaskNotifyFromISR(sensor_task, WAKE_WATERMARK, eSetBits, &woken);
    if (woken) {
        portYIELD_FROM_ISR();
    }
}

bool unpack(const iis3dwb::Burst &source, Block &block, int &next_slot)
{
    for (size_t sample = 0; sample < samples_per_block; ++sample) {
        const uint8_t *entry = source.data() + sample * iis3dwb::fifo_entry_bytes;
        const uint8_t tag = entry[0];
        const int slot = (tag >> 1) & 3;
        if ((tag >> 3) != 0x02 || (std::popcount(tag) & 1) ||
            (next_slot >= 0 && slot != next_slot)) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "tag=0x%02X slot=%d expected=%d entry=%u", tag, slot, next_slot,
                          static_cast<unsigned>(sample));
            return false;
        }
        next_slot = (slot + 1) & 3;
        std::memcpy(block.data() + sample * bytes_per_sample, entry + 1, bytes_per_sample);
    }
    return true;
}

void publish(const Block *block)
{
    portENTER_CRITICAL(&snapshot_lock);
    if (block) {
        const uint8_t *sample = block->data() + block->size() - bytes_per_sample;
        for (size_t axis = 0; axis < current_status.xyz.size(); ++axis) {
            const uint16_t bits = sample[2 * axis] | (sample[2 * axis + 1] << 8);
            current_status.xyz[axis] = std::bit_cast<int16_t>(bits);
        }
        current_status.has_sample = true;
        current_status.latest_block_us = run_result.last_block_us;
    } else if (run_result.samples == 0) {
        current_status.has_sample = false;
    }
    current_status.samples = run_result.samples;
    current_status.fifo_overruns = run_result.fifo_overruns;
    current_status.spi_errors = run_result.spi_errors;
    current_status.tag_errors = run_result.tag_errors;
    current_status.dropped_blocks = run_result.dropped_blocks;
    current_status.ring_high_water_blocks = run_result.ring_high_water_blocks;
    portEXIT_CRITICAL(&snapshot_lock);
}

void acquire()
{
    int next_slot = -1;
    int64_t last_progress_us = esp_timer_get_time();
    while (true) {
        iis3dwb::FifoStatus status{};
        const esp_err_t read_status = iis3dwb::fifo_status(status);
        if (read_status != ESP_OK || status.entries > FIFO_CAPACITY) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO status error=0x%X entries=%u", static_cast<unsigned>(read_status),
                          status.entries);
            ++run_result.spi_errors;
            break;
        }
        if (status.overrun) {
            ++run_result.fifo_overruns;
            break;
        }
        if (stop_requested.load(std::memory_order_relaxed)) {
            break;
        }
        if (status.entries < samples_per_block) {
            if (esp_timer_get_time() - last_progress_us > FIFO_STALL_US) {
                char config[36];
                iis3dwb::read_diagnostics(config, sizeof(config));
                std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                              "FIFO stalled at %u: %.35s", status.entries, config);
                ++run_result.spi_errors;
                break;
            }
            // Bound the wait even if a watermark edge is missed.
            xTaskNotifyWait(0, WAKE_CONTROL | WAKE_WATERMARK, nullptr, pdMS_TO_TICKS(4));
            continue;
        }

        const uint32_t write = write_block.load(std::memory_order_relaxed);
        const uint32_t used = write - read_block.load(std::memory_order_acquire);
        if (used == ring_blocks) {
            ++run_result.dropped_blocks;
            break;
        }
        const iis3dwb::Burst *burst = nullptr;
        const esp_err_t read_burst = iis3dwb::read_burst(burst);
        if (read_burst != ESP_OK) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO burst error=0x%X", static_cast<unsigned>(read_burst));
            ++run_result.spi_errors;
            break;
        }
        last_progress_us = esp_timer_get_time();
        if (!unpack(*burst, ring[write % ring_blocks], next_slot)) {
            ++run_result.tag_errors;
            break;
        }

        if (run_result.samples == 0) {
            run_result.first_block_us = last_progress_us;
        }
        run_result.last_block_us = last_progress_us;
        run_result.samples += samples_per_block;
        run_result.ring_high_water_blocks = std::max(run_result.ring_high_water_blocks, used + 1);
        ring_us[write % ring_blocks] = last_progress_us;
        processing::feed(ring[write % ring_blocks]);
        publish(&ring[write % ring_blocks]);
        write_block.store(write + 1, std::memory_order_release);
    }
}

}  // namespace

void run(void *)
{
    sensor_task = xTaskGetCurrentTaskHandle();
    uint8_t sensor_id = 0;
    esp_err_t init = iis3dwb::init(watermark_isr, trim, sensor_id);
    portENTER_CRITICAL(&snapshot_lock);
    current_status.sensor_id = sensor_id;
    current_status.frequency_trim = trim;
    portEXIT_CRITICAL(&snapshot_lock);
    if (init != ESP_OK) {
        capture_state.store(State::unavailable, std::memory_order_release);
        ESP_LOGE("capture", "Sensor setup failed: %s", esp_err_to_name(init));
        vTaskDelete(nullptr);
        return;
    }
    capture_state.store(State::idle, std::memory_order_release);

    while (true) {
        xTaskNotifyWait(0, WAKE_CONTROL | WAKE_WATERMARK, nullptr, portMAX_DELAY);
        if (state() != State::starting) {
            continue;
        }
        run_result = {};
        processing::reset();
        publish(nullptr);
        const auto initial_interrupts = interrupts.load(std::memory_order_relaxed);
        if (iis3dwb::set_fifo(true) == ESP_OK) {
            capture_state.store(State::recording, std::memory_order_release);
            acquire();
            processing::finish_session();
        } else {
            ++run_result.spi_errors;
        }
        const bool fifo_stopped = iis3dwb::set_fifo(false) == ESP_OK;
        if (!fifo_stopped) {
            ++run_result.spi_errors;
        }
        run_result.watermark_interrupts =
            interrupts.load(std::memory_order_relaxed) - initial_interrupts;
        // A failed bypass leaves the FIFO state uncertain. Expose the result, then require a reset.
        fifo_usable = fifo_stopped;
        publish(nullptr);
        capture_state.store(State::finished, std::memory_order_release);
    }
}

Snapshot snapshot()
{
    portENTER_CRITICAL(&snapshot_lock);
    const Snapshot copy = current_status;
    portEXIT_CRITICAL(&snapshot_lock);
    return copy;
}

uint32_t queued_blocks()
{
    const uint32_t read = read_block.load(std::memory_order_acquire);
    return write_block.load(std::memory_order_acquire) - read;
}

State state()
{
    return capture_state.load(std::memory_order_acquire);
}

int8_t frequency_trim()
{
    return trim;
}

bool start()
{
    if (state() != State::idle) {
        return false;
    }
    stop_requested.store(false, std::memory_order_relaxed);
    capture_state.store(State::starting, std::memory_order_release);
    xTaskNotify(sensor_task, WAKE_CONTROL, eSetBits);
    return true;
}

void stop()
{
    stop_requested.store(true, std::memory_order_relaxed);
    xTaskNotify(sensor_task, WAKE_CONTROL, eSetBits);
}

const Block *front()
{
    const uint32_t read = read_block.load(std::memory_order_relaxed);
    if (read == write_block.load(std::memory_order_acquire)) {
        return nullptr;
    }
    return &ring[read % ring_blocks];
}

uint64_t front_us()
{
    return ring_us[read_block.load(std::memory_order_relaxed) % ring_blocks];
}

void pop()
{
    read_block.store(read_block.load(std::memory_order_relaxed) + 1, std::memory_order_release);
}

const Result &result()
{
    return run_result;
}

void release_session()
{
    read_block.store(write_block.load(std::memory_order_relaxed), std::memory_order_release);
    capture_state.store(fifo_usable ? State::idle : State::unavailable, std::memory_order_release);
}

}  // namespace capture
