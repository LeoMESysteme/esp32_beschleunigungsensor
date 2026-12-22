#include "device_identity.hpp"

#include <cinttypes>
#include <cstdio>

#include "esp_app_desc.h"
#include "esp_mac.h"
#include "esp_random.h"
#include "esp_timer.h"

namespace device {
namespace {

Identity read_identity()
{
    Identity result{};
    uint8_t mac[8]{};
    if (esp_efuse_mac_get_default(mac) == ESP_OK) {
        std::snprintf(result.id.data(), result.id.size(), "esp-%02x%02x%02x%02x%02x%02x", mac[0],
                      mac[1], mac[2], mac[3], mac[4], mac[5]);
    }
    std::snprintf(result.boot_id.data(), result.boot_id.size(), "%08" PRIx32, esp_random());
    const esp_app_desc_t *app = esp_app_get_description();
    result.firmware = app->version;
    result.idf = app->idf_ver;
    return result;
}

}  // namespace

const Identity &identity()
{
    static const Identity value = read_identity();
    return value;
}

uint64_t uptime_us()
{
    return static_cast<uint64_t>(esp_timer_get_time());
}

}  // namespace device
