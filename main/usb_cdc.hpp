#pragma once

#include "esp_err.h"
#include "transport.hpp"

// The XIAO's native USB port with two CDC interfaces: MI_00 carries the data stream and MI_02
// the shell. This is the only module that uses TinyUSB.
namespace usb_cdc {

esp_err_t init();
transport::Port &data_port();
transport::Port &shell_port();

}  // namespace usb_cdc
