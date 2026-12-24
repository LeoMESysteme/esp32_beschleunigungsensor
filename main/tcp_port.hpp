#pragma once

#include <cstdint>

namespace transport {

class Port;

namespace tcp {

inline constexpr uint16_t port_number = 5001;

// The data task owns the sockets. Only link_changed runs on the network event task.
Port &port();
void poll(bool selected);
void link_changed(bool ready);

// Counters since boot for the shell. The longest wait belongs to the last client.
struct Statistics {
    uint32_t clients;          // accepted connections
    uint32_t send_timeouts;    // connections closed because a frame was stuck
    uint32_t longest_wait_ms;  // longest time from the first try to the last byte of a frame
};
Statistics statistics();

}  // namespace tcp
}  // namespace transport
