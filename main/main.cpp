#include "data_stream.hpp"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "node_store.hpp"
#include "shell.hpp"
#include "tcp_port.hpp"
#include "usb_cdc.hpp"
#include "wifi_station.hpp"
#include "xyz_capture.hpp"

extern "C" void app_main()
{
    // Without NVS the node runs on its defaults, saves nothing and reports why. It never erases
    // NVS on its own.
    const esp_err_t store = node_store::init();
    if (store != ESP_OK) {
        ESP_LOGE("main", "settings store unavailable: %s", esp_err_to_name(store));
    }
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
    // Saved settings apply once the sensor is set up. Until apply_saved() has finished, every
    // change is refused as busy and the data port starts no capture (setup::ready()). The store
    // task starts afterwards, so it never saves before the restore.
    for (int i = 0; i < 100 && capture::state() == capture::State::initialising; ++i) {
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    node_store::apply_saved();
    ESP_ERROR_CHECK(
        xTaskCreatePinnedToCore(node_store::run, "store", 4096, nullptr, 2, nullptr, 0) == pdPASS
            ? ESP_OK
            : ESP_ERR_NO_MEM);
}
