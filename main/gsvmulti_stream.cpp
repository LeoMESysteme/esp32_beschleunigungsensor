#include "gsvmulti_stream.hpp"

#include <atomic>

#include "esp_timer.h"
#include "tinyusb_cdc_acm.h"
#include "tusb.h"
#include "xyz_capture.hpp"

namespace gsvmulti {
namespace {

constexpr auto PORT = TINYUSB_CDC_ACM_0;
constexpr uint64_t TICK_US = 100'000;

std::atomic<bool> streaming{false};
std::atomic<uint32_t> missed{0};
bool stopping;
uint64_t next_tick_us;
uint64_t last_sample_us;
Line pending;
size_t sent = pending.size();

bool send_line()
{
    const size_t count = tinyusb_cdcacm_write_queue(
        PORT, reinterpret_cast<const uint8_t *>(pending.data() + sent), pending.size() - sent);
    sent += count;
    tinyusb_cdcacm_write_flush(PORT, 0);
    return count != 0;
}

void queue_latest_sample(uint64_t now)
{
    // Advance on the original schedule. Missed intervals never generate catch-up lines.
    const uint64_t elapsed = (now - next_tick_us) / TICK_US + 1;
    next_tick_us += elapsed * TICK_US;
    missed.fetch_add(elapsed - 1, std::memory_order_relaxed);

    const capture::Snapshot sample = capture::snapshot();
    if (sent != pending.size() || !sample.has_sample || sample.latest_block_us == last_sample_us ||
        (now > sample.latest_block_us && now - sample.latest_block_us > TICK_US)) {
        missed.fetch_add(1, std::memory_order_relaxed);
        return;
    }
    pending = format(sample.xyz);
    sent = 0;
    last_sample_us = sample.latest_block_us;
}

}  // namespace

bool active()
{
    return streaming.load(std::memory_order_relaxed);
}

uint32_t missed_ticks()
{
    return missed.load(std::memory_order_relaxed);
}

const char *start()
{
    if (active()) {
        return "busy stream active";
    }
    if (!tud_cdc_n_connected(PORT)) {
        return "error data port closed";
    }
    if (!capture::start()) {
        return "error sensor unavailable or not ready";
    }
    stopping = false;
    next_tick_us = esp_timer_get_time() + TICK_US;
    last_sample_us = 0;
    sent = pending.size();
    missed.store(0, std::memory_order_relaxed);
    streaming.store(true, std::memory_order_relaxed);
    return "ok stream on";
}

const char *stop()
{
    if (active() && !stopping) {
        capture::stop();
        stopping = true;
        if (sent == 0) {
            sent = pending.size();
        }
    }
    return "ok stream off";
}

bool service()
{
    if (!active()) {
        return false;
    }
    const bool connected = tud_cdc_n_connected(PORT);
    if (!connected) {
        stop();
        sent = pending.size();
        tud_cdc_n_write_clear(PORT);
    }
    // The full-rate acquisition publishes the latest sample separately. Free raw blocks
    // promptly, since this mode exports only snapshots.
    while (capture::front()) {
        capture::pop();
    }

    if (capture::state() == capture::State::finished) {
        if (sent == 0) {
            sent = pending.size();
        }
        if (sent == pending.size()) {
            capture::release_session();
            streaming.store(false, std::memory_order_relaxed);
            return false;
        }
    } else if (!stopping) {
        const uint64_t now = esp_timer_get_time();
        if (now >= next_tick_us) {
            queue_latest_sample(now);
        }
    }

    return sent != pending.size() && send_line();
}

}  // namespace gsvmulti
