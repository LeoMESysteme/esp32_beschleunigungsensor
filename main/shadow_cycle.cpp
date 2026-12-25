#include "shadow_cycle.hpp"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <new>

#include "cycle_bearing.hpp"
#include "device_identity.hpp"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/mcpwm_cap.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_rom_gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "processing.hpp"
#include "pulse_track.hpp"
#include "sdkconfig.h"
#include "setup_changes.hpp"
#include "soc/gpio_pins.h"
#include "soc/gpio_sig_map.h"

namespace shadow {
namespace {

const char *const TAG = "bearing";
constexpr auto PIN_SPEED = static_cast<gpio_num_t>(CONFIG_XYZ_SPEED_GPIO);
constexpr uint32_t STACK_BYTES = 7168;  // 5.3 KB used on the board
constexpr UBaseType_t PRIORITY = 1;     // below every other task, above idle
constexpr BaseType_t CORE = 1;          // beside the capture task, which preempts it
constexpr double STANDARD_GRAVITY = 9.80665;
const char *const STARTING = "starting";

// Sensor samples of preroll and window, plus one block for the phase of the resampler.
constexpr cycle::Config CYCLE{};
constexpr size_t WINDOW_BLOCKS =
    ((CYCLE.preroll_outputs + CYCLE.window_samples) * processing::decim / processing::interp +
     capture::samples_per_block - 1) /
        capture::samples_per_block +
    1;
constexpr size_t MAX_PULSES = 17'408;  // 1,500 per second, also with a sensor 5 % slow
// More edges than this in 10 ms are noise, not a speed sensor.
constexpr int64_t EDGE_SLOT_US = 10'000;
constexpr uint32_t MAX_SLOT_EDGES = 64;
// Left for Wi-Fi and lwIP. Three axes and the capture ring of 768 KiB fit together with it.
constexpr size_t PSRAM_RESERVE = 128 * 1024;
constexpr size_t PROCESSOR_BYTES = 620 * 1024;  // 600 KB measured

template <typename T>
struct CapsDelete {
    void operator()(T *memory) const
    {
        std::destroy_at(memory);
        heap_caps_free(memory);
    }
};
template <typename T>
struct CapsDelete<T[]> {
    void operator()(T *memory) const
    {
        heap_caps_free(memory);
    }
};
template <typename T>
using PsramArray = std::unique_ptr<T[], CapsDelete<T[]>>;

template <typename T>
PsramArray<T> psram_array(size_t count)
{
    return PsramArray<T>(static_cast<T *>(heap_caps_malloc(count * sizeof(T), MALLOC_CAP_SPIRAM)));
}

// Everything that exists only while the diagnosis is on.
struct Buffers {
    PsramArray<capture::Block> blocks;
    // Pulse times: timer ticks since boot while collecting, then seconds in the same memory.
    PsramArray<int64_t> ticks;
    std::array<PsramArray<float>, 3> samples;  // one axis in g, also the envelope buffer
    PsramArray<float> fft;
    PsramArray<float> table;
    std::unique_ptr<cycle::Processor, CapsDelete<cycle::Processor>> processor;
};

// Who may touch the window: the task sets `armed`, the capture task goes on to `collecting` and
// `complete`, the task computes and leaves `idle`.
enum class Window : uint32_t { idle, armed, collecting, complete };
std::atomic<Window> window{Window::idle};
std::atomic<bool> feeding{false};  // the capture task is inside feed()
std::atomic<uint32_t> session{0};  // counts the captures, a result belongs to one of them

// Written by the capture task between armed and complete, read by the task afterwards.
struct Collected {
    size_t blocks = 0;
    uint32_t session = 0;
    uint32_t config_id = 0;
    uint64_t first_sample = 0;
    int64_t last_read_us = 0;
    float m_s2_per_count = 0.0f;
    uint32_t longest_copy_us = 0;
    pulse_track::RateFit fit{};
} collected;
capture::Block *block_buffer;

// Pulse capture. The interrupt appends while a window is open.
int64_t *tick_buffer;
std::atomic<uint32_t> tick_count{0};
std::atomic<bool> ticks_open{false};
uint32_t last_tick;
int64_t last_tick64;
int64_t last_edge_us = -1;
uint32_t ticks_per_us = 80;
mcpwm_cap_timer_handle_t cap_timer;
mcpwm_cap_channel_handle_t cap_channel;
bool cap_running;
int64_t slot_start_us;
uint32_t slot_edges;
std::atomic<bool> too_many_edges{false};

std::mutex lock;  // settings_, status_ and the switch
Settings settings_;
Status status_;
TaskHandle_t task;
const char *start_error;  // complete reply when the task gave up at its start
uint32_t cycle_number;    // since boot, also across off and on: it identifies a result
std::atomic<bool> stop_task{false};

// One result on its way to the data task.
enum class Slot : uint32_t { empty, full, busy };
std::atomic<Slot> slot{Slot::empty};
std::atomic<uint32_t> unsent{0};
uint32_t outgoing_session;
EXT_RAM_BSS_ATTR cycle::Result outgoing;
EXT_RAM_BSS_ATTR cycle::Result working;

// Connects the capture unit to the pin or to a constant level. Without the pin there is no edge
// and no interrupt, whatever happens outside. The driver gives the only channel index 0.
void connect_pin(bool on)
{
    esp_rom_gpio_connect_in_signal(
        on ? static_cast<uint32_t>(PIN_SPEED) : static_cast<uint32_t>(GPIO_MATRIX_CONST_ZERO_INPUT),
        PWM0_CAP0_IN_IDX, false);
}

bool on_edge(mcpwm_cap_channel_handle_t, const mcpwm_capture_event_data_t *event, void *)
{
    const int64_t now = esp_timer_get_time();
    // The hardware time stamp has 32 bits, 53 s at 80 MHz. After a longer pause the time of the
    // interrupt gives the new start; both clocks come from the same crystal.
    if (last_edge_us < 0 || now - last_edge_us > 40'000'000) {
        last_tick64 = now * ticks_per_us;
    } else {
        last_tick64 += static_cast<uint32_t>(event->cap_value - last_tick);
    }
    last_tick = event->cap_value;
    last_edge_us = now;
    // Noise or a wrong signal must not keep the capture task from reading the FIFO.
    if (now - slot_start_us >= EDGE_SLOT_US) {
        slot_start_us = now;
        slot_edges = 0;
    }
    if (++slot_edges > MAX_SLOT_EDGES) {
        connect_pin(false);
        too_many_edges.store(true);
    }
    if (ticks_open.load(std::memory_order_acquire)) {
        const uint32_t count = tick_count.load(std::memory_order_relaxed);
        if (count < MAX_PULSES) {
            tick_buffer[count] = last_tick64;
            tick_count.store(count + 1, std::memory_order_release);
        } else {
            connect_pin(false);
            too_many_edges.store(true);
        }
    }
    return false;
}

void stop_capture()
{
    if (cap_channel != nullptr) {
        if (cap_running) {
            mcpwm_capture_channel_disable(cap_channel);
        }
        mcpwm_del_capture_channel(cap_channel);
    }
    if (cap_timer != nullptr) {
        mcpwm_capture_timer_stop(cap_timer);
        mcpwm_capture_timer_disable(cap_timer);
        mcpwm_del_capture_timer(cap_timer);
    }
    cap_channel = nullptr;
    cap_timer = nullptr;
    cap_running = false;
}

esp_err_t start_capture(bool falling)
{
    mcpwm_capture_timer_config_t timer{};
    timer.group_id = 0;
    timer.clk_src = MCPWM_CAPTURE_CLK_SRC_DEFAULT;
    ESP_RETURN_ON_ERROR(mcpwm_new_capture_timer(&timer, &cap_timer), TAG, "capture timer");
    uint32_t resolution = 0;
    ESP_RETURN_ON_ERROR(mcpwm_capture_timer_get_resolution(cap_timer, &resolution), TAG,
                        "capture resolution");
    ESP_RETURN_ON_FALSE(resolution >= 1'000'000 && resolution % 1'000'000 == 0,
                        ESP_ERR_NOT_SUPPORTED, TAG, "capture clock %u Hz",
                        static_cast<unsigned>(resolution));
    ticks_per_us = resolution / 1'000'000;
    mcpwm_capture_channel_config_t channel{};
    channel.gpio_num = PIN_SPEED;
    channel.prescale = 1;
    channel.flags.pos_edge = !falling;
    channel.flags.neg_edge = falling;
    ESP_RETURN_ON_ERROR(mcpwm_new_capture_channel(cap_timer, &channel, &cap_channel), TAG,
                        "capture channel");
    const mcpwm_capture_event_callbacks_t callbacks{.on_cap = on_edge};
    ESP_RETURN_ON_ERROR(
        mcpwm_capture_channel_register_event_callbacks(cap_channel, &callbacks, nullptr), TAG,
        "capture callback");
    last_edge_us = -1;
    ESP_RETURN_ON_ERROR(mcpwm_capture_channel_enable(cap_channel), TAG, "capture enable");
    cap_running = true;
    ESP_RETURN_ON_ERROR(mcpwm_capture_timer_enable(cap_timer), TAG, "capture timer enable");
    // An open input would pick up noise. The pull-up also suits a sensor with open collector.
    ESP_RETURN_ON_ERROR(gpio_pullup_en(PIN_SPEED), TAG, "pull-up");
    connect_pin(false);  // until a window opens
    return mcpwm_capture_timer_start(cap_timer);
}

// True when nothing drives the pin: it follows the weak internal resistors both ways.
bool pin_is_free()
{
    gpio_config_t config{};
    config.pin_bit_mask = 1ULL << PIN_SPEED;
    config.mode = GPIO_MODE_INPUT;
    config.pull_up_en = GPIO_PULLUP_ENABLE;
    if (gpio_config(&config) != ESP_OK) {
        return false;
    }
    esp_rom_delay_us(200);
    bool free = gpio_get_level(PIN_SPEED) == 1;
    config.pull_up_en = GPIO_PULLUP_DISABLE;
    config.pull_down_en = GPIO_PULLDOWN_ENABLE;
    gpio_config(&config);
    esp_rom_delay_us(200);
    free = free && gpio_get_level(PIN_SPEED) == 0;
    gpio_pulldown_dis(PIN_SPEED);
    return free;
}

void stop_test_pulses()
{
    ledc_stop(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 0);
    gpio_reset_pin(PIN_SPEED);
}

// The pin drives itself: the generator writes it and the capture reads it back.
esp_err_t start_test_pulses(uint32_t hz)
{
    // The divider has steps of 1/256 and ends at 1023. The largest one that fits gives the
    // frequency best, within 0.001 % instead of 0.08 % at 1500 Hz.
    constexpr uint32_t XTAL_HZ = 40'000'000;
    uint32_t bits = 1;
    while (XTAL_HZ / (hz << bits) >= 1000) {
        ++bits;
    }
    ledc_timer_config_t timer{};
    timer.speed_mode = LEDC_LOW_SPEED_MODE;
    timer.duty_resolution = static_cast<ledc_timer_bit_t>(bits);
    timer.timer_num = LEDC_TIMER_0;
    timer.freq_hz = hz;
    timer.clk_cfg = LEDC_USE_XTAL_CLK;
    ESP_RETURN_ON_ERROR(ledc_timer_config(&timer), TAG, "test pulse timer");
    ledc_channel_config_t channel{};
    channel.gpio_num = PIN_SPEED;
    channel.speed_mode = LEDC_LOW_SPEED_MODE;
    channel.channel = LEDC_CHANNEL_0;
    channel.timer_sel = LEDC_TIMER_0;
    channel.duty = 1U << (bits - 1);
    ESP_RETURN_ON_ERROR(ledc_channel_config(&channel), TAG, "test pulse channel");
    ESP_RETURN_ON_ERROR(gpio_set_drive_capability(PIN_SPEED, GPIO_DRIVE_CAP_0), TAG, "drive");
    return gpio_input_enable(PIN_SPEED);
}

size_t axis_count(uint8_t mask)
{
    return (mask & 1U) + ((mask >> 1) & 1U) + ((mask >> 2) & 1U);
}

size_t bytes_needed(uint8_t axes)
{
    return WINDOW_BLOCKS * sizeof(capture::Block) + MAX_PULSES * sizeof(int64_t) +
           axis_count(axes) * CYCLE.window_samples * sizeof(float) +
           (bearing::Work::kFftFloats + bearing::Work::kTableFloats) * sizeof(float) +
           PROCESSOR_BYTES;
}

// Free memory in pieces does not help a buffer that needs one block.
bool psram_has(size_t total, size_t largest)
{
    constexpr uint32_t CAPS = MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT;
    return heap_caps_get_free_size(CAPS) >= total + PSRAM_RESERVE &&
           heap_caps_get_largest_free_block(CAPS) >= largest;
}

bool allocate(Buffers &buffers, uint8_t axes)
{
    constexpr size_t PROCESSOR_VECTOR = largest_processor_vector(CYCLE);
    constexpr size_t LARGEST = std::max<size_t>(
        {WINDOW_BLOCKS * sizeof(capture::Block), MAX_PULSES * sizeof(int64_t),
         CYCLE.window_samples * sizeof(float), bearing::Work::kFftFloats * sizeof(float),
         bearing::Work::kTableFloats * sizeof(float), PROCESSOR_VECTOR});
    if (!psram_has(bytes_needed(axes), LARGEST)) {
        return false;
    }
    buffers.blocks = psram_array<capture::Block>(WINDOW_BLOCKS);
    buffers.ticks = psram_array<int64_t>(MAX_PULSES);
    buffers.fft = psram_array<float>(bearing::Work::kFftFloats);
    buffers.table = psram_array<float>(bearing::Work::kTableFloats);
    bool ok = buffers.blocks && buffers.ticks && buffers.fft && buffers.table;
    for (size_t axis = 0; axis < buffers.samples.size(); ++axis) {
        if ((axes >> axis & 1U) != 0) {
            buffers.samples[axis] = psram_array<float>(CYCLE.window_samples);
            ok = ok && buffers.samples[axis];
        }
    }
    // The vectors of the processor abort without memory, so look first.
    if (!ok || !psram_has(PROCESSOR_BYTES, PROCESSOR_VECTOR)) {
        return false;
    }
    // Its large vectors go to PSRAM. The object itself holds the filter history and the FFT
    // block, which are read all the time, and the SIMD filter needs it aligned.
    static_assert(sizeof(cycle::Processor) < 34 * 1024);
    void *memory = heap_caps_aligned_alloc(alignof(cycle::Processor), sizeof(cycle::Processor),
                                           MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (memory == nullptr) {
        return false;
    }
    buffers.processor.reset(new (memory) cycle::Processor(CYCLE));
    bearing::fill_table({buffers.table.get(), bearing::Work::kTableFloats});
    return true;
}

uint32_t hex32(const char *text)
{
    uint32_t value = 0;
    for (size_t i = 0; i < 8; ++i) {
        const char ch = text[i];
        value = value << 4 | static_cast<uint32_t>(ch <= '9' ? ch - '0' : ch - 'a' + 10);
    }
    return value;
}

uint32_t elapsed_ms(int64_t since)
{
    return static_cast<uint32_t>((esp_timer_get_time() - since + 500) / 1000);
}

// "1.2.3" or "v1.2.3-4-gabcdef" as in the cycle result, 0 for a version without numbers.
uint32_t version_number(const char *text)
{
    unsigned major = 0, minor = 0, patch = 0;
    if (std::sscanf(text + (*text == 'v' ? 1 : 0), "%3u.%3u.%3u", &major, &minor, &patch) != 3) {
        return 0;
    }
    return major << 16 | (minor & 0xFF) << 8 | (patch & 0xFF);
}

// The window is complete and belongs to the task. Ends early when the diagnosis is switched off.
void compute(Buffers &buffers, const Settings &settings, uint8_t axes)
{
    Status next;
    {
        const std::lock_guard guard(lock);
        next = status_;
    }
    const uint32_t pulse_count = tick_count.load(std::memory_order_acquire);
    cycle::Result &result = working;
    result = {};

    // Features, bands and the 10 kHz samples of the chosen axes.
    int64_t start = esp_timer_get_time();
    cycle::Processor &processor = *buffers.processor;
    std::array<float *, 3> keep{};
    for (size_t axis = 0; axis < keep.size(); ++axis) {
        keep[axis] = (axes >> axis & 1U) != 0 ? buffers.samples[axis].get() : nullptr;
    }
    processor.keep_samples(keep, static_cast<float>(1.0 / STANDARD_GRAVITY));
    processor.begin(collected.m_s2_per_count, collected.first_sample);
    for (size_t i = 0; i < WINDOW_BLOCKS && !processor.complete(); ++i) {
        processor.feed_bytes(buffers.blocks[i].data(), capture::samples_per_block);
        if (i % 64 == 63) {
            vTaskDelay(1);  // the idle task has to run too
            if (stop_task.load()) {
                return;
            }
        }
    }
    processor.finish(result);
    next.cycle_ms = elapsed_ms(start);

    // Pulses on the clock of the signal.
    static_assert(sizeof(double) == sizeof(int64_t));
    auto *const times = reinterpret_cast<double *>(buffers.ticks.get());
    for (uint32_t i = 0; i < pulse_count; ++i) {
        int64_t ticks;
        std::memcpy(&ticks, &buffers.ticks[i], sizeof(ticks));
        const double time = static_cast<double>(ticks) / ticks_per_us;
        std::memcpy(times + i, &time, sizeof(time));
    }
    // An incomplete pulse train is no speed at all.
    const bool noise = too_many_edges.load();
    const size_t kept = pulse_track::to_window(
        {times, noise ? 0 : pulse_count}, collected.fit, collected.first_sample,
        processor.window_first_index(), CYCLE.window_samples);
    const std::span<const double> pulses(times, kept);
    const double rate = collected.fit.sensor_rate_hz();
    bearing::Config config = settings.bearing;
    config.min_rpm = pulse_track::nominal_rpm(config.min_rpm, rate);
    config.max_rpm = pulse_track::nominal_rpm(config.max_rpm, rate);

    cycle::BearingSection section = cycle::make_bearing(settings.bearing);
    double speed = 0.0;
    bool repaired = false;
    next.analysis_ms = {};
    for (size_t axis = 0; axis < keep.size(); ++axis) {
        if (keep[axis] == nullptr) {
            continue;
        }
        vTaskDelay(1);
        if (stop_task.load()) {
            return;
        }
        start = esp_timer_get_time();
        const std::span<float> samples(keep[axis], CYCLE.window_samples);
        const bearing::Work work{samples,
                                 {buffers.fft.get(), bearing::Work::kFftFloats},
                                 {buffers.table.get(), bearing::Work::kTableFloats}};
        const bearing::Result diagnosis = bearing::diagnose(processor.signal_report(axis).problems,
                                                            samples, pulses, config, work);
        next.analysis_ms[axis] = elapsed_ms(start);
        cycle::add_axis(section, static_cast<uint8_t>(axis), diagnosis);
        if (diagnosis.state != bearing::State::kInvalid) {
            speed = diagnosis.speed_rpm;
            repaired = diagnosis.repaired > 0;
        }
    }
    next.vote.add(section);

    result.kind = cycle::Kind::shadow;
    result.node_id = hex32(device::identity().id.data() + 8);  // "esp-", then twelve hex digits
    result.boot_id = hex32(device::identity().boot_id.data());
    result.firmware_version = version_number(device::identity().firmware);
    result.cycle_number = ++cycle_number;
    result.config_id = collected.config_id;
    result.done_us = static_cast<uint64_t>(collected.last_read_us);
    constexpr int64_t WINDOW_US = int64_t{CYCLE.window_samples} * 100;  // 10 kHz samples
    result.utc_s = static_cast<uint32_t>((collected.last_read_us - WINDOW_US) / 1'000'000);
    // 0.061 mg per count at 2 g
    result.range_g = static_cast<uint8_t>(
        std::lround(collected.m_s2_per_count / (0.061e-3 * STANDARD_GRAVITY) * 2.0));
    result.sensor_rate_hz = static_cast<float>(rate);
    result.flags |= cycle::flag::rate_measured;
    if (speed > 0.0) {
        result.speed_rpm = static_cast<float>(pulse_track::true_rpm(speed, rate));
        // Generated pulses are no speed of a machine.
        result.flags |= settings.test_rpm != 0 ? cycle::flag::speed_test : cycle::flag::speed_valid;
        if (!repaired) {
            result.speed_variation_pct =
                pulse_track::speed_variation_pct(pulses, settings.bearing.pulses_per_rev);
        }
    }
    result.verdict = bearing_vote::verdict(next.vote, section, settings.test_rpm != 0);
    result.bearing_count = 1;
    result.bearings[0] = section;

    // A changed bearing makes this window useless. Locked until the result waits, so that
    // command() finds and drops it.
    std::unique_lock publishing(lock);
    if (settings_.bearing_number != settings.bearing_number) {
        return;
    }
    Slot expected = Slot::empty;
    if (!slot.compare_exchange_strong(expected, Slot::busy)) {
        unsent.fetch_add(1);
        expected = Slot::full;
        // The data task holds it right now: this result is lost, the next one comes.
        if (!slot.compare_exchange_strong(expected, Slot::busy)) {
            expected = Slot::busy;
        }
    }
    if (expected != Slot::busy) {
        outgoing = result;
        outgoing_session = collected.session;
        slot.store(Slot::full, std::memory_order_release);
    }

    publishing.unlock();

    ++next.cycles;
    next.has_result = true;
    next.speed_rpm = result.speed_rpm;
    next.speed_variation_pct = result.speed_variation_pct;
    next.sensor_rate_hz = result.sensor_rate_hz;
    next.pulses = static_cast<uint32_t>(kept);
    next.too_many_pulses = noise;
    next.section = section;
    next.copy_us = collected.longest_copy_us;
    next.stack_free = uxTaskGetStackHighWaterMark(nullptr);
    const std::lock_guard guard(lock);
    // A changed bearing makes the old findings useless, also those of this window.
    if (settings_.bearing_number == settings.bearing_number) {
        next.settings = status_.settings;
        next.phase = status_.phase;
        next.aborted = status_.aborted;
        status_ = next;
    }
}

void set_phase(const char *phase)
{
    const std::lock_guard guard(lock);
    status_.phase = phase;
}

// Takes the window back from the capture task, whatever it is doing.
void close_window()
{
    ticks_open.store(false);
    window.store(Window::idle);
    connect_pin(false);
    while (feeding.load()) {
        vTaskDelay(1);
    }
}

void collect_and_compute(Buffers &buffers, uint8_t axes)
{
    int64_t window_start = 0;  // 0: measure at once
    while (!stop_task.load()) {
        if (capture::state() != capture::State::recording) {
            set_phase("waiting for a capture");
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        Settings settings;
        {
            const std::lock_guard guard(lock);
            settings = settings_;
        }
        // From the present setting, so that a shorter interval works at once.
        if (window_start != 0 &&
            esp_timer_get_time() - window_start < int64_t{settings.interval_s} * 1'000'000) {
            set_phase("waiting for the interval");
            vTaskDelay(pdMS_TO_TICKS(50));
            continue;
        }
        set_phase("collecting");
        window_start = esp_timer_get_time();
        tick_count.store(0);
        too_many_edges.store(false);
        connect_pin(true);
        vTaskDelay(1);  // connecting can look like an edge
        ticks_open.store(true);
        window.store(Window::armed);
        bool aborted = false;
        while (window.load() != Window::complete && !aborted) {
            vTaskDelay(pdMS_TO_TICKS(10));
            // The capture task takes a window back when a new capture begins.
            aborted = stop_task.load() || window.load() == Window::idle ||
                      capture::state() != capture::State::recording;
        }
        // A window that was completed at the last moment still counts.
        const bool complete = window.load() == Window::complete && !stop_task.load();
        close_window();
        if (complete) {
            set_phase("computing");
            compute(buffers, settings, axes);
        } else if (!stop_task.load()) {
            const std::lock_guard guard(lock);
            ++status_.aborted;
            window_start = 0;
        }
    }
}

void run(void *)
{
    Settings settings;
    {
        const std::lock_guard guard(lock);
        settings = settings_;
    }
    const char *problem = nullptr;
    {
        Buffers buffers;
        const size_t before = heap_caps_get_free_size(MALLOC_CAP_SPIRAM);
        const uint32_t test_hz = settings.test_rpm != 0 ? test_pulse_hz(settings) : 0;
        if (!allocate(buffers, settings.axes)) {
            problem = "error off: not enough free memory, choose fewer axes";
        } else if (test_hz != 0 && !pin_is_free()) {
            problem = "error off: test refused, something drives the speed pin";
        } else {
            block_buffer = buffers.blocks.get();
            tick_buffer = buffers.ticks.get();
            esp_err_t error = start_capture(settings.falling_edge);
            if (error == ESP_OK && test_hz != 0) {
                error = start_test_pulses(test_hz);
            }
            if (error != ESP_OK) {
                ESP_LOGE(TAG, "pulse capture failed: %s", esp_err_to_name(error));
                problem = "error off: pulse capture failed";
            }
        }
        if (problem == nullptr) {
            {
                const std::lock_guard guard(lock);
                status_.psram_kb = static_cast<uint32_t>(
                    (before - heap_caps_get_free_size(MALLOC_CAP_SPIRAM)) / 1024);
            }
            collect_and_compute(buffers, settings.axes);
        }
        stop_capture();
        if (test_hz != 0) {
            stop_test_pulses();
        }
    }
    {
        // All in one step and after the memory is back: the next task may start at once.
        const std::lock_guard guard(lock);
        start_error = problem;
        status_.phase = problem != nullptr ? problem + std::strlen("error ") : "off";
        status_.psram_kb = 0;
        settings_.enabled = false;
        status_.settings.enabled = false;
        task = nullptr;
    }
    vTaskDelete(nullptr);
}

// The switch and the settings that shape the buffers or the pins need a new task.
bool needs_restart(const Settings &a, const Settings &b)
{
    return a.enabled != b.enabled || a.axes != b.axes || a.falling_edge != b.falling_edge ||
           a.test_rpm != b.test_rpm ||
           (a.test_rpm != 0 && a.bearing.pulses_per_rev != b.bearing.pulses_per_rev);
}

// Waits until the task has given everything back. A running computation ends first.
bool stop()
{
    stop_task.store(true);
    for (int i = 0; i < 1500; ++i) {
        {
            const std::lock_guard guard(lock);
            if (task == nullptr) {
                return true;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    return false;
}

}  // namespace

void feed(const capture::Block &block, int64_t read_us, uint64_t first_sample)
{
    // Announce first, look afterwards: close_window() does it the other way round.
    feeding.store(true);
    Window now = window.load();
    if (now == Window::armed) {
        collected.blocks = 0;
        collected.session = session.load();
        collected.config_id = setup::active_revision();
        collected.first_sample = first_sample;
        collected.m_s2_per_count = processing::m_s2_per_count();
        collected.longest_copy_us = 0;
        collected.fit.begin(read_us);
        // Fails when the task has just taken the window back.
        now = window.compare_exchange_strong(now, Window::collecting) ? Window::collecting : now;
    }
    if (now == Window::collecting) {
        const int64_t start = esp_timer_get_time();
        block_buffer[collected.blocks] = block;
        collected.fit.add(read_us);
        collected.last_read_us = read_us;
        ++collected.blocks;
        collected.longest_copy_us = std::max(collected.longest_copy_us,
                                             static_cast<uint32_t>(esp_timer_get_time() - start));
        if (collected.blocks == WINDOW_BLOCKS) {
            ticks_open.store(false, std::memory_order_release);
            window.compare_exchange_strong(now, Window::complete);
        }
    }
    feeding.store(false);
}

void capture_boundary()
{
    // Same task as feed(). No window mixes two captures, and take() drops an older result.
    session.fetch_add(1);
    Window now = Window::collecting;
    window.compare_exchange_strong(now, Window::idle);
}

const char *command(std::string_view arguments)
{
    Settings next;
    Settings old;
    {
        const std::lock_guard guard(lock);
        old = next = settings_;
    }
    if (const char *error = parse(arguments, next)) {
        return error;
    }
    const bool restart = needs_restart(old, next);
    if (restart && !stop()) {
        return "error the diagnosis is still switching off, try again";
    }
    std::unique_lock guard(lock);
    settings_ = next;
    status_.settings = next;
    if (old.bearing_number != next.bearing_number) {
        discard();  // a waiting result of the old bearing
    }
    if (old.bearing_number != next.bearing_number || (next.enabled && !old.enabled)) {
        const Settings settings = status_.settings;
        const char *phase = status_.phase;
        const uint32_t psram = status_.psram_kb;
        status_ = {};
        status_.settings = settings;
        status_.phase = phase;
        status_.psram_kb = psram;
        unsent.store(0);
    }
    if (restart && next.enabled) {
        stop_task.store(false);
        if (xTaskCreatePinnedToCore(run, "bearing", STACK_BYTES, nullptr, PRIORITY, &task, CORE) !=
            pdPASS) {
            task = nullptr;
            settings_.enabled = false;
            status_.settings.enabled = false;
            return "error not enough internal memory for the task";
        }
        status_.phase = STARTING;
        // The task finds out within milliseconds whether memory and pin are there.
        for (int i = 0; i < 300 && status_.phase == STARTING; ++i) {
            guard.unlock();
            vTaskDelay(pdMS_TO_TICKS(10));
            guard.lock();
        }
        if (!settings_.enabled && start_error != nullptr) {
            return start_error;
        }
    }
    return next.enabled ? "ok bearing diagnosis on until the next restart, it changes no trigger"
                        : "ok set, bearing diagnosis off";
}

Status status()
{
    const std::lock_guard guard(lock);
    Status copy = status_;
    copy.unsent = unsent.load();
    return copy;
}

cycle::Result *take()
{
    Slot expected = Slot::full;
    if (!slot.compare_exchange_strong(expected, Slot::busy)) {
        return nullptr;
    }
    if (outgoing_session != session.load()) {
        // Its sample index and sequence belong to a capture that is over.
        unsent.fetch_add(1);
        release();
        return nullptr;
    }
    return &outgoing;
}

void discard()
{
    if (take() != nullptr) {
        unsent.fetch_add(1);
        release();
    }
}

void release()
{
    slot.store(Slot::empty, std::memory_order_release);
}

}  // namespace shadow
