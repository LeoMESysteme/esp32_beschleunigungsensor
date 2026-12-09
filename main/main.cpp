#include "data_stream.hpp"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "shell.hpp"
#include "tcp_port.hpp"
#include "usb_cdc.hpp"
#include "wifi_station.hpp"
#include "xyz_capture.hpp"

extern "C" void app_main()
{
    ESP_ERROR_CHECK(usb_cdc::init());
    const esp_err_t wifi = wifi_station::init(transport::tcp::link_changed);
    if (wifi != ESP_OK) {
        ESP_LOGE("app", "Wi-Fi setup failed: %s", esp_err_to_name(wifi));
    }
    // Both tasks start with their USB CDC interface. The data task can switch to TCP.
    const BaseType_t capture_task =
        xTaskCreatePinnedToCore(capture::run, "capture", 4096, nullptr, 8, nullptr, 1);
    const BaseType_t data_task = xTaskCreatePinnedToCore(data_stream::run, "data_stream", 4096,
                                                         &usb_cdc::data_port(), 4, nullptr, 0);
    const BaseType_t shell_task =
        xTaskCreatePinnedToCore(shell::run, "shell", 4096, &usb_cdc::shell_port(), 3, nullptr, 0);
    ESP_ERROR_CHECK(capture_task == pdPASS && data_task == pdPASS && shell_task == pdPASS
                        ? ESP_OK
                        : ESP_ERR_NO_MEM);
}
