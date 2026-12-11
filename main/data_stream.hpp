#pragma once

#include <cstdint>

// The data port: binary frames for full capture or monitoring, 10 Hz text in GSVmulti mode.
// It runs on any transport::Port. Only this task starts and stops captures for the data port.
namespace data_stream {

enum class Command : uint8_t { none, raw, monitor, gsvmulti, stream_on, stream_off, usb, tcp };

const char *mode_name();
const char *output_name();
// Runs `command` in the data stream task and returns its reply. One caller at a time.
const char *control(Command command);
// Task entry. `port` is the default USB data port.
void run(void *port);

}  // namespace data_stream
