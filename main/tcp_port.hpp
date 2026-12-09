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

}  // namespace tcp
}  // namespace transport
