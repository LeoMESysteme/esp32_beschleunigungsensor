#pragma once

#include "gsvmulti_format.hpp"

namespace gsvmulti {

bool active();
uint32_t missed_ticks();
const char *start();
const char *stop();
bool service();

}  // namespace gsvmulti
