#include "cycle_bearing.hpp"

#include <algorithm>
#include <cmath>

namespace cycle {
namespace {

// The wire carries these codes. A new reason goes to the end.
static_assert(static_cast<int>(bearing::State::kOk) == 0);
static_assert(static_cast<int>(bearing::State::kDegraded) == 1);
static_assert(static_cast<int>(bearing::State::kInvalid) == 2);
static_assert(static_cast<int>(bearing::Reason::kNone) == 0);
static_assert(static_cast<int>(bearing::Reason::kGeometry) == 1);
static_assert(static_cast<int>(bearing::Reason::kBand) == 2);
static_assert(static_cast<int>(bearing::Reason::kAcceleration) == 3);
static_assert(static_cast<int>(bearing::Reason::kPulseTrain) == 4);
static_assert(static_cast<int>(bearing::Reason::kPulseCoverage) == 5);
static_assert(static_cast<int>(bearing::Reason::kPulseSpacing) == 6);
static_assert(static_cast<int>(bearing::Reason::kSpeedStep) == 7);
static_assert(static_cast<int>(bearing::Reason::kRevolutions) == 8);
static_assert(static_cast<int>(bearing::Reason::kSpeedRange) == 9);
static_assert(static_cast<int>(bearing::Reason::kConfiguredSpeed) == 10);
static_assert(static_cast<int>(bearing::Reason::kSignal) == 11);
static_assert(static_cast<int>(bearing::Reason::kWorkBuffer) == 12);
static_assert(bearing::kBpfo == 0 && bearing::kBpfi == 1 && bearing::kBsf == 2 &&
              bearing::kFtf == 3 && bearing::kComponents == bearing_components);

uint16_t saturated(double value)
{
    return std::isfinite(value) ? static_cast<uint16_t>(std::clamp(std::round(value), 0.0, 65535.0))
                                : 0;
}

uint8_t wire_owner(int8_t owner)
{
    if (owner == bearing::kShaftOwner) {
        return owner_shaft;
    }
    return owner >= 0 && owner < bearing::kComponents ? static_cast<uint8_t>(owner) : owner_none;
}

}  // namespace

BearingSection make_bearing(const bearing::Config &config, uint8_t number)
{
    BearingSection section;
    section.number = number;
    section.method = bearing_method::shaft_locked_removed;
    section.pulses_per_rev = saturated(config.pulses_per_rev);
    section.rolling_elements = saturated(config.geometry.balls);
    section.band_low_hz = saturated(config.band_low_hz);
    section.band_high_hz = saturated(config.band_high_hz);
    section.ball_mm = static_cast<float>(config.geometry.ball_mm);
    section.pitch_mm = static_cast<float>(config.geometry.pitch_mm);
    section.angle_deg = static_cast<float>(config.geometry.angle_deg);
    return section;
}

bool add_axis(BearingSection &section, uint8_t axis, const bearing::Result &diagnosis)
{
    if (axis >= section.axes.size() || section.axis_count >= section.axes.size()) {
        return false;
    }
    for (size_t i = 0; i < section.axis_count; ++i) {
        if (section.axes[i].axis == axis) {
            return false;
        }
    }
    BearingAxis &out = section.axes[section.axis_count++];
    out = BearingAxis{};
    out.axis = axis;
    out.state = static_cast<uint8_t>(diagnosis.state);
    out.reason = static_cast<uint8_t>(diagnosis.reason);
    out.signal_problems = diagnosis.signal_problems;
    out.revolutions = saturated(diagnosis.revolutions);
    out.repaired_pulses = saturated(diagnosis.repaired);
    for (size_t i = 0; i < bearing_components; ++i) {
        const bearing::ComponentResult &c = diagnosis.components[i];
        BearingLine &line = out.lines[i];
        // An impossible geometry leaves the order at 0.
        line.order = c.order > 0.0 ? static_cast<float>(c.order) : not_available;
        if (diagnosis.state == bearing::State::kInvalid) {
            continue;
        }
        line.score_db = c.score_db;
        line.owner = wire_owner(c.owner);
        line.status = c.suspect ? line_status::suspect : line_status::clear;
        line.confidence_pct = static_cast<uint8_t>(
            std::isfinite(c.confidence) ? std::lround(std::clamp(c.confidence, 0.0f, 1.0f) * 100.0f)
                                        : confidence_unknown);
        if (i == bearing::kBsf || i == bearing::kFtf) {
            if (c.suspect) {
                line.status = line_status::hint;
            }
            if (line.confidence_pct != confidence_unknown) {
                line.confidence_pct = std::min(line.confidence_pct, hint_confidence_pct);
            }
        }
    }
    return true;
}

}  // namespace cycle
