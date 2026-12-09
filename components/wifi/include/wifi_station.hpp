#pragma once

#include <array>
#include <string_view>

#include "esp_err.h"

namespace wifi_station {

enum class State { disabled, connecting, connected, error };

struct Status {
    State state = State::disabled;
    std::array<char, 19> hostname{};
    std::array<char, 16> ipv4{};
    int rssi_dbm = 0;
};

// Called with true once the station has an IPv4 address, false when it loses it.
// The callback runs on the system event task and must not block.
using LinkCallback = void (*)(bool ready);

esp_err_t init(LinkCallback callback);
esp_err_t set_credentials(std::string_view ssid, std::string_view password);
esp_err_t forget();
Status status();

}  // namespace wifi_station
