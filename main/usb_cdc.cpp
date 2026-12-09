#include "usb_cdc.hpp"

#include <algorithm>
#include <atomic>

#include "device/usbd_pvt.h"
#include "esp_check.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tinyusb_default_config.h"
#include "tusb.h"

namespace usb_cdc {
namespace {

// IN endpoints of the two CDC interfaces in the default esp_tinyusb descriptors
// (usb_descriptors.c: EPNUM_0_CDC = 2, EPNUM_1_CDC = 4).
constexpr uint8_t DATA_EP_IN = 0x82;
constexpr uint8_t SHELL_EP_IN = 0x84;
// Without an SPI access for this long, no capture runs and the gate lets everything through.
constexpr int64_t GATE_IDLE_US = 10'000;
constexpr EventBits_t SPI_IDLE = 1;

std::atomic<bool> gate_on{false};
std::atomic<uint32_t> gate_window_us{600};
std::atomic<uint32_t> gate_budget{512};
std::atomic<bool> spi_active{false};
std::atomic<int64_t> spi_end_us{0};
std::atomic<int> writers{0};
std::atomic<uint32_t> bursts{0};
std::atomic<uint32_t> bursts_usb_busy{0};
std::atomic<uint32_t> writes_held{0};
EventGroupHandle_t spi_events;

bool in_idle(tinyusb_cdcacm_itf_t interface, uint8_t endpoint)
{
    return tud_cdc_n_write_available(interface) == CFG_TUD_CDC_TX_BUFSIZE &&
           !usbd_edpt_busy(0, endpoint);
}

// True while the gate lets a new IN transfer start.
bool window_open()
{
    if (spi_active.load()) {
        return false;
    }
    const int64_t since = esp_timer_get_time() - spi_end_us.load();
    return since < gate_window_us.load(std::memory_order_relaxed) || since > GATE_IDLE_US;
}

class CdcPort final : public transport::Port {
public:
    CdcPort(tinyusb_cdcacm_itf_t interface, uint8_t endpoint)
        : interface_(interface), endpoint_(endpoint)
    {}

    bool connected() override
    {
        return tud_cdc_n_connected(interface_);
    }

    size_t write(const uint8_t *data, size_t size) override
    {
        if (!gate_on.load(std::memory_order_relaxed)) {
            return send(data, size);
        }
        // Announce the writer before checking the gate. spi_begin() sets spi_active first and
        // note_burst() then sees either this writer or the transfer it started.
        writers.fetch_add(1);
        if (spi_active.load() && spi_events) {
            // Wait for the SPI access to end, then try once in the window that opens.
            xEventGroupWaitBits(spi_events, SPI_IDLE, pdFALSE, pdTRUE, pdMS_TO_TICKS(3));
        }
        size_t count = 0;
        if (window_open() && in_idle(interface_, endpoint_)) {
            count = send(data, std::min<size_t>(size, gate_budget.load(std::memory_order_relaxed)));
        }
        writers.fetch_sub(1);
        if (count == 0) {
            writes_held.fetch_add(1, std::memory_order_relaxed);
        }
        return count;
    }

    size_t read(uint8_t *data, size_t capacity) override
    {
        size_t length = 0;
        return tinyusb_cdcacm_read(interface_, data, capacity, &length) == ESP_OK ? length : 0;
    }

    void clear_input() override
    {
        tud_cdc_n_read_flush(interface_);
    }

    void clear_output() override
    {
        tud_cdc_n_write_clear(interface_);
    }

private:
    size_t send(const uint8_t *data, size_t size)
    {
        const size_t count = tinyusb_cdcacm_write_queue(interface_, data, size);
        tinyusb_cdcacm_write_flush(interface_, 0);
        return count;
    }

    tinyusb_cdcacm_itf_t interface_;
    uint8_t endpoint_;
};

CdcPort data{TINYUSB_CDC_ACM_0, DATA_EP_IN};
CdcPort shell{TINYUSB_CDC_ACM_1, SHELL_EP_IN};

}  // namespace

esp_err_t init()
{
    spi_events = xEventGroupCreate();
    ESP_RETURN_ON_FALSE(spi_events, ESP_ERR_NO_MEM, "usb_cdc", "create gate events");
    xEventGroupSetBits(spi_events, SPI_IDLE);
    const tinyusb_config_t usb = TINYUSB_DEFAULT_CONFIG();
    ESP_RETURN_ON_ERROR(tinyusb_driver_install(&usb), "usb_cdc", "install TinyUSB");
    tinyusb_config_cdcacm_t cdc{};
    cdc.cdc_port = TINYUSB_CDC_ACM_0;
    ESP_RETURN_ON_ERROR(tinyusb_cdcacm_init(&cdc), "usb_cdc", "initialise CDC data");
    cdc.cdc_port = TINYUSB_CDC_ACM_1;
    return tinyusb_cdcacm_init(&cdc);
}

transport::Port &data_port()
{
    return data;
}

transport::Port &shell_port()
{
    return shell;
}

void set_gate(bool on, uint32_t window_us, uint32_t budget)
{
    gate_window_us.store(window_us, std::memory_order_relaxed);
    gate_budget.store(budget, std::memory_order_relaxed);
    gate_on.store(on);
}

GateStats gate_stats()
{
    return {gate_on.load(),
            gate_window_us.load(std::memory_order_relaxed),
            gate_budget.load(std::memory_order_relaxed),
            bursts.load(std::memory_order_relaxed),
            bursts_usb_busy.load(std::memory_order_relaxed),
            writes_held.load(std::memory_order_relaxed)};
}

void reset_gate_stats()
{
    bursts.store(0, std::memory_order_relaxed);
    bursts_usb_busy.store(0, std::memory_order_relaxed);
    writes_held.store(0, std::memory_order_relaxed);
}

void spi_begin()
{
    spi_active.store(true);
    if (gate_on.load(std::memory_order_relaxed)) {
        xEventGroupClearBits(spi_events, SPI_IDLE);
    }
}

void spi_end()
{
    spi_end_us.store(esp_timer_get_time());
    spi_active.store(false);
    // Set the bit even with the gate off, so a writer never waits on a stale cleared bit.
    if (gate_on.load(std::memory_order_relaxed) ||
        (xEventGroupGetBits(spi_events) & SPI_IDLE) == 0) {
        xEventGroupSetBits(spi_events, SPI_IDLE);
    }
}

void note_burst()
{
    bursts.fetch_add(1, std::memory_order_relaxed);
    if (writers.load() != 0 || !in_idle(TINYUSB_CDC_ACM_0, DATA_EP_IN) ||
        !in_idle(TINYUSB_CDC_ACM_1, SHELL_EP_IN)) {
        bursts_usb_busy.fetch_add(1, std::memory_order_relaxed);
    }
}

}  // namespace usb_cdc
