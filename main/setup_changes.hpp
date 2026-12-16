#pragma once

#include <span>

#include "setup_validation.hpp"

// The one way to change settings of the running node. Every change is checked as a whole first
// and only then written, so a refused change leaves everything as it was. Changes from
// different tasks run one after the other.
namespace setup {

struct Proposal {
    const presets::Preset *preset = nullptr;
    std::span<const Change> changes;
};

// The requested values. They may wait for the next window or capture.
Values requested();

// Requests the preset and the changes on top of it. Not for data.mode and data.output: the data
// stream task owns them, see data_stream::control().
Problem change(const Proposal &proposal);
// Requests saved values at boot, also without a sensor. Invalid values are replaced by their
// defaults in `values` and the result is false. The caller sets data.mode and data.output.
bool restore(Values &values);

}  // namespace setup
