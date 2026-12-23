#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "resampler_taps.hpp"

// Polyphase rational resampler, 26 666.67 Hz * 3 / 8 = 10 000 Hz, for three axes.
// Portable: the firmware (processing.cpp) and the PC replay (tools/xyz_replay.cpp) use this code.
// scripts/window_stats.py is the reference model.
namespace processing {

inline constexpr uint32_t interp = 3;
inline constexpr uint32_t decim = 8;

// Output n takes input k = floor(8n / 3) as its newest sample and phase p = 8n mod 3:
// y[n] = sum_j taps[p + 3j] * x[k - j].
inline constexpr size_t resampler_per_phase = resampler_taps.size() / interp;
static_assert(resampler_taps.size() % interp == 0);
static_assert(interp < decim);  // at most one output per input sample

namespace resampler_detail {

constexpr size_t PER_PHASE = resampler_per_phase;

// ESP-DSP's dsps_dotprod_f32 uses the S3 SIMD path only for 16-byte aligned inputs and a length
// divisible by 4. The history start moves by one sample per input, so every phase is stored four
// times, shifted by 0 to 3 samples and padded with zeros. The dot product then always starts at
// the aligned history index pos - pos % 4. The zeros do not change a sequential sum, so the
// plain loop over these taps gives the same result as over the unpadded phase.
constexpr size_t ALIGN = 4;
constexpr size_t PADDED = (PER_PHASE + ALIGN - 1 + ALIGN - 1) / ALIGN * ALIGN;
using AlignedTaps = std::array<std::array<std::array<float, PADDED>, ALIGN>, interp>;

constexpr AlignedTaps make_aligned()
{
    AlignedTaps aligned{};
    for (size_t phase = 0; phase < interp; ++phase) {
        for (size_t shift = 0; shift < ALIGN; ++shift) {
            for (size_t tap = 0; tap < PER_PHASE; ++tap) {
                // Each phase reversed, so it lines up with the history from oldest to newest.
                aligned[phase][shift][shift + tap] =
                    resampler_taps[phase + interp * (PER_PHASE - 1 - tap)];
            }
        }
    }
    return aligned;
}

// The doubled ring needs PADDED floats from the last aligned start, and each row must stay
// 16-byte aligned.
constexpr size_t HISTORY = (2 * PER_PHASE + PADDED + ALIGN - 1) / ALIGN * ALIGN;
static_assert((PER_PHASE - 1) / ALIGN * ALIGN + PADDED <= HISTORY);

}  // namespace resampler_detail

// Writable on purpose: on the ESP32-S3 the table then lives in internal RAM instead of flash,
// about 6.7 KB read 80 000 times per second.
alignas(16) inline resampler_detail::AlignedTaps resampler_aligned_taps =
    resampler_detail::make_aligned();

// Sequential dot product, the reference for every other implementation.
struct PlainDot {
    float operator()(const float *taps, const float *samples, size_t count) const
    {
        float sum = 0.0f;
        for (size_t i = 0; i < count; ++i) {
            sum += taps[i] * samples[i];
        }
        return sum;
    }
};

// Three-axis resampler state. Dot is a callable float(const float *taps, const float *samples,
// size_t count) with 16-byte aligned arguments and count divisible by 4; it is chosen per call,
// so a caller can switch between implementations at a session start without a virtual call.
// The history is 16-byte aligned for the SIMD dot product: allocate a Resampler on the heap
// only with an aligned allocator (heap_caps_aligned_alloc on the ESP32-S3).
class Resampler {
public:
    // Starts a new stream. first_input is the index of the next input sample in its session,
    // so a replay that starts in the middle of a recording produces the outputs of the same
    // phase as the device. Samples before the first one repeat it, so the filter starts
    // without a step.
    void reset(uint64_t first_input = 0)
    {
        pos_ = 0;
        inputs_ = first_input;
        // Smallest n with floor(8n / 3) >= first_input.
        outputs_ = (first_input * interp + decim - 1) / decim;
        next_input_ = outputs_ * decim / interp;
        phase_ = static_cast<uint32_t>(outputs_ * decim % interp);
        primed_ = false;
    }

    // Number of outputs produced so far, counted from the session start.
    uint64_t outputs() const
    {
        return outputs_;
    }
    uint64_t inputs() const
    {
        return inputs_;
    }

    // Adds one input sample per axis. Returns true and writes the output (in input units)
    // when this input completes an output sample.
    template <typename Dot>
    bool push(const std::array<float, 3> &xyz, std::array<float, 3> &output, Dot &&dot)
    {
        using namespace resampler_detail;
        if (!primed_) {
            for (size_t axis = 0; axis < xyz.size(); ++axis) {
                history_[axis].fill(xyz[axis]);
            }
            primed_ = true;
        }
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            history_[axis][pos_] = xyz[axis];
            history_[axis][pos_ + PER_PHASE] = xyz[axis];
        }
        pos_ = pos_ + 1 == PER_PHASE ? 0 : pos_ + 1;

        // next_input_ is floor(8n / 3) and phase_ is 8n mod 3 of the next output n. They are
        // carried along, because 64-bit divisions are emulated on the ESP32-S3.
        if (next_input_ != inputs_++) {
            return false;
        }
        const size_t phase = phase_;
        phase_ += decim % interp;
        next_input_ += decim / interp + (phase_ >= interp ? 1 : 0);
        phase_ -= phase_ >= interp ? interp : 0;
        const size_t shift = pos_ % ALIGN;
        const float *taps = resampler_aligned_taps[phase][shift].data();
        for (size_t axis = 0; axis < xyz.size(); ++axis) {
            output[axis] = dot(taps, history_[axis].data() + pos_ - shift, PADDED);
        }
        ++outputs_;
        return true;
    }

private:
    // Doubled ring per axis: the newest PER_PHASE samples are always contiguous at
    // history_[pos_].
    alignas(16) std::array<std::array<float, resampler_detail::HISTORY>, 3> history_{};
    size_t pos_ = 0;
    uint64_t inputs_ = 0;
    uint64_t outputs_ = 0;
    uint64_t next_input_ = 0;
    uint32_t phase_ = 0;
    bool primed_ = false;
};

}  // namespace processing
