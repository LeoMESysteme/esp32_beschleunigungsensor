#include "usb_cdc.hpp"

#include "esp_check.h"
#include "tinyusb.h"
#include "tinyusb_cdc_acm.h"
#include "tinyusb_default_config.h"
#include "tusb.h"

namespace usb_cdc {
namespace {

class CdcPort final : public transport::Port {
public:
    explicit CdcPort(tinyusb_cdcacm_itf_t interface) : interface_(interface) {}

    bool connected() override
    {
        return tud_cdc_n_connected(interface_);
    }

    size_t write(const uint8_t *data, size_t size) override
    {
        const size_t count = tinyusb_cdcacm_write_queue(interface_, data, size);
        tinyusb_cdcacm_write_flush(interface_, 0);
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
    tinyusb_cdcacm_itf_t interface_;
};

CdcPort data{TINYUSB_CDC_ACM_0};
CdcPort shell{TINYUSB_CDC_ACM_1};

}  // namespace

esp_err_t init()
{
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

}  // namespace usb_cdc
