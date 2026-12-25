#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "cycle.hpp"

// A finding counts when 3 of the last 5 usable measurements agree, per axis and bearing part.
// Rule and numbers: docs/research/factory-bearing-data.md, vote() in evaluate_sca.py. A rejected
// measurement, also one with repaired pulses, has no vote and is counted separately, so that a node
// without a usable measurement does not look healthy. Votes have no age: after many rejected
// measurements the next usable one decides together with votes from before them.
namespace bearing_vote {

inline constexpr uint8_t of_last = 5;
inline constexpr uint8_t needed = 3;

// Codes of the cycle result, docs/firmware/zyklusergebnis.md, section F.
inline constexpr uint8_t verdict_unknown = 0;
inline constexpr uint8_t verdict_normal = 2;
inline constexpr uint8_t verdict_notice = 3;

class Vote {
public:
    void reset()
    {
        *this = Vote{};
    }

    // One bearing section, all its axes.
    void add(const cycle::BearingSection &section)
    {
        bool usable = false;
        for (size_t i = 0; i < section.axis_count; ++i) {
            const cycle::BearingAxis &axis = section.axes[i];
            if (axis.axis >= axes_.size() || axis.state != 0) {
                continue;
            }
            usable = true;
            Axis &own = axes_[axis.axis];
            own.votes = static_cast<uint8_t>(own.votes < of_last ? own.votes + 1 : of_last);
            for (size_t part = 0; part < axis.lines.size(); ++part) {
                const uint8_t status = axis.lines[part].status;
                const bool hit =
                    status == cycle::line_status::hint || status == cycle::line_status::suspect;
                own.history[part] = static_cast<uint8_t>(((own.history[part] << 1) | hit) & MASK);
            }
        }
        ++cycles_;
        rejected_in_a_row_ = usable ? 0 : rejected_in_a_row_ + 1;
        rejected_ += usable ? 0 : 1;
    }

    // How many of the last five usable measurements of this axis found the part.
    uint8_t hits(size_t axis, size_t part) const
    {
        uint8_t count = 0;
        for (uint8_t bits = axes_[axis].history[part]; bits != 0; bits &= bits - 1) {
            ++count;
        }
        return count;
    }
    bool found(size_t axis, size_t part) const
    {
        return hits(axis, part) >= needed;
    }
    // Any part on an axis that this section measured: an axis that is rejected or no longer
    // chosen keeps its old votes but says nothing about now. The same part has to repeat on the
    // same axis, stricter than "any part" in evaluate_sca.py. Rolling element and cage are hints,
    // so this is a notice at most.
    bool any(const cycle::BearingSection &section) const
    {
        for (size_t i = 0; i < section.axis_count; ++i) {
            const cycle::BearingAxis &axis = section.axes[i];
            if (axis.axis >= axes_.size() || axis.state != 0) {
                continue;
            }
            for (size_t part = 0; part < cycle::bearing_components; ++part) {
                if (found(axis.axis, part)) {
                    return true;
                }
            }
        }
        return false;
    }
    // Every axis that this section measured has enough votes for a finding. Before that, no finding
    // means nothing. False without a usable axis.
    bool decided(const cycle::BearingSection &section) const
    {
        bool usable = false;
        for (size_t i = 0; i < section.axis_count; ++i) {
            const cycle::BearingAxis &axis = section.axes[i];
            if (axis.axis >= axes_.size() || axis.state != 0) {
                continue;
            }
            usable = true;
            if (axes_[axis.axis].votes < needed) {
                return false;
            }
        }
        return usable;
    }
    // Usable measurements in the vote, at most five.
    uint8_t votes(size_t axis) const
    {
        return axes_[axis].votes;
    }
    uint32_t cycles() const
    {
        return cycles_;
    }
    uint32_t rejected() const
    {
        return rejected_;
    }
    uint32_t rejected_in_a_row() const
    {
        return rejected_in_a_row_;
    }

private:
    static constexpr uint8_t MASK = (1U << of_last) - 1;
    struct Axis {
        std::array<uint8_t, cycle::bearing_components> history{};  // newest in bit 0
        uint8_t votes = 0;
    };
    std::array<Axis, 3> axes_{};
    uint32_t cycles_ = 0;
    uint32_t rejected_ = 0;
    uint32_t rejected_in_a_row_ = 0;
};

// Verdict of the cycle that was added last. A finding is a notice at most: the diagnosis is on
// trial and has no healthy reference. Generated pulses say nothing about a machine.
inline uint8_t verdict(const Vote &vote, const cycle::BearingSection &section, bool test_pulses)
{
    if (test_pulses) {
        return verdict_unknown;
    }
    if (vote.any(section)) {
        return verdict_notice;
    }
    return vote.decided(section) ? verdict_normal : verdict_unknown;
}

}  // namespace bearing_vote
