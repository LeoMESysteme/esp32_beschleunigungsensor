// Host test of the portable parts of the bearing diagnosis in the background: pulses on the
// clock of the signal, the vote and the shell settings. The end-to-end case runs a sensor that
// is 1 % slow through the same steps as main/shadow_cycle.cpp.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <new>
#include <numbers>
#include <vector>

#include "bearing_vote.hpp"
#include "cycle_bearing.hpp"
#include "pulse_track.hpp"
#include "shadow_cycle.hpp"
#include "shadow_settings.hpp"

namespace {
size_t largest_allocation = 0;  // since it was set to 0
}  // namespace

void *operator new(size_t bytes)
{
    largest_allocation = std::max(largest_allocation, bytes);
    if (void *memory = std::malloc(bytes)) {
        return memory;
    }
    std::abort();
}
void operator delete(void *memory) noexcept
{
    std::free(memory);
}
void operator delete(void *memory, size_t) noexcept
{
    std::free(memory);
}

namespace {

// Deterministic values from 0 to 1, the same with every compiler.
struct Random {
    uint32_t state = 12345;
    double next()
    {
        state = state * 1664525U + 1013904223U;
        return state / 4294967296.0;
    }
};

// Read times of the blocks as the capture task sees them: it wakes 4 ms after the end of its
// last work, works for up to 4 ms and then reads every complete block, 0.4 ms apiece.
std::vector<int64_t> read_times(double rate_hz, size_t blocks, double start_us)
{
    Random random;
    std::vector<int64_t> times;
    double now = start_us;
    while (times.size() < blocks) {
        now += 4000.0 + 4000.0 * random.next();
        while (times.size() < blocks &&
               start_us + 64.0 * static_cast<double>(times.size() + 1) / rate_hz * 1e6 <= now) {
            now += 400.0;
            times.push_back(static_cast<int64_t>(now));
        }
    }
    return times;
}

constexpr size_t BLOCKS = 4441;
constexpr uint32_t OUTPUTS = 106'496;
constexpr double START_US = 5e8;

pulse_track::RateFit fit_of(const std::vector<int64_t> &times)
{
    pulse_track::RateFit fit;
    fit.begin(times.front());
    for (const int64_t time : times) {
        fit.add(time);
    }
    return fit;
}

void the_measured_rate_and_speed_are_far_better_than_a_tenth_of_a_percent()
{
    double worst_rate = 0.0;
    double worst_speed = 0.0;
    double worst_order = 0.0;
    for (const double rate : {26'000.0, 26'400.0, 80'000.0 / 3.0, 26'950.0, 27'300.0}) {
        for (const double rpm : {120.0, 1487.3, 3000.0}) {
            const auto fit = fit_of(read_times(rate, BLOCKS, START_US));
            worst_rate = std::max(worst_rate, std::fabs(fit.sensor_rate_hz() / rate - 1.0));
            std::vector<double> pulses;
            for (double t = START_US; t < START_US + 11e6; t += 60e6 / rpm) {
                pulses.push_back(t);
            }
            const size_t kept = pulse_track::to_window(pulses, fit, 0, 64, OUTPUTS);
            assert(kept > 10 && pulses[0] >= 0.0 && pulses[kept - 1] < OUTPUTS / 1e4);
            const double period = (pulses[kept - 1] - pulses[0]) / static_cast<double>(kept - 1);
            const double speed = pulse_track::true_rpm(60.0 / period, fit.sensor_rate_hz());
            worst_speed = std::max(worst_speed, std::fabs(speed / rpm - 1.0));
            // One turn in samples of the signal: this is what an order is counted against.
            const double samples = 60.0 / rpm * rate * 3.0 / 8.0;
            worst_order = std::max(worst_order, std::fabs(period * 1e4 / samples - 1.0));
        }
    }
    std::printf("largest error: rate %.4f %%, speed %.4f %%, order %.4f %%\n", 100 * worst_rate,
                100 * worst_speed, 100 * worst_order);
    // The goal is 0.1 %. The fit has to stay well below it.
    assert(worst_rate < 1e-4 && worst_speed < 1e-4 && worst_order < 1e-4);
}

void a_fit_without_two_blocks_gives_no_pulses()
{
    pulse_track::RateFit fit;
    fit.begin(1000);
    std::vector<double> pulses{1000.0, 2000.0};
    assert(fit.sensor_rate_hz() == 0.0);
    fit.add(1000);
    assert(fit.sensor_rate_hz() == 0.0 && pulse_track::to_window(pulses, fit, 0, 64, 1000) == 0);
}

void speed_variation_ignores_uneven_teeth()
{
    std::vector<double> pulses;
    for (int turn = 0; turn < 30; ++turn) {
        pulses.insert(pulses.end(), {turn * 0.04, turn * 0.04 + 0.011, turn * 0.04 + 0.021});
    }
    assert(std::fabs(pulse_track::speed_variation_pct(pulses, 3)) < 1e-3);
    assert(std::isnan(pulse_track::speed_variation_pct({pulses.data(), 5}, 3)));
    // From 25 to 27.5 turns per second.
    pulses.clear();
    for (double phase = 0; phase < 100; phase += 1) {
        // phase = 25 t + 0.25 t^2
        pulses.push_back((-25.0 + std::sqrt(625.0 + phase)) / 0.5);
    }
    const double last = pulses.back();
    const double expected = 100.0 * 0.5 * last / (25.0 + 0.25 * last);
    assert(std::fabs(pulse_track::speed_variation_pct(pulses, 1) - expected) < 0.15);
}

// An outer race fault at the sensor of a machine with 1,500 rpm, through the steps of the node.
bearing::Result diagnose(double rate, bool move_pulses, cycle::Result &features,
                         std::vector<float> &samples)
{
    const bearing::Config config{.geometry = {9, 7.94, 39.04, 0.0}, .pulses_per_rev = 1};
    std::array<double, bearing::kComponents> orders{};
    assert(bearing::fault_orders(config.geometry, orders));
    constexpr double TURNS = 25.0;
    const double fault_hz = orders[bearing::kBpfo] * TURNS;

    cycle::Processor processor;
    samples.assign(OUTPUTS, 0.0f);
    processor.keep_samples({nullptr, samples.data(), nullptr}, static_cast<float>(1 / 9.80665));
    constexpr uint64_t FIRST = 6400;  // the capture has run for 100 blocks
    constexpr float GAIN = 0.061e-3f * 9.80665f;
    processor.begin(GAIN, FIRST);
    Random random;
    std::array<std::array<int16_t, 3>, 64> block{};
    for (size_t b = 0; b < BLOCKS; ++b) {
        for (size_t i = 0; i < block.size(); ++i) {
            const double t = static_cast<double>(64 * b + i + 1) / rate;
            const double since = std::fmod(t, 1.0 / fault_hz);
            const double ring =
                0.05 * std::exp(-900.0 * since) * std::sin(2 * std::numbers::pi * 3000.0 * since);
            const double noise = 0.02 * (random.next() + random.next() + random.next() - 1.5);
            const auto counts = static_cast<int16_t>(std::lround((ring + noise) / 0.061e-3));
            block[i] = {0, counts, 0};
        }
        processor.feed(block.data(), block.size());
    }
    assert(processor.complete());
    processor.finish(features);

    const auto fit = fit_of(read_times(rate, BLOCKS, START_US));
    std::vector<double> pulses;
    for (double t = START_US + 5000; t < START_US + 11e6; t += 1e6 / TURNS) {
        pulses.push_back(t);
    }
    size_t kept = 0;
    if (move_pulses) {
        kept = pulse_track::to_window(pulses, fit, FIRST, processor.window_first_index(), OUTPUTS);
    } else {
        for (const double t : pulses) {
            const double seconds = (t - START_US) / 1e6;
            if (seconds < OUTPUTS / 1e4) {
                pulses[kept++] = seconds;
            }
        }
    }
    std::vector<float> fft(bearing::Work::kFftFloats);
    std::vector<float> table(bearing::Work::kTableFloats);
    bearing::fill_table(table);
    return bearing::diagnose(processor.signal_report(1).problems, samples, {pulses.data(), kept},
                             config, {samples, fft, table});
}

void a_slow_sensor_still_gives_the_right_order()
{
    cycle::Result features;
    std::vector<float> samples;
    const bearing::Result slow = diagnose(26'400.0, true, features, samples);
    assert(slow.state == bearing::State::kOk);
    const auto &outer = slow.components[bearing::kBpfo];
    assert(outer.suspect && outer.score_db > 20.0f);
    assert(!slow.components[bearing::kBpfi].suspect);
    assert(std::fabs(pulse_track::true_rpm(slow.speed_rpm, 26'400.0) - 1500.0) < 0.5);

    // The section, as the node sends it.
    cycle::BearingSection section =
        cycle::make_bearing({.geometry = {9, 7.94, 39.04, 0.0}, .pulses_per_rev = 1});
    assert(cycle::add_axis(section, 1, slow));
    assert(section.axes[0].lines[0].status == cycle::line_status::suspect);

    // Without moving the pulses the speed and with it every order is 1 % off.
    const bearing::Result wrong = diagnose(26'400.0, false, features, samples);
    std::printf("outer race: %.1f dB with moved pulses, %.1f dB without\n", outer.score_db,
                wrong.components[bearing::kBpfo].score_db);
    assert(std::fabs(wrong.speed_rpm / slow.speed_rpm - 1.0) > 0.005);
}

// One bump in the input has to appear at its own time in the kept samples, and a pulse at the
// moment of the bump at the same place. This fails for a wrong window or filter delay.
void a_bump_and_a_pulse_at_the_same_moment_stay_together()
{
    constexpr double RATE = 26'400.0;
    constexpr size_t BLOCKS = 800;
    constexpr double AT = 30'011.0;  // sensor sample of the bump, counted in the session
    constexpr uint64_t FIRST = 6'400;
    cycle::Processor processor(cycle::Config{.window_samples = 16'384});
    std::vector<float> kept(16'384);
    processor.keep_samples({kept.data(), nullptr, nullptr}, 1.0f);
    processor.begin(1.0f, FIRST);
    std::array<std::array<int16_t, 3>, 64> block{};
    for (uint32_t i = 0; !processor.complete(); ++i) {
        for (size_t k = 0; k < 64; ++k) {
            const double x = (FIRST + 64.0 * i + k - AT) / 20.0;
            block[k] = {static_cast<int16_t>(std::lround(10'000 * std::exp(-x * x))), 0, 0};
        }
        processor.feed(block.data(), block.size());
    }
    cycle::Result result;
    processor.finish(result);
    const double peak = std::max_element(kept.begin(), kept.end()) - kept.begin();

    // A block is read when its last sample is there.
    pulse_track::RateFit fit;
    for (size_t i = 0; i < BLOCKS; ++i) {
        const auto us = static_cast<int64_t>(1e6 + 64e6 * (i + 1) / RATE);
        if (i == 0) {
            fit.begin(us);
        }
        fit.add(us);
    }
    std::array<double, 1> pulse{1e6 + (AT - FIRST + 1) * 1e6 / RATE};
    const size_t count =
        pulse_track::to_window(pulse, fit, FIRST, processor.window_first_index(), 16'384);
    std::printf("bump at %.0f, pulse at %.2f\n", peak, count == 1 ? pulse[0] * 1e4 : -1.0);
    assert(count == 1 && std::fabs(pulse[0] * 1e4 - peak) < 1.5);
}

void kept_samples_are_the_window_of_the_features()
{
    cycle::Processor processor(cycle::Config{.window_samples = 16'384});
    std::vector<float> kept(16'384);
    processor.keep_samples({kept.data(), nullptr, nullptr}, 2.0f);
    processor.begin(1.0f);
    std::array<std::array<int16_t, 3>, 64> block{};
    for (uint32_t i = 0; !processor.complete(); ++i) {
        for (size_t k = 0; k < 64; ++k) {
            const double t = (64.0 * i + k) / 26'666.667;
            block[k] = {static_cast<int16_t>(
                            std::lround(1000 * std::sin(2 * std::numbers::pi * 100.0 * t))),
                        0, 0};
        }
        processor.feed(block.data(), block.size());
    }
    cycle::Result result;
    processor.finish(result);
    double mean = 0.0;
    double square = 0.0;
    for (const float value : kept) {
        mean += value / kept.size();
        square += static_cast<double>(value) * value / kept.size();
    }
    const double rms = std::sqrt(square - mean * mean);
    assert(std::fabs(rms / (2.0 * result.axis[0].rms) - 1.0) < 1e-4);
}

cycle::BearingSection section_with(uint8_t status, uint8_t state = 0, uint8_t axis = 2,
                                   size_t part = 0)
{
    cycle::BearingSection section;
    section.axis_count = 1;
    section.axes[0].axis = axis;
    section.axes[0].state = state;
    section.axes[0].lines[part].status = status;
    return section;
}

void the_vote_needs_three_of_the_last_five_usable_measurements()
{
    using namespace cycle::line_status;
    bearing_vote::Vote vote;
    // As vote() in evaluate_sca.py: hits, and the expected verdict after each.
    const bool hits[] = {true, false, true, false, true, false, false, true, true, true};
    const bool found[] = {false, false, false, false, true, false, false, false, true, true};
    for (size_t i = 0; i < std::size(hits); ++i) {
        const auto section = section_with(hits[i] ? suspect : clear);
        vote.add(section);
        assert(vote.found(2, 0) == found[i] && vote.any(section) == found[i]);
    }
    // A rejected measurement or one with repaired pulses has no vote and pushes none out. The old
    // finding of its axis does not count while the axis is not usable, nor on another axis.
    vote.add(section_with(not_scored, 2));
    vote.add(section_with(suspect, 1));
    assert(!vote.any(section_with(not_scored, 2)) && !vote.any(section_with(clear, 0, 0)));
    assert(vote.found(2, 0) && vote.rejected_in_a_row() == 2 && vote.rejected() == 2);
    vote.add(section_with(clear));
    assert(vote.rejected_in_a_row() == 0 && vote.rejected() == 2 && vote.cycles() == 13);
    assert(vote.hits(2, 0) == 3 && vote.votes(2) == 5 && vote.votes(0) == 0);
    vote.reset();
    assert(!vote.found(2, 0) && vote.cycles() == 0);
}

// "Normal" needs enough votes on every axis the cycle could use. A finding goes first.
void the_verdict_waits_for_enough_votes()
{
    using namespace cycle::line_status;
    using namespace bearing_vote;
    const auto both = [](uint8_t x_status, uint8_t x_state) {
        cycle::BearingSection section = section_with(clear);
        section.axis_count = 2;
        section.axes[1].axis = 0;
        section.axes[1].state = x_state;
        section.axes[1].lines[0].status = x_status;
        return section;
    };
    const auto after = [](Vote &vote, const cycle::BearingSection &section, bool test = false) {
        vote.add(section);
        return verdict(vote, section, test);
    };
    Vote vote;
    assert(after(vote, section_with(clear)) == verdict_unknown);
    assert(after(vote, section_with(clear)) == verdict_unknown);
    // Rejected cycles are unknown and bring the decision no closer.
    assert(after(vote, section_with(not_scored, 2)) == verdict_unknown);
    assert(after(vote, section_with(suspect, 1)) == verdict_unknown);
    assert(vote.votes(2) == 2);
    assert(after(vote, section_with(clear)) == verdict_normal);
    assert(after(vote, section_with(not_scored, 2)) == verdict_unknown);
    assert(after(vote, section_with(clear), true) == verdict_unknown);  // test pulses

    // A second axis without enough votes holds "normal" back, a rejected one does not.
    assert(after(vote, both(clear, 0)) == verdict_unknown);
    assert(after(vote, both(not_scored, 2)) == verdict_normal);
    assert(after(vote, both(clear, 0)) == verdict_unknown);
    assert(after(vote, both(clear, 0)) == verdict_normal);

    // Three findings are a notice at once, also while another axis has too few votes.
    vote.reset();
    assert(after(vote, section_with(suspect)) == verdict_unknown);
    assert(after(vote, section_with(suspect)) == verdict_unknown);
    assert(after(vote, both(clear, 0)) == verdict_unknown);
    assert(after(vote, both(clear, 0)) == verdict_unknown);
    assert(after(vote, section_with(suspect)) == verdict_notice);
    assert(after(vote, both(clear, 0)) == verdict_normal);  // 2 of the last 5
    vote.reset();
    for (int i = 0; i < 3; ++i) {
        vote.add(section_with(suspect));
    }
    assert(after(vote, both(clear, 0)) == verdict_notice);

    // Votes have no age: a finding from before many rejected cycles still counts.
    for (int i = 0; i < 1000; ++i) {
        assert(after(vote, section_with(not_scored, 2)) == verdict_unknown);
    }
    assert(after(vote, section_with(clear)) == verdict_notice);
}

// The memory check of the node relies on this size.
void the_largest_vector_of_the_processor_is_known()
{
    for (const cycle::Config &config :
         {cycle::Config{}, cycle::Config{.fft_size = 8192, .velocity_fft_size = 4096}}) {
        const auto memory = std::make_unique<std::byte[]>(sizeof(cycle::Processor) + 64);
        void *place = memory.get();
        size_t space = sizeof(cycle::Processor) + 64;
        std::align(alignof(cycle::Processor), sizeof(cycle::Processor), place, space);
        largest_allocation = 0;
        auto *const processor = new (place) cycle::Processor(config);
        const size_t largest = largest_allocation;
        std::destroy_at(processor);
        // The library of the PC adds a few bytes to align large vectors.
        const size_t expected = shadow::largest_processor_vector(config);
        assert(largest >= expected && largest < expected + 64);
    }
}

void different_parts_or_axes_do_not_add_up_to_a_finding()
{
    using namespace cycle::line_status;
    bearing_vote::Vote vote;
    for (size_t i = 0; i < 12; ++i) {  // two axes, three parts in turn: no part twice in a row
        const auto section = section_with(suspect, 0, i % 2, i / 2 % 3);
        vote.add(section);
        assert(!vote.any(section));
    }
    vote.reset();
    for (int i = 0; i < 3; ++i) {
        vote.add(section_with(hint, 0, 1, 3));
    }
    assert(vote.found(1, 3) && !vote.found(1, 0) && !vote.found(0, 3));
    assert(vote.any(section_with(clear, 0, 1)));
}

bool same(const shadow::Settings &a, const shadow::Settings &b)
{
    const bearing::Config &x = a.bearing;
    const bearing::Config &y = b.bearing;
    return x.geometry.balls == y.geometry.balls && x.geometry.ball_mm == y.geometry.ball_mm &&
           x.geometry.pitch_mm == y.geometry.pitch_mm &&
           x.geometry.angle_deg == y.geometry.angle_deg && x.pulses_per_rev == y.pulses_per_rev &&
           x.band_low_hz == y.band_low_hz && x.band_high_hz == y.band_high_hz &&
           x.min_rpm == y.min_rpm && x.max_rpm == y.max_rpm && a.enabled == b.enabled &&
           a.falling_edge == b.falling_edge && a.axes == b.axes && a.interval_s == b.interval_s &&
           a.test_rpm == b.test_rpm && a.bearing_number == b.bearing_number;
}

void settings_change_completely_or_not_at_all()
{
    shadow::Settings s;
    assert(shadow::parse("on", s) != nullptr && !s.enabled);  // no bearing named yet
    assert(shadow::parse("geometry 9 7.94 39.04 0", s) == nullptr);
    assert(s.bearing.geometry.balls == 9 && s.bearing_number == 1);
    assert(shadow::parse("on", s) == nullptr && s.enabled);
    assert(shadow::parse("pulses 12 falling", s) == nullptr);
    assert(s.bearing.pulses_per_rev == 12 && s.falling_edge && s.bearing_number == 2);
    assert(shadow::parse("axes zx", s) == nullptr && s.axes == 0b101);
    assert(shadow::parse("interval 600", s) == nullptr && s.interval_s == 600);
    assert(shadow::parse("speed 100 3000", s) == nullptr && s.bearing.max_rpm == 3000.0);
    assert(shadow::parse("band 1000 2000", s) == nullptr && s.bearing.band_high_hz == 2000.0);
    assert(shadow::parse("test 1500", s) == nullptr && shadow::test_pulse_hz(s) == 300);
    assert(shadow::parse("pulses 7", s) == nullptr && s.test_rpm == 1500);  // 175 per second
    const shadow::Settings before = s;
    for (const char *wrong : {"",
                              "geometry 9 7.94 39.04",
                              "geometry 9 50 39 0",
                              "geometry 65 1 200 0",
                              "geometry 9.5 7.94 39.04 0",
                              "geometry 9 7.94 39.04 0 1",
                              "geometry 9 nan 39.04 0",
                              "pulses 0",
                              "pulses 257",
                              "pulses 5 up",
                              "axes",
                              "axes xx",
                              "axes a",
                              "interval -1",
                              "interval 86401",
                              "interval",
                              "speed 3000 100",
                              "speed -1 5",
                              "band 400 2000",
                              "band 2000 2050",
                              "test 1",
                              "test 100000",
                              "test",
                              "of",
                              "on now",
                              "geometry 9 7.94 39.04 0 1 2 3 4"}) {
        const char *error = shadow::parse(wrong, s);
        assert(error != nullptr && std::strncmp(error, "error ", 6) == 0);
        assert(same(s, before));
    }
    // Another axis, and the end of the test pulses, make the earlier findings useless.
    assert(shadow::parse("axes y", s) == nullptr && s.bearing_number == before.bearing_number + 1);
    assert(shadow::parse("off", s) == nullptr && !s.enabled && s.test_rpm == 0);
    assert(s.bearing_number == before.bearing_number + 2);
    assert(shadow::parse("off", s) == nullptr && s.bearing_number == before.bearing_number + 2);
}

}  // namespace

int main()
{
    the_measured_rate_and_speed_are_far_better_than_a_tenth_of_a_percent();
    a_fit_without_two_blocks_gives_no_pulses();
    speed_variation_ignores_uneven_teeth();
    kept_samples_are_the_window_of_the_features();
    a_bump_and_a_pulse_at_the_same_moment_stay_together();
    a_slow_sensor_still_gives_the_right_order();
    the_vote_needs_three_of_the_last_five_usable_measurements();
    the_verdict_waits_for_enough_votes();
    the_largest_vector_of_the_processor_is_known();
    different_parts_or_axes_do_not_add_up_to_a_finding();
    settings_change_completely_or_not_at_all();
    std::puts("shadow tests passed");
    return 0;
}
