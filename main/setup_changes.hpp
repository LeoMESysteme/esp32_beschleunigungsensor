#pragma once

#include <array>
#include <cstdint>
#include <mutex>
#include <span>
#include <string_view>

#include "data_stream.hpp"
#include "setup_validation.hpp"

// The one way to change settings of the running node. Every change is checked as a whole first
// and only then written, so a refused change leaves everything as it was. Changes from
// different tasks run one after the other.
//
// Every change that alters a value is one revision (configRev) and asks node_store to save it
// once. A change to equal values is no revision and writes nothing. Until node_store has
// restored the saved settings at boot, every change is refused as busy.
//
// Activation: a change becomes active as a whole at the latest boundary it needs. Without a
// capture the next capture takes all of it. During a capture the complete candidate waits, and
// the capture task activates it at the end of the next window (window settings only) or when the
// next capture starts (any setting that needs a capture), never in parts.
namespace setup {

struct Proposal {
    const presets::Preset *preset = nullptr;
    std::span<const Change> changes;
};

// What the subsystems hold for their next boundary. During a capture the set values can be
// further ahead: see set_point().
Values requested();

inline constexpr size_t request_id_bytes = 32;
using RequestId = std::array<char, request_id_bytes + 1>;  // "" for none

// The set point node_store saves: the set values, the preset applied last, the revision they
// belong to and the apply request that made this revision, read together.
struct SetPoint {
    Values values;
    std::array<char, 16> preset;  // "" for none
    uint32_t revision;
    RequestId request;     // "" when another path made the revision
    uint32_t request_crc;  // content checksum of that request
};
SetPoint set_point();
// configRev: 0 until the first change of a node without saved settings.
uint32_t revision();
// The newest revision that a capture took over completely, for results that name their settings.
// While a newer one waits for its boundary this stays the older one, also when the startup or
// connection setting of the newer one already applies: those change no measurement. 0 before the
// first capture. The monitor takes its settings at the end of the first window of a capture.
uint32_t active_revision();
// True once the saved settings are restored. Before, changes and capture starts wait.
bool ready();
// After ready(): the startup preference as restored on this boot.
bool boot_autonomous();
// The boundary the set values still wait for in the capture task, fixed when nothing waits there.
Effect waiting();

// When a change of the set values to `candidate` becomes active, fixed when nothing changes. The
// candidate waits as a whole, so a window setting also waits for the next capture when a value
// from an earlier change does: `held` is what the subsystems hold, see requested().
Effect change_effect(const Values &set, const Values &held, const Values &candidate);

// Requests the preset and the changes on top of it. Not for data.mode and data.output: the data
// stream task owns them, see change_connection() and apply_connection().
Problem change(const Proposal &proposal);
// data.mode or data.output, run by the data stream task. Returns its reply.
const char *change_connection(data_stream::Command command);

// An apply request of the setup protocol, checked for its form.
struct ApplyRequest {
    std::string_view id;
    uint32_t crc;  // checksum of the content: baseRev, preset and changes
    uint32_t base_revision;
    Proposal proposal;
};

struct ApplyResult {
    enum class Status : uint8_t {
        applied,   // checked and requested, a new revision unless nothing changed
        repeated,  // the same request was applied before: its result again
        stale,     // baseRev is not configRev: read again
        reused,    // the requestId belongs to a request with another content
        refused,   // problems[0] and more: nothing changed
    };
    Status status;
    uint32_t revision;  // configRev that holds the request, or the current one
    Effect effect;      // when the last change applies, fixed for none
    bool effect_known;  // false for a request recognised from flash after a restart
    size_t problem_count;
};
// The one path of an apply request. Recognises a repeated request by its id and checksum
// before it compares baseRev with configRev. Problems go to `problems`, and `candidate` holds
// the values the request asked for, for the reply.
ApplyResult apply(const ApplyRequest &request, std::span<Problem> problems, Values &candidate);

// The same for data.mode and data.output alone, which apply() refuses. The data stream task
// selects both at once or none. Refused as busy while a capture runs or the data port is open.
ApplyResult apply_connection(const ApplyRequest &request, std::span<Problem> problems,
                             Values &candidate);

// For the capture task when a session starts: activates a waiting candidate and keeps the
// settings from changing until the returned lock is released, so the session starts with one
// complete revision.
std::unique_lock<std::mutex> start_capture();
// For the capture task at the end of every window, before the window settings are taken:
// activates a candidate that only waits for the next window. Never blocks.
void window_boundary();

// Requests saved values at boot, also without a sensor. Invalid values are replaced by their
// defaults in `values` and the result is false. The caller sets data.mode and data.output.
bool restore(Values &values);
// Ends the restore: the node runs `revision` with `preset`, made by the apply request `request`
// with checksum `request_crc` ("" for none). When the running values differ from `saved`, because
// a value was refused, they become the next revision and are saved.
void finish_restore(uint32_t revision, std::string_view preset, const Values &saved,
                    std::string_view request = {}, uint32_t request_crc = 0);

}  // namespace setup
