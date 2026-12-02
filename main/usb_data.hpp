#pragma once

#include <cstdint>

#include "esp_err.h"

namespace usb_data {

enum class Command : uint8_t { none, raw, gsvmulti, stream_on, stream_off };

esp_err_t init();
const char *mode_name();
const char *control(Command command);
void run(void *);

}  // namespace usb_data
