#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>

#include "bearing_vote.hpp"
#include "cycle.hpp"
#include "shadow_settings.hpp"
#include "xyz_capture.hpp"

// Bearing diagnosis in the background of a running capture ("shadow cycle"). It changes no
// trigger, no learned band and no event. The capture task only copies the blocks of a window into
// PSRAM; a task of the lowest priority then computes the cycle result with the code of the
// interval mode and hands it to the data port. Off after every start. Description and measured
// cost: docs/firmware/bearing-core.md.
namespace shadow {

// Largest single vector that cycle::Processor allocates: ring, window and work buffer of the longer
// Welch sum hold one float per point, everything else is shorter. shadow_test.cpp measures it.
constexpr size_t largest_processor_vector(const cycle::Config &config)
{
    return std::max(config.fft_size, config.velocity_fft_size) * sizeof(float);
}

struct Status {
    Settings settings{};
    const char *phase = "off";
    uint32_t cycles = 0;   // computed since the last switch-on
    uint32_t aborted = 0;  // windows cut off by the end of a capture
    uint32_t unsent = 0;   // results nobody fetched in their capture
    bool has_result = false;
    float speed_rpm = 0.0f;
    float speed_variation_pct = 0.0f;
    float sensor_rate_hz = 0.0f;
    uint32_t pulses = 0;
    bool too_many_pulses = false;
    cycle::BearingSection section{};
    bearing_vote::Vote vote{};
    // Cost of the last cycle.
    uint32_t cycle_ms = 0;                  // features and spectra of three axes
    std::array<uint32_t, 3> analysis_ms{};  // bearing core per axis
    uint32_t copy_us = 0;                   // longest copy of one block in the capture task
    uint32_t stack_free = 0;                // bytes of the task never used
    uint32_t psram_kb = 0;                  // taken while it is on
};

// For the capture task. `first_sample` counts the sensor samples of the session.
void feed(const capture::Block &block, int64_t read_us, uint64_t first_sample);
// A capture begins or ends: a window that is not complete is dropped.
void capture_boundary();

// The words after the shell command `bearing`. Returns a complete reply "ok ..." or "error ...".
const char *command(std::string_view arguments);
Status status();

// For the data task: the last result of this capture that was not sent yet, or nullptr. release()
// after use.
cycle::Result *take();
void release();
// Drops a waiting result and counts it as not sent.
void discard();

}  // namespace shadow
