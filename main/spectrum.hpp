#pragma once

#include <array>
#include <cstdint>

// Internal interface between the resampler (processing.cpp) and the Welch spectrum
// (spectrum.cpp). Everything here runs in the capture task.
namespace processing::welch {

void reset(bool enable_spectrum);
// One 10 kHz output sample in m/s^2. `outputs` counts the samples including this one.
void push(const std::array<float, 3> &value, uint64_t outputs);
// Called once per input block. Spreads the FFT work over several blocks.
void step();
// Called after the window that ends with sample `outputs` is complete.
void window_end(uint64_t outputs, uint64_t done_us);
// Finishes a pending band window when capture stops.
void finish_session();

}  // namespace processing::welch
