#include "data_stream.hpp"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "shell.hpp"
#include "usb_cdc.hpp"
#include "xyz_capture.hpp"

extern "C" void app_main()
{
    // NVS holds only the diagnostic self-test result. Without it the firmware still captures.
    esp_err_t nvs = nvs_flash_init();
    if (nvs == ESP_ERR_NVS_NO_FREE_PAGES || nvs == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs = nvs_flash_erase();
        if (nvs == ESP_OK) {
            nvs = nvs_flash_init();
        }
    }
    if (nvs != ESP_OK) {
        ESP_LOGE("main", "NVS unavailable, no self-test: %s", esp_err_to_name(nvs));
    }
    ESP_ERROR_CHECK(usb_cdc::init());
    // The data stream and the shell see only a transport::Port. This is where they are bound
    // to the two USB CDC interfaces.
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
