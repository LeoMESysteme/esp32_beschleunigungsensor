#pragma once

#include <cstddef>

#include "dsps_dotprod.h"

// ESP-DSP dot product for the resampler, only on the node. It uses the S3 SIMD path, because the
// resampler passes 16-byte aligned taps and history and a length divisible by 4.
namespace processing {

struct DspDot {
    float operator()(const float *taps, const float *samples, size_t count) const
    {
        float sum = 0.0f;
        dsps_dotprod_f32(taps, samples, &sum, static_cast<int>(count));
        return sum;
    }
};

}  // namespace processing
