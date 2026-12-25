// Host test of the band monitor (main/monitor.cpp): one window per second, the band task runs
// between two windows.
#include "monitor.hpp"

#include <cassert>
#include <cstdio>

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

}  // namespace

int main()
{
    a_restored_run_survives_switching_the_monitoring();
    std::puts("monitor tests passed");
    return 0;
}
