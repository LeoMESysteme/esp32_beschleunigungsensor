#include "xyz_capture.hpp"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <mutex>

#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "iis3dwb.hpp"
#include "nvs.h"
#include "processing.hpp"
#include "sensor_diag.hpp"

namespace capture {
namespace {

constexpr uint32_t WAKE_WATERMARK = 1U;
constexpr uint32_t WAKE_CONTROL = 2U;
constexpr TickType_t DIAG_TIMEOUT = pdMS_TO_TICKS(3000);
constexpr uint32_t FIFO_STALL_US = 100'000;
constexpr uint16_t FIFO_CAPACITY = 512;
constexpr int64_t LOAD_PERIOD_US = 1'000'000;
// A 449-byte burst takes 0.36 ms at 10 MHz. Far longer means the transfer is lost.
constexpr TickType_t BURST_TIMEOUT = pdMS_TO_TICKS(10) + 1;

std::array<Block, ring_blocks> ring;
std::array<uint64_t, ring_blocks> ring_us;  // uptime when each block was read
std::atomic<uint32_t> write_block{0};
std::atomic<uint32_t> read_block{0};
std::atomic<uint32_t> interrupts{0};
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
std::atomic<BurstMode> requested_mode{BurstMode::dma};
std::atomic<int> requested_drive{2};
std::atomic<int> requested_cs{4};
std::atomic<int> requested_spi_mode{0};
// Scope trigger for diagnostics: pad D3 (GPIO4) goes high when a burst fails the tag check.
// Only armed while CS sits on pad D4, because D3 is the default CS pin.
constexpr gpio_num_t PIN_SCOPE_TRIGGER = GPIO_NUM_4;
bool scope_trigger_armed = false;

// Diagnostics. The capture task writes them under diag_mutex, outside the per-block path.
// The previous good burst is copied to internal RAM after every stored burst, because the DMA
// buffer it came from is already being refilled when the next burst fails.
std::mutex diag_mutex;
EXT_RAM_BSS_ATTR Diagnostics diag;
iis3dwb::Burst last_good;
bool last_good_valid;
BurstMode session_mode = BurstMode::dma;
int64_t session_start_us;
int64_t session_limit_us;  // self-test session length, 0 = until stopped or an error

// Quiet burst diagnostics, see set_quiet().
std::atomic<uint8_t> quiet_mask{0};
std::atomic<uint32_t> quiet_bursts{0};
std::atomic<uint32_t> quiet_core0_late{0};
std::atomic<uint32_t> quiet_longest_hold_us{0};
TaskHandle_t usb_task;
TaskHandle_t hold_task;
std::atomic<bool> hold_active{false};
std::atomic<bool> hold_release{false};
constexpr int64_t HOLD_LIMIT_US = 3'000;     // core 0 is never held longer than this
constexpr int64_t HOLD_START_WAIT_US = 200;  // how long the capture task waits for core 0

// Runs on core 0 above the data stream and shell tasks. While it spins, no task below its
// priority runs on core 0. Interrupts still run.
void hold_core0(void *)
{
    while (true) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        const int64_t start = esp_timer_get_time();
        hold_active.store(true);
        int64_t now = start;
        while (!hold_release.load() && now - start < HOLD_LIMIT_US) {
            now = esp_timer_get_time();
        }
        hold_active.store(false);
        const auto held = static_cast<uint32_t>(now - start);
        if (held > quiet_longest_hold_us.load(std::memory_order_relaxed)) {
            quiet_longest_hold_us.store(held, std::memory_order_relaxed);
        }
    }
}

// Quietens the chip for the lifetime of the object, as the mask asks.
class QuietBurst {
public:
    explicit QuietBurst(uint8_t mask) : mask_(mask)
    {
        if (mask_ == 0) {
            return;
        }
        quiet_bursts.fetch_add(1, std::memory_order_relaxed);
        if ((mask_ & quiet_usb_task) && usb_task) {
            vTaskSuspend(usb_task);
        }
        if ((mask_ & quiet_core0) && hold_task) {
            hold_release.store(false);
            xTaskNotifyGive(hold_task);
            const int64_t start = esp_timer_get_time();
            while (!hold_active.load() && esp_timer_get_time() - start < HOLD_START_WAIT_US) {
            }
            if (!hold_active.load()) {
                quiet_core0_late.fetch_add(1, std::memory_order_relaxed);
            }
        }
    }

    ~QuietBurst()
    {
        if ((mask_ & quiet_core0) && hold_task) {
            hold_release.store(true);
        }
        if ((mask_ & quiet_usb_task) && usb_task) {
            vTaskResume(usb_task);
        }
    }

    QuietBurst(const QuietBurst &) = delete;
    QuietBurst &operator=(const QuietBurst &) = delete;

private:
    uint8_t mask_;
};

// Self-test state, see arm_selftest(). The user LED blinks from an esp_timer callback.
constexpr char SELFTEST_NAMESPACE[] = "selftest";
constexpr char SELFTEST_KEY[] = "result";
constexpr gpio_num_t PIN_USER_LED = GPIO_NUM_21;
constexpr uint64_t LED_HALF_PERIOD_US = 250'000;
bool led_level;
bool interrupt_attached;
std::atomic<DiagRequest> diag_request{DiagRequest::none};
esp_err_t diag_result;
StaticSemaphore_t diag_done_storage;
SemaphoreHandle_t diag_done;

// The error that ended a session, set where it is detected.
struct SessionError {
    ErrorClass kind;
    esp_err_t error;
} session_error;

// Where the burst being checked came from.
struct BurstInfo {
    int slot;
    uint16_t fifo_entries;
    int64_t read_us;
};

struct TagError {
    uint8_t entry;
    uint8_t tag;
    int8_t slot;
    int8_t expected;
} tag_error;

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
            tag_error = {static_cast<uint8_t>(sample), tag, static_cast<int8_t>(slot),
                         static_cast<int8_t>(next_slot)};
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
    current_status.fifo_overruns = run_result.fifo_overruns;
    current_status.spi_errors = run_result.spi_errors;
    current_status.tag_errors = run_result.tag_errors;
    current_status.dropped_blocks = run_result.dropped_blocks;
    current_status.ring_high_water_blocks = run_result.ring_high_water_blocks;
    portEXIT_CRITICAL(&snapshot_lock);
}

void note_error(ErrorClass kind, esp_err_t error)
{
    if (session_error.kind == ErrorClass::none) {
        session_error = {kind, error};
    }
}

void arm_scope_trigger()
{
    scope_trigger_armed = iis3dwb::cs_gpio() != PIN_SCOPE_TRIGGER &&
                          gpio_reset_pin(PIN_SCOPE_TRIGGER) == ESP_OK &&
                          gpio_set_direction(PIN_SCOPE_TRIGGER, GPIO_MODE_OUTPUT) == ESP_OK &&
                          gpio_set_level(PIN_SCOPE_TRIGGER, 0) == ESP_OK;
    ESP_LOGI("capture", "scope trigger on D3 %s", scope_trigger_armed ? "armed" : "off, CS on D3");
}

// Copies the bad burst, the previous good burst and where they came from. Runs once per
// session at most, after the tag check failed.
void record_tag_fault(const iis3dwb::Burst &burst, const BurstInfo &info)
{
    std::lock_guard lock(diag_mutex);
    TagFault &fault = diag.tag_fault;
    fault.valid = true;
    fault.session = diag.sessions;
    fault.mode = session_mode;
    fault.time_us = info.read_us;
    fault.since_start_us = info.read_us - session_start_us;
    fault.samples_before = run_result.samples;
    fault.buffer_slot = static_cast<uint8_t>(info.slot);
    fault.fifo_entries = info.fifo_entries;
    fault.entry = tag_error.entry;
    fault.offset = static_cast<uint16_t>(tag_error.entry * iis3dwb::fifo_entry_bytes);
    fault.tag = tag_error.tag;
    fault.slot = tag_error.slot;
    fault.expected_slot = tag_error.expected;
    fault.bytes_from_offset = static_cast<uint16_t>(burst.size() - fault.offset);
    fault.zero_bytes_from_offset =
        static_cast<uint16_t>(std::count(burst.begin() + fault.offset, burst.end(), uint8_t{0x00}));
    fault.ff_bytes_from_offset =
        static_cast<uint16_t>(std::count(burst.begin() + fault.offset, burst.end(), uint8_t{0xFF}));
    fault.bad = burst;
    fault.has_previous = last_good_valid;
    fault.previous = last_good;
}

// Processes one burst and publishes status. Full capture also queues a native block.
// Returns false on a tag error.
bool store(const iis3dwb::Burst &burst, const BurstInfo &info, int &next_slot, bool retain_raw,
           Block &scratch)
{
    const uint32_t write = retain_raw ? write_block.load(std::memory_order_relaxed) : 0;
    Block &block = retain_raw ? ring[write % ring_blocks] : scratch;
    if (!validate_and_unpack_fifo_block(burst, block, next_slot)) {
        if (scope_trigger_armed) {
            gpio_set_level(PIN_SCOPE_TRIGGER, 1);
        }
        ++run_result.tag_errors;
        note_error(ErrorClass::tag_sequence, ESP_ERR_INVALID_RESPONSE);
        record_tag_fault(burst, info);
        return false;
    }
    std::memcpy(last_good.data(), burst.data(), burst.size());
    last_good_valid = true;
    if (run_result.samples == 0) {
        run_result.first_block_us = info.read_us;
    }
    run_result.last_block_us = info.read_us;
    run_result.samples += samples_per_block;
    if (retain_raw) {
        const uint32_t used = write - read_block.load(std::memory_order_acquire);
        run_result.ring_high_water_blocks = std::max(run_result.ring_high_water_blocks, used + 1);
        ring_us[write % ring_blocks] = info.read_us;
    }
    processing::feed(block);
    publish(&block);
    // Advancing the write index tells the data task it can read this slot. Do it last
    // so the data task sees the complete block and its timestamp.
    if (retain_raw) {
        write_block.store(write + 1, std::memory_order_release);
    }
    return true;
}

// Returns the FIFO level of the last status read.
uint16_t acquire(BurstMode mode, bool retain_raw)
{
    const bool dma = mode == BurstMode::dma;
    Block scratch;
    int next_slot = -1;
    int64_t last_progress_us = esp_timer_get_time();
    uint16_t last_entries = 0;
    load = {last_progress_us, 0, 0, 0};
    // DMA mode reads burst n+1 while it unpacks and processes burst n. pending is the burst that
    // was read but not stored yet. No polling call may run while a burst is in flight.
    BurstInfo pending{-1, 0, 0};
    int slot = 0;
    bool in_flight = false;
    bool tag_ok = true;
    auto store_pending = [&] {
        if (pending.slot >= 0 && tag_ok) {
            tag_ok = store(iis3dwb::buffer(pending.slot), pending, next_slot, retain_raw, scratch);
        }
        pending.slot = -1;
        return tag_ok;
    };

    while (true) {
        publish_load(esp_timer_get_time());
        iis3dwb::FifoStatus status{};
        const esp_err_t read_status =
            timed(load.spi_us, [&] { return iis3dwb::fifo_status(status); });
        last_entries = status.entries;
        if (read_status != ESP_OK || status.entries > FIFO_CAPACITY) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO status error=0x%X entries=%u", static_cast<unsigned>(read_status),
                          status.entries);
            ++run_result.spi_errors;
            note_error(read_status != ESP_OK ? ErrorClass::spi_transport : ErrorClass::fifo,
                       read_status != ESP_OK ? read_status : ESP_ERR_INVALID_SIZE);
            break;
        }
        if (status.overrun) {
            ++run_result.fifo_overruns;
            note_error(ErrorClass::fifo, ESP_FAIL);
            break;
        }
        if (stop_requested.load(std::memory_order_relaxed)) {
            break;
        }
        if (session_limit_us > 0 && esp_timer_get_time() - session_start_us >= session_limit_us) {
            break;  // self-test session ran its full length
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
                note_error(ErrorClass::fifo, ESP_ERR_TIMEOUT);
                break;
            }
            // Bound the wait even if a watermark edge is missed.
            timed(load.wait_us, [] {
                return xTaskNotifyWait(0, WAKE_CONTROL | WAKE_WATERMARK, nullptr, pdMS_TO_TICKS(4));
            });
            continue;
        }

        if (retain_raw) {
            const uint32_t used = write_block.load(std::memory_order_relaxed) -
                                  read_block.load(std::memory_order_acquire) +
                                  (pending.slot >= 0 ? 1 : 0);
            if (used >= ring_blocks) {
                ++run_result.dropped_blocks;
                break;
            }
        }
        const iis3dwb::Burst *burst = nullptr;
        esp_err_t error = ESP_OK;
        ErrorClass error_kind = ErrorClass::spi_transport;
        const uint8_t quiet = quiet_mask.load(std::memory_order_relaxed);
        if (dma) {
            bool processed = true;
            {
                QuietBurst hush(quiet);
                error = timed(load.spi_us, [&] { return iis3dwb::start_burst(slot); });
                in_flight = error == ESP_OK;
                if (in_flight && !(quiet & quiet_defer)) {
                    processed = store_pending();
                }
                if (in_flight && processed) {
                    error = timed(load.wait_us,
                                  [&] { return iis3dwb::finish_burst(burst, BURST_TIMEOUT); });
                    // After a timeout the transaction is still queued. Collect it after the loop.
                    in_flight = error != ESP_OK;
                    error_kind = ErrorClass::dma;
                }
            }
            if (!processed) {
                break;  // the burst in flight is collected after the loop
            }
            // Deferred: process the previous block now that the burst is done.
            if ((quiet & quiet_defer) && error == ESP_OK && !store_pending()) {
                break;
            }
        } else {
            QuietBurst hush(quiet);
            error = timed(load.spi_us, [&] { return iis3dwb::read_burst(burst); });
        }
        if (error != ESP_OK) {
            std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                          "FIFO burst error=0x%X", static_cast<unsigned>(error));
            ++run_result.spi_errors;
            note_error(error_kind, error);
            break;
        }
        ++load.blocks;
        last_progress_us = esp_timer_get_time();
        pending = {burst == &iis3dwb::buffer(1) ? 1 : 0, status.entries, last_progress_us};
        slot = pending.slot ^ 1;
        if (!dma && !store_pending()) {
            break;
        }
    }

    // Finish the DMA transfer in flight before any other SPI access, such as the error dump.
    if (in_flight) {
        const iis3dwb::Burst *burst = nullptr;
        const esp_err_t error = iis3dwb::finish_burst(burst, BURST_TIMEOUT);
        if (error != ESP_OK) {
            ++run_result.spi_errors;
            note_error(ErrorClass::dma, error);
        }
    }
    store_pending();
    return last_entries;
}

}  // namespace

ErrorClass classify_dump(const iis3dwb::RegisterDump &dump, bool fifo_on)
{
    if (dump.error != ESP_OK) {
        return ErrorClass::spi_transport;
    }
    const iis3dwb::DumpSummary summary = iis3dwb::summarize(dump, fifo_on);
    if (!summary.who_am_i_ok || summary.uniform) {
        return ErrorClass::spi_transport;
    }
    if (summary.mismatches == 0) {
        return ErrorClass::none;
    }
    // Three or more configured registers back at exactly their reset values. A transport error
    // would scatter, a single bad write would change one register.
    if (summary.mismatches >= 3 && summary.at_reset_value == summary.mismatches) {
        return ErrorClass::sensor_reset_suspected;
    }
    return ErrorClass::register_config;
}

namespace {

// Reads every register and keeps the result for `point`. Returns the class of what it found.
ErrorClass take_dump(DumpPoint point, bool fifo_on)
{
    iis3dwb::RegisterDump dump{};
    iis3dwb::dump_registers(dump);
    const ErrorClass verdict = classify_dump(dump, fifo_on);
    {
        std::lock_guard lock(diag_mutex);
        diag.dumps[static_cast<size_t>(point)] = {
            true, fifo_on, diag.sessions, static_cast<uint64_t>(esp_timer_get_time()), dump};
    }
    if (verdict != ErrorClass::none) {
        ESP_LOGW("capture", "register dump %s: %s", dump_point_name(point),
                 error_class_name(verdict));
    }
    return verdict;
}

void record_error(ErrorClass kind, ErrorClass verdict, esp_err_t error, const char *text)
{
    std::lock_guard lock(diag_mutex);
    ErrorRecord &record = diag.last_error;
    record.valid = true;
    record.kind = kind;
    record.dump_verdict = verdict;
    record.error = error;
    record.session = diag.sessions;
    record.time_us = esp_timer_get_time();
    std::snprintf(record.text.data(), record.text.size(), "%s", text);
}

esp_err_t run_check()
{
    iis3dwb::CheckReport report{};
    esp_err_t error = iis3dwb::set_clock(requested_clock_hz.load(std::memory_order_relaxed));
    if (error == ESP_OK) {
        error = iis3dwb::check_registers(report);
    } else {
        report.driver_error = error;
    }
    std::lock_guard lock(diag_mutex);
    diag.check = report;
    diag.check_valid = true;
    diag.check_us = esp_timer_get_time();
    return error;
}

void finish_configuration(esp_err_t &error)
{
    if (error == ESP_OK) {
        error = iis3dwb::configure(trim);
    }
    if (error == ESP_OK) {
        error = iis3dwb::set_clock(requested_clock_hz.load(std::memory_order_relaxed));
    }
    if (error == ESP_OK && take_dump(DumpPoint::after_init, false) != ErrorClass::none) {
        error = ESP_ERR_INVALID_RESPONSE;
    }
    if (error == ESP_OK && !interrupt_attached) {
        error = iis3dwb::attach_interrupt(watermark_isr);
        interrupt_attached = error == ESP_OK;
    }
    std::lock_guard lock(diag_mutex);
    diag.write_error = iis3dwb::last_write_error();
}

// Opens the sensor and configures it at 1 MHz, then switches to the capture clock.
esp_err_t initialise(uint8_t &sensor_id)
{
    esp_err_t error = iis3dwb::open(sensor_id);
    take_dump(DumpPoint::before_init, false);
    finish_configuration(error);
    return error;
}

// Software reset and full configuration, on request from the shell.
esp_err_t reset_sensor()
{
    {
        std::lock_guard lock(diag_mutex);
        ++diag.resets;
    }
    esp_err_t error = iis3dwb::set_bus_dma(true);
    if (error == ESP_OK) {
        error = iis3dwb::set_cs(requested_cs.load(std::memory_order_relaxed));
    }
    if (error == ESP_OK) {
        error = iis3dwb::set_spi_mode(requested_spi_mode.load(std::memory_order_relaxed));
    }
    if (error == ESP_OK) {
        error = iis3dwb::set_clock(iis3dwb::probe_clock_hz);
    }
    if (error == ESP_OK) {
        error = iis3dwb::software_reset();
    }
    take_dump(DumpPoint::after_reset, false);
    finish_configuration(error);
    if (error == ESP_OK) {
        error = run_check();
    }
    portENTER_CRITICAL(&snapshot_lock);
    current_status.frequency_trim = trim;
    current_status.spi_clock_khz = iis3dwb::actual_clock_khz();
    portEXIT_CRITICAL(&snapshot_lock);
    if (error == ESP_OK) {
        fifo_usable = true;
        State unavailable = State::unavailable;
        capture_state.compare_exchange_strong(unavailable, State::idle, std::memory_order_acq_rel);
    }
    return error;
}

// Serves a request the shell posted. Runs between sessions only.
void serve_diagnostics()
{
    const DiagRequest request = diag_request.exchange(DiagRequest::none);
    if (request == DiagRequest::none) {
        return;
    }
    switch (request) {
        case DiagRequest::dump:
            take_dump(DumpPoint::manual, false);
            diag_result = diag.dumps[static_cast<size_t>(DumpPoint::manual)].dump.error;
            break;
        case DiagRequest::check:
            diag_result = run_check();
            break;
        case DiagRequest::reset:
            diag_result = reset_sensor();
            break;
        case DiagRequest::none:
            break;
    }
    xSemaphoreGive(diag_done);
}

void run_session()
{
    run_result = {};
    session_error = {};
    last_good_valid = false;
    const bool full = session_profile == Profile::full;
    processing::reset(full);
    portENTER_CRITICAL(&snapshot_lock);
    current_status.has_load = false;
    portEXIT_CRITICAL(&snapshot_lock);
    publish(nullptr);
    const auto initial_interrupts = interrupts.load(std::memory_order_relaxed);
    session_mode = requested_mode.load(std::memory_order_relaxed);
    {
        std::lock_guard lock(diag_mutex);
        ++diag.sessions;
    }
    uint32_t mismatches = 0;
    esp_err_t clock = iis3dwb::set_bus_dma(session_mode != BurstMode::nodma);
    if (clock == ESP_OK) {
        clock = iis3dwb::set_cs(requested_cs.load(std::memory_order_relaxed));
    }
    if (clock == ESP_OK) {
        clock = iis3dwb::set_spi_mode(requested_spi_mode.load(std::memory_order_relaxed));
    }
    if (clock == ESP_OK) {
        arm_scope_trigger();
    }
    if (clock == ESP_OK) {
        clock = iis3dwb::set_clock(requested_clock_hz.load(std::memory_order_relaxed));
    }
    if (clock == ESP_OK) {
        clock = iis3dwb::set_drive(requested_drive.load(std::memory_order_relaxed));
    }
    if (clock == ESP_OK) {
        clock = run_check();
    }
    {
        std::lock_guard lock(diag_mutex);
        mismatches = diag.check.mismatches;
    }
    portENTER_CRITICAL(&snapshot_lock);
    current_status.spi_clock_khz = iis3dwb::actual_clock_khz();
    current_status.spi_mode = session_mode;
    current_status.clock_check_mismatches = mismatches;
    portEXIT_CRITICAL(&snapshot_lock);
    bool fifo_on = false;
    uint16_t last_entries = 0;
    if (clock != ESP_OK) {
        std::snprintf(run_result.diagnostic.data(), run_result.diagnostic.size(),
                      "SPI clock check error=0x%X mismatches=%u", static_cast<unsigned>(clock),
                      static_cast<unsigned>(mismatches));
        ++run_result.spi_errors;
        note_error(mismatches ? ErrorClass::register_config : ErrorClass::spi_transport, clock);
    } else {
        take_dump(DumpPoint::before_fifo_enable, false);
        const esp_err_t enable = iis3dwb::set_fifo(true);
        if (enable == ESP_OK) {
            fifo_on = true;
            take_dump(DumpPoint::after_fifo_enable, true);
            session_start_us = esp_timer_get_time();
            capture_state.store(State::recording, std::memory_order_release);
            last_entries = acquire(session_mode, full);
            processing::finish_session();
        } else {
            ++run_result.spi_errors;
            note_error(ErrorClass::spi_transport, enable);
        }
    }
    // Record the sensor state after an error before the FIFO is reset to bypass mode.
    if (session_error.kind != ErrorClass::none) {
        const ErrorClass verdict = take_dump(DumpPoint::after_error, fifo_on);
        record_error(session_error.kind, verdict, session_error.error,
                     run_result.diagnostic.data());
    }
    const bool fifo_stopped = iis3dwb::set_fifo(false) == ESP_OK;
    if (!fifo_stopped) {
        ++run_result.spi_errors;
    }
    take_dump(DumpPoint::after_fifo_disable, false);
    run_result.watermark_interrupts =
        interrupts.load(std::memory_order_relaxed) - initial_interrupts;
    {
        std::lock_guard lock(diag_mutex);
        SessionRecord &record = diag.last_session;
        record = {};
        record.valid = true;
        record.number = diag.sessions;
        record.mode = session_mode;
        record.clock_khz = iis3dwb::actual_clock_khz();
        record.start_us = fifo_on ? session_start_us : 0;
        record.end_us = esp_timer_get_time();
        record.samples = run_result.samples;
        record.fifo_overruns = run_result.fifo_overruns;
        record.spi_errors = run_result.spi_errors;
        record.tag_errors = run_result.tag_errors;
        record.last_fifo_entries = last_entries;
        record.diagnostic = run_result.diagnostic;
    }
    // A failed bypass leaves the FIFO state uncertain. Expose the result, then require a reset.
    fifo_usable = fifo_stopped;
    publish(nullptr);
    capture_state.store(State::finished, std::memory_order_release);
}

esp_err_t store_selftest(const SelfTestResult &result)
{
    nvs_handle_t handle;
    ESP_RETURN_ON_ERROR(nvs_open(SELFTEST_NAMESPACE, NVS_READWRITE, &handle), "capture",
                        "open self-test storage");
    esp_err_t error = nvs_set_blob(handle, SELFTEST_KEY, &result, sizeof(result));
    if (error == ESP_OK) {
        error = nvs_commit(handle);
    }
    nvs_close(handle);
    return error;
}

void toggle_led(void *)
{
    led_level = !led_level;
    gpio_set_level(PIN_USER_LED, led_level);
}

// Runs an armed self-test once, before the task serves the shell or the data port. The state
// stays `starting` between sessions, so neither can start a capture or a diagnostic request.
void run_armed_selftest()
{
    SelfTestResult result{};
    if (read_selftest(result) != ESP_OK || !result.armed) {
        return;
    }
    const int runs = std::min<int>(result.runs_planned, selftest_max_runs);
    const int64_t limit_us = int64_t{result.seconds} * 1'000'000;
    result.armed = 0;
    result.runs_done = 0;
    result.runs = {};
    // Disarm before the first session, so a power cut cannot repeat the test on the PC later.
    if (const esp_err_t error = store_selftest(result); error != ESP_OK) {
        ESP_LOGE("capture", "self-test not started: %s", esp_err_to_name(error));
        return;
    }
    ESP_LOGI("capture", "self-test: %d sessions of %u s, CS GPIO%u", runs, result.seconds,
             result.cs_gpio);
    capture_state.store(State::starting, std::memory_order_release);
    requested_cs.store(result.cs_gpio == 5 ? 5 : 4, std::memory_order_relaxed);
    esp_timer_handle_t led_timer = nullptr;
    const esp_timer_create_args_t led_args = {.callback = toggle_led,
                                              .arg = nullptr,
                                              .dispatch_method = ESP_TIMER_TASK,
                                              .name = "selftest_led",
                                              .skip_unhandled_events = true};
    if (gpio_reset_pin(PIN_USER_LED) == ESP_OK &&
        gpio_set_direction(PIN_USER_LED, GPIO_MODE_OUTPUT) == ESP_OK &&
        esp_timer_create(&led_args, &led_timer) == ESP_OK) {
        esp_timer_start_periodic(led_timer, LED_HALF_PERIOD_US);
    }
    for (int run = 0; run < runs; ++run) {
        SelfTestRun &entry = result.runs[run];
        entry.reset_ok = reset_sensor() == ESP_OK;
        if (entry.reset_ok) {
            session_profile = Profile::monitoring;
            stop_requested.store(false, std::memory_order_relaxed);
            session_limit_us = limit_us;
            run_session();
            session_limit_us = 0;
            capture_state.store(State::starting, std::memory_order_release);
            entry.samples = static_cast<uint32_t>(run_result.samples);
            entry.tag_errors = run_result.tag_errors;
            entry.error = static_cast<uint8_t>(session_error.kind);
            std::lock_guard lock(diag_mutex);
            if (session_error.kind != ErrorClass::none && diag.last_error.valid) {
                entry.verdict = static_cast<uint8_t>(diag.last_error.dump_verdict);
            }
        }
        result.runs_done = static_cast<uint8_t>(run + 1);
        // Keep the finished sessions in case the power goes before the end.
        if (const esp_err_t error = store_selftest(result); error != ESP_OK) {
            ESP_LOGE("capture", "self-test result not stored: %s", esp_err_to_name(error));
        }
    }
    if (led_timer) {
        esp_timer_stop(led_timer);
        esp_timer_delete(led_timer);
    }
    gpio_set_level(PIN_USER_LED, 1);  // off, the user LED is active low
    capture_state.store(fifo_usable ? State::idle : State::unavailable, std::memory_order_release);
    ESP_LOGI("capture", "self-test done");
}

}  // namespace

esp_err_t arm_selftest(int runs, int seconds)
{
    if (runs < 1 || runs > static_cast<int>(selftest_max_runs) || seconds < 1 || seconds > 600) {
        return ESP_ERR_INVALID_ARG;
    }
    SelfTestResult result{};
    result.armed = 1;
    result.runs_planned = static_cast<uint8_t>(runs);
    result.seconds = static_cast<uint16_t>(seconds);
    result.cs_gpio = static_cast<uint8_t>(requested_cs.load(std::memory_order_relaxed));
    return store_selftest(result);
}

esp_err_t read_selftest(SelfTestResult &result)
{
    result = {};
    nvs_handle_t handle;
    esp_err_t error = nvs_open(SELFTEST_NAMESPACE, NVS_READONLY, &handle);
    if (error == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;  // never armed
    }
    ESP_RETURN_ON_ERROR(error, "capture", "open self-test storage");
    size_t size = sizeof(result);
    error = nvs_get_blob(handle, SELFTEST_KEY, &result, &size);
    nvs_close(handle);
    if (error == ESP_ERR_NVS_NOT_FOUND) {
        result = {};
        return ESP_OK;
    }
    if (error == ESP_OK && size != sizeof(result)) {
        result = {};
        return ESP_ERR_INVALID_SIZE;
    }
    return error;
}

void run(void *)
{
    sensor_task = xTaskGetCurrentTaskHandle();
    usb_task = xTaskGetHandle("TinyUSB");
    if (xTaskCreatePinnedToCore(hold_core0, "hold_core0", 2048, nullptr, 20, &hold_task, 0) !=
        pdPASS) {
        hold_task = nullptr;
        ESP_LOGE("capture", "no core 0 hold task, quiet mode 4 unavailable");
    }
    diag_done = xSemaphoreCreateBinaryStatic(&diag_done_storage);
    uint8_t sensor_id = 0;
    const esp_err_t init = initialise(sensor_id);
    portENTER_CRITICAL(&snapshot_lock);
    current_status.sensor_id = sensor_id;
    current_status.frequency_trim = trim;
    current_status.spi_clock_khz = iis3dwb::actual_clock_khz();
    portEXIT_CRITICAL(&snapshot_lock);
    {
        std::lock_guard lock(diag_mutex);
        diag.init_error = init;
    }
    if (init != ESP_OK) {
        // Stay alive without capturing, so the shell can still read and reset the sensor.
        ESP_LOGE("capture", "Sensor setup failed: %s", esp_err_to_name(init));
        const auto &dump = diag.dumps[static_cast<size_t>(DumpPoint::after_init)];
        record_error(ErrorClass::spi_transport,
                     dump.valid ? classify_dump(dump.dump, false) : ErrorClass::spi_transport, init,
                     "sensor setup failed");
        capture_state.store(State::unavailable, std::memory_order_release);
    } else {
        capture_state.store(State::idle, std::memory_order_release);
        run_armed_selftest();
    }

    while (true) {
        serve_diagnostics();
        xTaskNotifyWait(0, WAKE_CONTROL | WAKE_WATERMARK, nullptr, portMAX_DELAY);
        serve_diagnostics();
        if (state() == State::starting) {
            run_session();
        }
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

void set_quiet(uint8_t mask)
{
    quiet_bursts.store(0, std::memory_order_relaxed);
    quiet_core0_late.store(0, std::memory_order_relaxed);
    quiet_longest_hold_us.store(0, std::memory_order_relaxed);
    quiet_mask.store(mask & (quiet_defer | quiet_usb_task | quiet_core0),
                     std::memory_order_relaxed);
}

QuietStats quiet_stats()
{
    return {quiet_mask.load(std::memory_order_relaxed),
            quiet_bursts.load(std::memory_order_relaxed),
            quiet_core0_late.load(std::memory_order_relaxed),
            quiet_longest_hold_us.load(std::memory_order_relaxed)};
}

bool set_spi(int clock_hz, BurstMode mode, int drive, int cs_gpio, int spi_mode)
{
    const State now = state();
    if (clock_hz < iis3dwb::probe_clock_hz || clock_hz > iis3dwb::max_clock_hz || drive < 0 ||
        drive > 3 || (cs_gpio != 4 && cs_gpio != 5) || (spi_mode != 0 && spi_mode != 3) ||
        (now != State::idle && now != State::unavailable)) {
        return false;
    }
    requested_clock_hz.store(clock_hz, std::memory_order_relaxed);
    requested_mode.store(mode, std::memory_order_relaxed);
    requested_drive.store(drive, std::memory_order_relaxed);
    requested_cs.store(cs_gpio, std::memory_order_relaxed);
    requested_spi_mode.store(spi_mode, std::memory_order_relaxed);
    return true;
}

SpiSettings spi_settings()
{
    return {requested_clock_hz.load(std::memory_order_relaxed),
            requested_mode.load(std::memory_order_relaxed),
            requested_drive.load(std::memory_order_relaxed),
            requested_cs.load(std::memory_order_relaxed),
            requested_spi_mode.load(std::memory_order_relaxed)};
}

const char *burst_mode_name(BurstMode mode)
{
    switch (mode) {
        case BurstMode::dma:
            return "dma";
        case BurstMode::poll:
            return "poll";
        case BurstMode::nodma:
            return "nodma";
    }
    return "unknown";
}

const char *dump_point_name(DumpPoint point)
{
    static constexpr const char *NAMES[] = {"before_init",
                                            "after_init",
                                            "before_fifo_enable",
                                            "after_fifo_enable",
                                            "after_error",
                                            "after_fifo_disable",
                                            "manual",
                                            "after_reset"};
    static_assert(std::size(NAMES) == static_cast<size_t>(DumpPoint::count));
    const auto index = static_cast<size_t>(point);
    return index < std::size(NAMES) ? NAMES[index] : "unknown";
}

const char *error_class_name(ErrorClass kind)
{
    switch (kind) {
        case ErrorClass::none:
            return "none";
        case ErrorClass::spi_transport:
            return "spi_transport";
        case ErrorClass::register_config:
            return "register_config";
        case ErrorClass::sensor_reset_suspected:
            return "sensor_reset_suspected";
        case ErrorClass::fifo:
            return "fifo";
        case ErrorClass::tag_sequence:
            return "tag_sequence";
        case ErrorClass::dma:
            return "dma";
    }
    return "unknown";
}

esp_err_t request_diagnostics(DiagRequest request)
{
    const State now = state();
    if (!diag_done || now == State::initialising || now == State::starting ||
        now == State::recording) {
        return ESP_ERR_INVALID_STATE;
    }
    xSemaphoreTake(diag_done, 0);  // drop a late answer to an earlier, timed-out request
    diag_request.store(request);
    xTaskNotify(sensor_task, WAKE_CONTROL, eSetBits);
    if (xSemaphoreTake(diag_done, DIAG_TIMEOUT) == pdTRUE) {
        return diag_result;
    }
    // Withdraw the request if the capture task has not taken it, so it cannot run later.
    DiagRequest pending = request;
    if (diag_request.compare_exchange_strong(pending, DiagRequest::none)) {
        return ESP_ERR_TIMEOUT;
    }
    return xSemaphoreTake(diag_done, DIAG_TIMEOUT) == pdTRUE ? diag_result : ESP_ERR_TIMEOUT;
}

DiagnosticsView::DiagnosticsView() : lock_(diag_mutex) {}

const Diagnostics &DiagnosticsView::operator*() const
{
    return diag;
}

const Diagnostics *DiagnosticsView::operator->() const
{
    return &diag;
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
