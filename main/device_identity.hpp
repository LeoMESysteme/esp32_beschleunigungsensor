#pragma once

#include <array>
#include <cstdint>

// Who this node is and what runs on it.
namespace device {

struct Identity {
    std::array<char, 17> id;      // "esp-" and the base MAC address, stable for the module
    std::array<char, 9> boot_id;  // random, changes with every restart
    const char *firmware;         // version of the running application (git describe)
    const char *idf;
};

const Identity &identity();
uint64_t uptime_us();

}  // namespace device
