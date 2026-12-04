#pragma once

#include "gsvmulti_format.hpp"
#include "transport.hpp"

namespace gsvmulti {

bool active();
uint32_t missed_ticks();
const char *start(transport::Port &port);
const char *stop();
bool service(transport::Port &port);

}  // namespace gsvmulti
