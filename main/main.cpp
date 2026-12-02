#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "usb_data.hpp"
#include "usb_shell.hpp"
#include "xyz_capture.hpp"

extern "C" void app_main()
{
    ESP_ERROR_CHECK(usb_data::init());
    const BaseType_t sensor =
        xTaskCreatePinnedToCore(capture::run, "capture", 4096, nullptr, 8, nullptr, 1);
    const BaseType_t usb =
        xTaskCreatePinnedToCore(usb_data::run, "usb_data", 4096, nullptr, 4, nullptr, 0);
    const BaseType_t shell =
        xTaskCreatePinnedToCore(usb_shell::run, "usb_shell", 4096, nullptr, 3, nullptr, 0);
    ESP_ERROR_CHECK(sensor == pdPASS && usb == pdPASS && shell == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
