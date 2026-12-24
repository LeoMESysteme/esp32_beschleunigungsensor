#include "xyz_capture.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdio>
#include <cstring>

#include "esp_attr.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "iis3dwb.hpp"
#include "processing.hpp"
#include "setup_changes.hpp"
#include "shadow_cycle.hpp"

namespace capture {
namespace {

constexpr uint32_t WAKE_CONTROL = 2U;
// The capture task polls the FIFO because the INT1 output stays off (see iis3dwb::init).
// Each wake reads every complete block, so a cycle is 4 ms plus that work: 7.4 ms and about
// 197 entries on average in the 1-hour acceptance run, well inside the 512-entry FIFO.
constexpr TickType_t FIFO_POLL_TICKS = pdMS_TO_TICKS(4);
constexpr uint32_t FIFO_STALL_US = 100'000;
constexpr uint16_t FIFO_CAPACITY = 512;
constexpr int64_t LOAD_PERIOD_US = 1'000'000;
// A 449-byte burst takes 0.36 ms at 10 MHz. Far longer means the transfer is lost.
constexpr TickType_t BURST_TIMEOUT = pdMS_TO_TICKS(10) + 1;

// PSRAM: 768 KiB of blocks and 16 KiB of times. The CPU writes and reads each slot once, in order,
// which suits the PSRAM cache.
EXT_RAM_BSS_ATTR std::array<Block, ring_blocks> ring;
EXT_RAM_BSS_ATTR std::array<uint64_t, ring_blocks> ring_us;  // uptime when each block was read
std::atomic<uint32_t> write_block{0};
std::atomic<uint32_t> read_block{0};
std::atomic<State> capture_state{State::initialising};
std::atomic<bool> stop_requested{false};
Profile session_profile = Profile::full;
TaskHandle_t sensor_task;
int8_t trim;
Result run_result;
portMUX_TYPE snapshot_lock = portMUX_INITIALIZER_UNLOCKED;
Snapshot current_status;
bool fifo_usable = true;
std::atomic<int> requested_clock_hz{iis3dwb::default_clock_hz};
std::atomic<bool> requested_dma{true};
std::atomic<uint32_t> requested_range_g{iis3dwb::default_range_g};

// Time accounting for the load line of the shell command status.
struct LoadCounter {
    int64_t period_start_us;
    int64_t wait_us;
    int64_t spi_us;
    uint32_t blocks;
} load;

template <typename F>
auto timed(int64_t &total, F &&call)
{
    const int64_t start = esp_timer_get_time();
    auto result = call();
    total += esp_timer_get_time() - start;
    return result;
}

// With PSRAM, ESP-IDF builds with -mdisable-hardware-atomics, so std::atomic is not lock-free
// at compile time. The runtime helpers use S32C1I for internal RAM and a critical section
// otherwise. Keep every atomic in internal RAM.
static_assert(sizeof(std::atomic<uint32_t>) == sizeof(uint32_t));

bool validate_and_unpack_fifo_block(const iis3dwb::Burst &source, Block &block, int &next_slot)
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

void publish_load(int64_t now_us)
{
    const int64_t period = now_us - load.period_start_us;
    if (period < LOAD_PERIOD_US) {
        return;
    }
    const float busy = 100.0F * static_cast<float>(period - load.wait_us) / period;
    const float spi = 100.0F * static_cast<float>(load.spi_us) / period;
    const float per_block = load.blocks ? static_cast<float>(load.spi_us) / load.blocks : 0.0F;
    portENTER_CRITICAL(&snapshot_lock);
    current_status.has_load = true;
    current_status.core1_busy_percent = busy;
    current_status.spi_percent = spi;
    current_status.spi_us_per_block = per_block;
    portEXIT_CRITICAL(&snapshot_lock);
    load = {now_us, 0, 0, 0};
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
    current_status.first_block_us = run_result.first_block_us;
    current_status.fifo_wakeups = run_result.fifo_wakeups;
    current_status.fifo_high_water = run_result.fifo_high_water;
    current_status.longest_block_us = run_result.longest_block_us;
    current_status.fifo_overruns = run_result.fifo_overruns;
    current_status.spi_errors = run_result.spi_errors;
    current_status.tag_errors = run_result.tag_errors;
    current_status.dropped_blocks = run_result.dropped_blocks;
    current_status.ring_high_water_blocks = run_result.ring_high_water_blocks;
    portEXIT_CRITICAL(&snapshot_lock);
}

// Processes one burst and publishes status. Full capture also queues a native block.
// Returns false on a tag error.
bool store(const iis3dwb::Burst &burst, int64_t read_us, int &next_slot, bool retain_raw,
           Block &scratch)
{
    const uint32_t write = retain_raw ? write_block.load(std::memory_order_relaxed) : 0;
    Block &block = retain_raw ? ring[write % ring_blocks] : scratch;
    if (!validate_and_unpack_fifo_block(burst, block, next_slot)) {
        ++run_result.tag_errors;
        return false;
    }
    if (run_result.samples == 0) {
        run_result.first_block_us = read_us;
    }
    run_result.last_block_us = read_us;
    run_result.samples += samples_per_block;
    if (retain_raw) {
        const uint32_t used = write - read_block.load(std::memory_order_acquire);
        run_result.ring_high_water_blocks = std::max(run_result.ring_high_water_blocks, used + 1);
        ring_us[write % ring_blocks] = read_us;
    }
    const int64_t start_us = esp_timer_get_time();
    processing::feed(block);
    shadow::feed(block, read_us, run_result.samples - samples_per_block);
    run_result.longest_block_us = std::max(run_result.longest_block_us,
                                           static_cast<uint32_t>(esp_timer_get_time() - start_us));
    publish(&block);
    // Advancing the write index tells the data task it can read this slot. Do it last
    // so the data task sees the complete block and its timestamp.
    if (retain_raw) {
        write_block.store(write + 1, std::memory_order_release);
    }
    return true;
}

void acquire(bool dma, bool retain_raw)
{
    Block scratch;
    int next_slot = -1;
    int64_t last_progress_us = esp_timer_get_time();
    load = {last_progress_us, 0, 0, 0};
    // DMA mode reads burst n+1 while it unpacks and processes burst n. pending is the slot of a
    // burst that was read but not stored yet. No polling call may run while a burst is in flight.
    int pending = -1;
    int64_t pending_us = 0;
    int slot = 0;
    bool in_flight = false;
    bool tag_ok = true;
    bool woke = true;  // a wake that has not read a block yet
    auto store_pending = [&] {
        if (pending >= 0 && tag_ok) {
            tag_ok = store(iis3dwb::buffer(pending), pending_us, next_slot, retain_raw, scratch);
        }
        pending = -1;
        return tag_ok;
    };

    while (true) {
        publish_load(esp_timer_get_time());
        iis3dwb::FifoStatus status{};
        const esp_err_t read_status =
            timed(load.spi_us, [&] { return iis3dwb::fifo_status(status); });
        if (read_status != ESP_OK || status.entries > FIFO_CAPACITY) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO status error=0x%X entries=%u", static_cast<unsigned>(read_status),
                          status.entries);
            ++run_result.spi_errors;
            break;
        }
        run_result.fifo_high_water = std::max<uint32_t>(run_result.fifo_high_water, status.entries);
        if (status.overrun) {
            ++run_result.fifo_overruns;
            break;
        }
        if (stop_requested.load(std::memory_order_relaxed)) {
            break;
        }
        if (status.entries < samples_per_block) {
            if (!store_pending()) {
                break;
            }
            if (esp_timer_get_time() - last_progress_us > FIFO_STALL_US) {
                char config[36];
                iis3dwb::read_diagnostics(config, sizeof(config));
                std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                              "FIFO stalled at %u: %.35s", status.entries, config);
                ++run_result.spi_errors;
                break;
            }
            timed(load.wait_us,
                  [] { return xTaskNotifyWait(0, WAKE_CONTROL, nullptr, FIFO_POLL_TICKS); });
            woke = true;
            continue;
        }

        if (retain_raw) {
            const uint32_t used = write_block.load(std::memory_order_relaxed) -
                                  read_block.load(std::memory_order_acquire) +
                                  (pending >= 0 ? 1 : 0);
            if (used >= ring_blocks) {
                ++run_result.dropped_blocks;
                break;
            }
        }
        const iis3dwb::Burst *burst = nullptr;
        esp_err_t error = ESP_OK;
        if (dma) {
            error = timed(load.spi_us, [&] { return iis3dwb::start_burst(slot); });
            in_flight = error == ESP_OK;
            if (in_flight && !store_pending()) {
                break;  // the burst in flight is collected after the loop
            }
            if (in_flight) {
                error = timed(load.wait_us,
                              [&] { return iis3dwb::finish_burst(burst, BURST_TIMEOUT); });
                // After a timeout the transaction is still queued. Collect it after the loop.
                in_flight = error != ESP_OK;
            }
        } else {
            error = timed(load.spi_us, [&] { return iis3dwb::read_burst(burst); });
        }
        if (error != ESP_OK) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO burst error=0x%X", static_cast<unsigned>(error));
            ++run_result.spi_errors;
            break;
        }
        ++load.blocks;
        if (woke) {
            ++run_result.fifo_wakeups;
            woke = false;
        }
        last_progress_us = esp_timer_get_time();
        pending = burst == &iis3dwb::buffer(1) ? 1 : 0;
        pending_us = last_progress_us;
        slot = pending ^ 1;
        if (!dma && !store_pending()) {
            break;
        }
    }

    if (in_flight) {
        const iis3dwb::Burst *burst = nullptr;
        if (iis3dwb::finish_burst(burst, BURST_TIMEOUT) != ESP_OK) {
            ++run_result.spi_errors;
        }
    }
    store_pending();
}

}  // namespace

void run(void *)
{
    sensor_task = xTaskGetCurrentTaskHandle();
    uint8_t sensor_id = 0;
    esp_err_t init = iis3dwb::init(trim, sensor_id);
    portENTER_CRITICAL(&snapshot_lock);
    current_status.sensor_id = sensor_id;
    current_status.frequency_trim = trim;
    current_status.range_g = iis3dwb::range_g();
    portEXIT_CRITICAL(&snapshot_lock);
    if (init != ESP_OK) {
        capture_state.store(State::unavailable, std::memory_order_release);
        ESP_LOGE("capture", "Sensor setup failed: %s", esp_err_to_name(init));
        vTaskDelete(nullptr);
        return;
    }
    portENTER_CRITICAL(&snapshot_lock);
    current_status.spi_clock_khz = iis3dwb::actual_clock_khz();
    portEXIT_CRITICAL(&snapshot_lock);
    capture_state.store(State::idle, std::memory_order_release);

    while (true) {
        xTaskNotifyWait(0, WAKE_CONTROL, nullptr, portMAX_DELAY);
        if (state() != State::starting) {
            continue;
        }
        run_result = {};
        shadow::capture_boundary();
        const bool full = session_profile == Profile::full;
        uint8_t range;
        bool dma;
        int clock_hz;
        {
            // One complete revision of the settings: a waiting candidate becomes active now,
            // and nothing changes until every value of this session is taken.
            const auto settings = setup::start_capture();
            range = static_cast<uint8_t>(requested_range_g.load(std::memory_order_relaxed));
            dma = requested_dma.load(std::memory_order_relaxed);
            clock_hz = requested_clock_hz.load(std::memory_order_relaxed);
            processing::reset(full, iis3dwb::m_s2_per_count(range));
        }
        portENTER_CRITICAL(&snapshot_lock);
        current_status.has_load = false;
        current_status.range_g = range;
        current_status.has_session = true;
        current_status.profile = session_profile;
        current_status.configured = false;
        portEXIT_CRITICAL(&snapshot_lock);
        publish(nullptr);
        uint32_t mismatches = 0;
        esp_err_t clock = iis3dwb::set_range(range);
        if (clock == ESP_OK) {
            clock = iis3dwb::set_clock(clock_hz, mismatches);
        }
        portENTER_CRITICAL(&snapshot_lock);
        current_status.spi_clock_khz = iis3dwb::actual_clock_khz();
        current_status.spi_dma = dma;
        current_status.clock_check_mismatches = mismatches;
        // Only now are the values of this revision in the sensor. read reports them as active.
        current_status.configured = clock == ESP_OK;
        portEXIT_CRITICAL(&snapshot_lock);
        if (clock != ESP_OK) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "SPI range/clock check error=0x%X mismatches=%u",
                          static_cast<unsigned>(clock), static_cast<unsigned>(mismatches));
            ++run_result.spi_errors;
        } else if (iis3dwb::set_fifo(true) == ESP_OK) {
            capture_state.store(State::recording, std::memory_order_release);
            acquire(dma, full);
            processing::finish_session();
        } else {
            ++run_result.spi_errors;
        }
        const bool fifo_stopped = iis3dwb::set_fifo(false) == ESP_OK;
        if (!fifo_stopped) {
            ++run_result.spi_errors;
        }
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

bool start(Profile profile)
{
    if (state() != State::idle) {
        return false;
    }
    stop_requested.store(false, std::memory_order_relaxed);
    session_profile = profile;
    capture_state.store(State::starting, std::memory_order_release);
    xTaskNotify(sensor_task, WAKE_CONTROL, eSetBits);
    return true;
}

bool set_spi(int clock_hz, bool dma)
{
    if (clock_hz < iis3dwb::min_clock_hz || clock_hz > iis3dwb::max_clock_hz ||
        session_active(state())) {
        return false;
    }
    requested_clock_hz.store(clock_hz, std::memory_order_relaxed);
    requested_dma.store(dma, std::memory_order_relaxed);
    return true;
}

bool set_range(uint8_t range_g)
{
    if (!iis3dwb::valid_range(range_g)) {
        return false;
    }
    requested_range_g.store(range_g, std::memory_order_relaxed);
    return true;
}

uint8_t requested_range()
{
    return static_cast<uint8_t>(requested_range_g.load(std::memory_order_relaxed));
}

SpiSettings spi_settings()
{
    return {requested_clock_hz.load(std::memory_order_relaxed),
            requested_dma.load(std::memory_order_relaxed)};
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
