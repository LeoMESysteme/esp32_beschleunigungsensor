#pragma once

#include <array>
#include <cstdint>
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
namespace setup {

struct Proposal {
    const presets::Preset *preset = nullptr;
    std::span<const Change> changes;
};

// The requested values. They may wait for the next window or capture.
Values requested();

// The set point node_store saves: the requested values, the preset applied last and the
// revision they belong to, read together.
struct SetPoint {
    Values values;
    std::array<char, 16> preset;  // "" for none
    uint32_t revision;
};
SetPoint set_point();
// configRev: 0 until the first change of a node without saved settings.
uint32_t revision();
// True once the saved settings are restored. Before, changes and capture starts wait.
bool ready();

// Requests the preset and the changes on top of it. Not for data.mode and data.output: the data
// stream task owns them, see change_connection().
Problem change(const Proposal &proposal);
// data.mode or data.output, run by the data stream task. Returns its reply.
const char *change_connection(data_stream::Command command);

// Requests saved values at boot, also without a sensor. Invalid values are replaced by their
// defaults in `values` and the result is false. The caller sets data.mode and data.output.
bool restore(Values &values);
// Ends the restore: the node runs `revision` with `preset`. When the running values differ from
// `saved`, because a value was refused, they become the next revision and are saved.
void finish_restore(uint32_t revision, std::string_view preset, const Values &saved);

}  // namespace setup
