#pragma once

#include <cstdint>

#include "bearing.hpp"
#include "cycle.hpp"

// From the bearing core to the "bearing" section of the cycle result. Layout and meaning:
// docs/firmware/can-edge-protocol.md.
namespace cycle {

// Rolling element and cage reach at most this confidence, see order-analysis-design.md, 2.1.
inline constexpr uint8_t hint_confidence_pct = 25;

// Starts a section from the settings of the diagnosis.
BearingSection make_bearing(const bearing::Config &config, uint8_t number = 0);

// Adds the diagnosis of one axis (0 X, 1 Y, 2 Z). A rolling element or cage that the core calls
// suspect becomes a hint. An invalid diagnosis keeps the orders and has no scores. False when
// the section is full, the axis is unknown or already there.
bool add_axis(BearingSection &section, uint8_t axis, const bearing::Result &diagnosis);

}  // namespace cycle
