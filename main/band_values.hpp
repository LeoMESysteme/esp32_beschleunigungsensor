#pragma once

#include "processing.hpp"

namespace processing::bands {

using PowerSums = std::array<float, spectrum_bins>;
using AxisRms = std::array<float, 4>;

// Power sums contain the squared magnitudes of periodic Hann FFTs at 10 kHz.
AxisRms rms(const PowerSums &power, uint16_t segments);
uint16_t strongest_bin(const PowerSums &power);

struct Values {
    uint64_t first_index;
    uint64_t done_us;
    uint16_t segments;
    std::array<AxisRms, 3> rms;
    std::array<uint16_t, 3> peak_bin;
    std::array<float, 3> peak_amplitude;
};

// One consumer task. The slot holds one whole window until popped.
const Values *front();
void pop();

}  // namespace processing::bands
