#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

#include "monitor.hpp"
#include "processing.hpp"
#include "setup_validation.hpp"
#include "xyz_capture.hpp"

// What the node can do, how it is set and what it is doing, for the shell and for programs.
// Both get the same values from the same code, as text or as one line of JSON.
// docs/xyz-setup-protocol.md is the specification and tests/fixtures/xyz_setup_v1.json has one
// example per message.
//
// This version only reads and checks. No request starts a capture, changes a setting or writes
// flash. `read` reports the revision of the settings (configRev) and what is saved.
namespace setup {

inline constexpr int protocol_version = 1;
inline constexpr size_t reply_bytes = 8192;

// One request, read from its JSON. The views refer to the request line.
struct Request {
    std::string_view operation;
    std::string_view id;
    std::string_view device;
    std::string_view preset;
    std::array<Change, 32> changes;  // more than there are settings
    size_t change_count;
    bool has_base_revision;
    bool has_changes;

    // Clears the members one by one: the changes are too large for a temporary on the stack.
    void clear()
    {
        operation = id = device = preset = {};
        change_count = 0;
        has_base_revision = has_changes = false;
    }
};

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
    };

    void collect();
    Problem validate(std::span<const Field> fields);
    State state_{};
    Request request_{};
    Values candidate_{};
    std::array<char, reply_bytes> reply_{};

    friend class Renderer;
};

}  // namespace setup
