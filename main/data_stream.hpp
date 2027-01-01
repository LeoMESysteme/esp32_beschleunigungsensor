#pragma once

#include <cstdint>
#include <optional>
#include <string_view>

#include "acquisition.hpp"

// The data port: binary frames for full capture or monitoring, 10 Hz text in GSVmulti mode.
// It runs on any transport::Port. Only this task starts and stops captures for the data port,
// for a preview and for the autonomous detection; acquisition.hpp decides who owns a capture.
namespace data_stream {

enum class Command : uint8_t {
    none,
    raw,
    monitor,
    gsvmulti,
    stream_on,
    stream_off,
    usb,
    tcp,
    preview_start,
    preview_stop,
    autonomous_start,
    autonomous_stop,
    connection,
};

const char *mode_name();
const char *output_name();
// Runs `command` in the data stream task and returns its reply. Any task, several at once: the
// requests wait in a bounded queue and every caller gets its own reply.
const char *control(Command command);
// Selects mode ("raw", "monitor", "gsvmulti") and output ("usb", "tcp") together, both or none.
// nullptr when the node has them, otherwise why not: "capture" (one runs or a preview is open or
// reserved), "dataPortOpen" (a program holds the data connection) or "queueFull". The caller has
// checked the pair with setup::connection_allowed() and waited for the restore.
const char *connect(std::string_view mode, std::string_view output);
// preview.start or preview.stop of the setup protocol. `id` names the preview.
acquisition::Reply preview(Command command, std::string_view id,
                           std::optional<capture::Profile> wish = std::nullopt);
// Starts or stops the autonomous detection.
acquisition::Reply autonomous(bool on);
// The state once a taken autonomous(false) has ended or handed over the capture, which happens a
// moment after its reply. Waits up to 1 s. Any task but the data stream task.
acquisition::Snapshot autonomous_ended();
// Owner, epoch and preview as the data task saw them last. Any task.
acquisition::Snapshot acquisition_state();
// Task entry. `port` is the default USB data port.
void run(void *port);

}  // namespace data_stream
