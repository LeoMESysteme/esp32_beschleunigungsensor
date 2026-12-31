// Host test of the band monitor (main/monitor.cpp): one window per second, the band task runs
// between two windows.
#include "monitor.hpp"

#include <algorithm>
#include <cassert>
#include <cstdio>
#include <vector>

#include "freertos/task.h"
#include "processing.hpp"
#include "xyz_capture.hpp"

namespace processing {
float m_s2_per_count()
{
    return 0.0006f;
}
uint32_t requested_spectrum_interval()
{
    return 1;
}
}  // namespace processing

namespace capture {
uint8_t requested_range()
{
    return 2;
}
}  // namespace capture

namespace {

constexpr uint8_t SAVED_RUN = 12;
uint64_t windows;

void window(float rms_x)
{
    processing::WindowStats stats{};
    stats.first_index = windows * processing::window_samples;
    stats.done_us = windows * 1'000'000;
    for (auto &axis : stats.axis) {
        axis.rms = 1.0f;
        axis.peak = 1.0f;
        axis.kurtosis = 3.0f;
    }
    stats.axis[0].rms = rms_x;
    ++windows;
    monitor::window(stats, windows * processing::window_samples);
    host_task::run();
}

void enable(bool on)
{
    monitor::Settings settings = monitor::settings();
    settings.enabled = on;
    monitor::set_settings(settings);
}

uint8_t longest()
{
    return monitor::status().channel[0].run.longest;
}

// After a restart the node knows the longest learned run only from the saved band: its history
// is still empty. Switching the monitoring must not forget the run.
void a_restored_run_survives_switching_the_monitoring()
{
    monitor::Settings settings = monitor::default_settings();
    settings.enabled = false;
    settings.learn_s = 3600;
    settings.floor = {0.01f, 0.5f, 6.0f};
    settings.impact_z = 4.0f;
    monitor::set_settings(settings);
    monitor::SavedBand band{};
    band.learn_s = settings.learn_s;
    band.fixed = settings.fixed;
    band.horizon_s = settings.horizon_s;
    band.quantile = settings.quantile;
    band.impact_z = settings.impact_z;
    band.basis = band.size = 3600;
    for (size_t channel = 0; channel < monitor::channels; ++channel) {
        band.band[channel] = {1.0f, 0.01f, 0.98f, 1.03f};
        band.longest[channel] = SAVED_RUN;
    }
    band.cluster[0] = {100, 3.0f, 3.5f, 4.0f, 1.03f};
    monitor::restore_band(band);

    window(1.0f);
    assert(monitor::status().restored && longest() == SAVED_RUN);
    enable(true);  // the node started with the monitoring off
    window(1.0f);
    assert(monitor::status().phase == monitor::Phase::armed && longest() == SAVED_RUN);
    enable(false);
    window(1.0f);
    enable(true);
    window(1.0f);
    assert(monitor::status().phase == monitor::Phase::armed && longest() == SAVED_RUN);

    // Runs as long as the learned ones are normal, a longer one is an event.
    for (uint8_t i = 0; i < SAVED_RUN; ++i) {
        window(1.5f);
        assert(monitor::status().events == 0);
    }
    for (int i = 0; i < 4 && monitor::status().events == 0; ++i) {
        window(1.5f);
    }
    monitor::Event event;
    assert(monitor::last_trigger(event) && (event.flags & monitor::flag_sustained) != 0);
}

// Between two windows the capture task handles about 400 blocks.
void blocks(int count)
{
    for (int i = 0; i < count; ++i) {
        monitor::end_block(windows * processing::window_samples, windows * 1'000'000);
    }
}

// Learns 900 windows from new: every fourth window holds impacts, one run of six is longer. Five
// windows after that run lie between the body lines of k 3 and of the smallest k.
std::vector<float> learn_impacts()
{
    monitor::Settings settings = monitor::default_settings();
    settings.learn_s = 900;
    settings.floor = {0.0f, 0.5f, 6.0f};
    settings.impact_z = 4.0f;
    monitor::set_settings(settings);
    monitor::request_baseline_reset();
    std::vector<float> values;
    for (int i = 0; i < 900; ++i) {
        const float quiet = 1.0f + 0.002f * static_cast<float>(i % 7);
        const bool impact = i % 4 == 0 || (i >= 401 && i < 406);
        const bool plateau = i >= 406 && i < 411;
        values.push_back(plateau  ? 1.022f
                         : impact ? 1.5f + 0.01f * static_cast<float>(i % 5)
                                  : quiet);
        window(values.back());
        blocks(monitor::channels + 1);
    }
    return values;
}

uint8_t longest_above(const std::vector<float> &values, float level)
{
    int run = 0;
    int longest = 0;
    for (const float value : values) {
        run = value > level ? run + 1 : 0;
        longest = std::max(longest, run);
    }
    return static_cast<uint8_t>(longest);
}

// A new k or floor moves the body line. The hour is then searched in the blocks after the window,
// one channel per block, and the result is the one of a search at once.
void a_moved_line_is_searched_block_by_block()
{
    std::vector<float> values = learn_impacts();
    window(1.0f);  // the band of the full learning time applies
    values.push_back(1.0f);
    blocks(1);
    for (int i = 0; i < 5 && monitor::status().phase != monitor::Phase::armed; ++i) {
        window(1.0f);
        values.push_back(1.0f);
        blocks(1);
    }
    const monitor::Status before = monitor::status();
    assert(before.phase == monitor::Phase::armed);
    assert(before.channel[0].run.longest == longest_above(values, before.channel[0].body_on));
    assert(before.channel[0].run.longest < 10);

    // Below the quiet windows: every learned value is above the new line.
    monitor::Settings settings = monitor::settings();
    settings.k = monitor::limits::k_min;
    monitor::set_settings(settings);
    window(1.0f);
    values.push_back(1.0f);
    const float line = monitor::status().channel[0].body_on;
    assert(line < before.channel[0].body_on);
    const uint8_t expected = std::max(before.channel[0].run.longest, longest_above(values, line));
    blocks(monitor::channels + 1);
    assert(longest() == expected);
}

// Switching the monitoring on searches all channels. A rise that is under way counts as learned:
// its length so far starts no event, also while the search is still open. The block of the window
// does no search, and every later one does a single channel.
void a_rise_under_way_counts_as_learned_after_switching()
{
    enable(false);
    window(1.0f);
    blocks(monitor::channels + 1);
    // Off, nothing is judged and everything is learned. Every new band measures the rise so far.
    const auto rise_window = [] {
        window(1.53f);
        blocks(monitor::channels + 1);
    };
    int rise = 0;
    for (const uint8_t quiet = longest(); longest() == quiet || rise < quiet; ++rise) {
        rise_window();
    }
    const uint8_t before = longest();
    for (int i = 0; i < monitor::impact::run_margin + 1; ++i, ++rise) {
        rise_window();
    }
    assert(longest() == before && before + monitor::impact::run_margin < rise);
    const uint32_t events = monitor::status().events;
    enable(true);
    window(1.53f);
    assert(monitor::status().phase == monitor::Phase::armed);
    blocks(monitor::channels);
    // Not published before all channels are done, and the count shows it.
    assert(longest() == before);
    assert(monitor::window_count() == monitor::status().window_count - 1);
    blocks(1);
    assert(monitor::window_count() == monitor::status().window_count);
    assert(longest() == rise && monitor::status().events == events);
    window(1.53f);  // two windows beyond the learned length, as every longer rise
    assert(monitor::status().events == events + 1);
}

// The capture ends right after the window that took the setting: no further block comes.
void a_session_end_finishes_the_search()
{
    monitor::session_end(windows * processing::window_samples, windows * 1'000'000);
    enable(false);
    window(1.0f);
    blocks(monitor::channels + 1);
    const int before = longest();
    for (int i = 0; i < before + 13; ++i) {
        window(1.53f);
        blocks(monitor::channels + 1);
    }
    enable(true);
    window(1.53f);
    assert(monitor::window_count() != monitor::status().window_count);
    monitor::session_end(windows * processing::window_samples, windows * 1'000'000);
    assert(monitor::window_count() == monitor::status().window_count);
    assert(longest() == before + 13);
}

// A new k during an event applies after it. The learned runs are then measured against the new
// line, as without the event, so a pattern that was learned stays normal.
void a_line_moved_during_an_event_is_searched_after_it()
{
    const auto quiet = [](std::vector<float> &values) {
        window(1.0f);
        values.push_back(1.0f);
        blocks(monitor::channels + 1);
    };
    std::vector<float> values = learn_impacts();
    for (int i = 0; i < 10; ++i) {
        quiet(values);
    }
    const monitor::Status before = monitor::status();
    assert(before.phase == monitor::Phase::armed);
    window(20.0f);
    blocks(monitor::channels + 1);
    assert(monitor::status().phase == monitor::Phase::event);
    monitor::Settings settings = monitor::settings();
    settings.k = monitor::limits::k_min;
    monitor::set_settings(settings);
    quiet(values);
    assert(monitor::status().phase == monitor::Phase::event);
    assert(monitor::status().channel[0].body_on == before.channel[0].body_on);
    for (int i = 0; i < 6; ++i) {
        quiet(values);
    }
    const float line = monitor::status().channel[0].body_on;
    assert(monitor::status().phase == monitor::Phase::armed && line < before.channel[0].body_on);
    assert(longest_above(values, line) > before.channel[0].run.longest);
    assert(longest() == longest_above(values, line));
    const uint32_t events = monitor::status().events;
    for (int i = 0; i < 11; ++i) {
        window(i < 6 ? 1.5f : 1.022f);
        blocks(monitor::channels + 1);
    }
    assert(monitor::status().events == events);
}

// Runs are windows in a row: the ones before a stop or an error do not count on.
void a_run_does_not_continue_in_the_next_session()
{
    window(1.0f);
    for (int i = 0; i < 5; ++i) {
        window(1.5f);
        blocks(monitor::channels + 1);
    }
    assert(monitor::status().channel[0].run.run == 5);
    monitor::session_end(windows * processing::window_samples, windows * 1'000'000);
    monitor::reset_session(windows * 1'000'000);
    window(1.5f);
    assert(monitor::status().channel[0].run.run == 1);
}

}  // namespace

int main()
{
    a_restored_run_survives_switching_the_monitoring();
    a_moved_line_is_searched_block_by_block();
    a_rise_under_way_counts_as_learned_after_switching();
    a_session_end_finishes_the_search();
    a_line_moved_during_an_event_is_searched_after_it();
    a_run_does_not_continue_in_the_next_session();
    std::puts("monitor tests passed");
    return 0;
}
