#pragma once

#include <array>
#include <cstdint>
#include <string_view>

#include "esp_err.h"

namespace wifi_station {

enum class State { disabled, connecting, connected, error };

struct Status {
    State state = State::disabled;
    std::array<char, 19> hostname{};
    std::array<char, 16> ipv4{};
    int rssi_dbm = 0;
    // Since boot. A lost link had an address before; a failed try had none.
    uint32_t links_lost = 0;
    uint32_t failed_tries = 0;
    uint32_t beacon_timeouts = 0;
    // wifi_err_reason_t, 0 = none. Apart, because the tries after a loss often fail for another
    // reason, for example "no access point found" after "beacon timeout".
    unsigned loss_reason = 0;
    unsigned try_reason = 0;
};

// Called with true once the station has an IPv4 address, false when it loses it.
// The callback runs on the system event task and must not block.
using LinkCallback = void (*)(bool ready);

esp_err_t init(LinkCallback callback);
esp_err_t set_credentials(std::string_view ssid, std::string_view password);
esp_err_t forget();
Status status();

}  // namespace wifi_station
