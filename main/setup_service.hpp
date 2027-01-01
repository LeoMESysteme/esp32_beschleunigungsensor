#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

#include "acquisition.hpp"
#include "monitor.hpp"
#include "processing.hpp"
#include "setup_changes.hpp"
#include "setup_validation.hpp"
#include "xyz_capture.hpp"

// What the node can do, how it is set and what it is doing, for the shell and for programs.
// Both get the same values from the same code, as text or as one line of JSON.
// docs/xyz-setup-protocol.md is the specification and tests/fixtures/xyz_setup_v1.json has one
// example per message.
//
// `apply` and `connection.apply` are the only requests that change settings. They go through
// setup_changes.hpp like every other change and wait until the new revision is saved. The preview
// and acquisition requests start and stop captures through the data stream task. The other
// requests read and check.
namespace setup {

inline constexpr int protocol_version = 1;
inline constexpr size_t reply_bytes = 8192;

// One request, read from its JSON. The views refer to the request line.
struct Request {
    std::string_view operation;
    std::string_view id;
    std::string_view device;
    std::string_view preset;
    std::string_view profile;        // preview.start: "full" or "monitoring"
    std::string_view preview;        // preview.stop: the requestId of the preview.start
    std::array<Change, 32> changes;  // more than there are settings
    size_t change_count;
    double base_revision;  // a whole number, or -1 for null
    bool has_base_revision;
    bool has_changes;

    // Clears the members one by one: the changes are too large for a temporary on the stack.
    void clear()
    {
        operation = id = device = preset = profile = preview = {};
        change_count = 0;
        base_revision = -1;
        has_base_revision = has_changes = false;
    }
};

// Requests longer than a shell line come in a frame of the shell's machine mode, at most this
// long. shell.cpp checks length and checksum before the service sees the request.
inline constexpr size_t frame_bytes = 2048;

// Holds the collected state and the reply. One caller at a time, static storage.
class Service {
public:
    // Answers one JSON request with one line of JSON. `end` is appended, for example a line end
    // and a prompt. The reply stays valid until the next call.
    std::string_view request(std::string_view json, std::string_view end = {},
                             std::span<const Field> fields = all_fields());
    // The same content as text for a terminal. `operation` is describe, read or status, anything
    // else returns an empty view.
    std::string_view text(std::string_view operation, std::string_view end = {},
                          std::span<const Field> fields = all_fields());
    // A reply without a request, for a frame that was dropped before it was read: `error` is
    // incomplete, tooLong or badChecksum.
    std::string_view refusal(const char *error, std::string_view end = {});

private:
    struct State {
        capture::Snapshot capture;
        capture::State capture_state;
        monitor::Status monitor;
        bool has_trigger;
        monitor::Event trigger;
        bool has_window;
        processing::WindowStats window;
        Values set;
        uint32_t revision;  // configRev of `set`
        Values active;
        bool spectrum_known;
        Effect staged;  // boundary a candidate waits for in the capture task
        acquisition::Snapshot acquisition;
    };

    void collect();
    size_t validate(std::span<const Field> fields);
    const char *apply();
    const char *preview();
    const char *autonomous();
    State state_{};
    Request request_{};
    Values candidate_{};
    // A request has at most 32 changes, so with the conflict and one problem per setting this
    // holds every problem of a request.
    std::array<Problem, 72> problems_{};
    size_t problem_count_ = 0;
    ApplyResult applied_{};
    acquisition::Reply capture_reply_{};  // of a preview or acquisition request
    const char *save_problem_ = nullptr;
    std::array<char, reply_bytes> reply_{};

    friend class Renderer;
};

}  // namespace setup
