#include "impact_rhythm.hpp"

#include <cassert>
#include <cstdint>
#include <cstdio>

namespace {

using monitor::ImpactKind;
using monitor::ImpactRhythm;

constexpr uint64_t period = 30000;
constexpr uint64_t first_expected = 10 * period;

ImpactRhythm good_run()
{
    ImpactRhythm rhythm;
    for (uint64_t sample = 0; sample < first_expected; sample += period) {
        assert(rhythm.observe({sample, 1.0f, 0}) == ImpactKind::training);
    }
    assert(rhythm.accept(first_expected - 1));
    return rhythm;
}

void time_and_strength_are_independent()
{
    auto rhythm = good_run();
    assert(rhythm.observe({first_expected, 1.13f, 0}) == ImpactKind::strength_observation);
    rhythm.advance(first_expected + 200);
    assert(rhythm.status().missing == 0);
    assert(rhythm.observe({first_expected + period, 1.14f, 0}) == ImpactKind::strength_alarm);
    assert(rhythm.observe({first_expected + 2 * period, 1.0f, 0}) == ImpactKind::expected);
    assert(rhythm.observe({first_expected + 3 * period, 1.40f, 0}) == ImpactKind::strength_alarm);
    rhythm.advance(first_expected + 4 * period + 200);
    assert(rhythm.status().missing == 1);
    assert(rhythm.status().extra == 0);
    assert(rhythm.status().strength_observations == 1);
    assert(rhythm.status().strength_alarms == 2);
}

void extra_stays_an_extra_for_twenty_four_hours()
{
    auto rhythm = good_run();
    for (uint64_t cycle = 0; cycle < 28800; ++cycle) {
        const uint64_t sample = first_expected + cycle * period;
        const auto jitter = static_cast<int64_t>(cycle % 101) - 50;
        assert(rhythm.observe({static_cast<uint64_t>(static_cast<int64_t>(sample) + jitter), 1.0f,
                               0}) == ImpactKind::expected);
        assert(rhythm.observe({sample + 12000, 1.0f, 0}) == ImpactKind::extra);
    }
    assert(rhythm.status().missing == 0);
    assert(rhythm.status().extra == 28800);
    assert(rhythm.status().extra_incidents == 1);
    assert(rhythm.status().extra_open);
    rhythm.advance(first_expected + (28800 + 4) * period);
    assert(!rhythm.status().extra_open);
    assert(!rhythm.accept(first_expected + (28800 + 4) * period));
}

void capture_one_precisely_timed_impact_across_sample_boundaries()
{
    monitor::ImpactDetector detector;
    monitor::Impact impact{};
    unsigned detected = 0;
    for (uint64_t i = 0; i < 250; ++i) {
        const float pulse = i == 99 ? 1.0f : i == 105 ? 0.6f : 0.0f;
        if (detector.push({0.0f, 0.0f, pulse}, i, 0.16f, impact)) {
            ++detected;
            assert(impact.sample == 99);
            assert(impact.axis == 2);
        }
    }
    assert(detected == 1);
}

float burst_strength(float amplitude, float single_sample_error)
{
    monitor::ImpactDetector detector;
    monitor::Impact impact{};
    for (uint64_t sample = 0; sample < 200; ++sample) {
        float value = 0.0f;
        if (sample >= 40 && sample < 64) {
            const auto phase = (sample - 40) % 4;
            value = phase == 1 ? amplitude : phase == 3 ? -amplitude : 0.0f;
            if (sample == 45) {
                value += single_sample_error;
            }
        }
        if (detector.push({value, 0.0f, 0.0f}, sample, 0.8f, impact)) {
            return impact.strength;
        }
    }
    return 0.0f;
}

void isolated_sample_noise_has_less_influence_than_a_stronger_burst()
{
    const float normal = burst_strength(1.0f, 0.0f);
    assert(normal > 0.0f);
    assert(burst_strength(1.0f, 0.45f) - normal < 0.20f);
    assert(burst_strength(1.65f, 0.0f) > 1.5f * normal);
}

void strong_impacts_keep_time_without_escalating_a_single_mild_impact()
{
    auto rhythm = good_run();
    for (uint64_t cycle = 0; cycle < 30; ++cycle) {
        assert(rhythm.observe({first_expected + cycle * (period + 10), 1.40f, 0}) ==
               ImpactKind::strength_alarm);
    }
    assert(rhythm.observe({first_expected + 30 * (period + 10), 1.13f, 0}) ==
           ImpactKind::strength_observation);
    assert(rhythm.status().missing == 0);
    assert(rhythm.status().extra == 0);
}

void stale_training_cannot_arm_a_stopped_rhythm()
{
    ImpactRhythm rhythm;
    for (uint64_t sample = 0; sample < first_expected; sample += period) {
        rhythm.observe({sample, 1.0f, 0});
    }
    assert(!rhythm.accept(first_expected + period));
    assert(rhythm.status().acceptance_rejected);
    rhythm.advance(first_expected + 2 * period);
    assert(rhythm.status().missing == 0);
}

void a_strong_impact_at_the_edge_does_not_move_the_next_slot_out_of_range()
{
    auto rhythm = good_run();
    assert(rhythm.observe({first_expected - 110, 1.40f, 0}) == ImpactKind::strength_alarm);
    assert(rhythm.observe({first_expected + period + 50, 1.0f, 0}) == ImpactKind::expected);
    assert(rhythm.status().missing == 0);
    assert(rhythm.status().extra == 0);
}

void a_normal_impact_at_the_edge_does_not_move_the_next_slot_out_of_range()
{
    auto rhythm = good_run();
    assert(rhythm.observe({first_expected - 110, 1.0f, 0}) == ImpactKind::expected);
    assert(rhythm.observe({first_expected + period + 50, 1.0f, 0}) == ImpactKind::expected);
    assert(rhythm.status().missing == 0);
    assert(rhythm.status().extra == 0);
}

}  // namespace

int main()
{
    time_and_strength_are_independent();
    extra_stays_an_extra_for_twenty_four_hours();
    capture_one_precisely_timed_impact_across_sample_boundaries();
    isolated_sample_noise_has_less_influence_than_a_stronger_burst();
    strong_impacts_keep_time_without_escalating_a_single_mild_impact();
    stale_training_cannot_arm_a_stopped_rhythm();
    a_strong_impact_at_the_edge_does_not_move_the_next_slot_out_of_range();
    a_normal_impact_at_the_edge_does_not_move_the_next_slot_out_of_range();
    std::puts("8 impact/rhythm tests passed");
}
