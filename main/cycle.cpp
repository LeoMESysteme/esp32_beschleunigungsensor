#include "cycle.hpp"

#include <algorithm>
#include <bit>
#include <cmath>

#ifdef ESP_PLATFORM
#include "dsp_dot.hpp"
#endif

namespace cycle {
namespace {

constexpr double output_rate_hz = 10000.0;

// The SIMD sum of the node differs from the plain one in the last bits, as in processing.cpp.
#ifdef ESP_PLATFORM
using Dot = processing::DspDot;
#else
using Dot = processing::PlainDot;
#endif

}  // namespace

Processor::Processor(const Config &config)
    : config_(config),
      welch_(config.fft_size, config.fft_size / 2, fft_block_),
      velocity_welch_(config.velocity_fft_size, config.velocity_fft_size / 2, fft_block_)
{}

void Processor::begin(float m_s2_per_count, uint64_t first_input)
{
    scale_ = m_s2_per_count;
    resampler_.reset(first_input);
    welch_.reset();
    velocity_welch_.reset();
    window_first_ = resampler_.outputs() + config_.preroll_outputs;
    in_window_ = 0;
    clipped_ = 0;
    for (auto &axis : signal_) {
        axis.begin();
    }
}

void Processor::push_output(const std::array<float, 3> &value)
{
    // The resampler has already counted this output.
    const uint64_t index = resampler_.outputs() - 1;
    if (index < window_first_ || complete()) {
        return;
    }
    for (size_t axis = 0; axis < value.size(); ++axis) {
        if (in_window_ == 0) {
            moments_[axis].begin(value[axis]);
        }
        moments_[axis].add(value[axis]);
        if (kept_[axis] != nullptr) {
            kept_[axis][in_window_] = value[axis] * kept_scale_;
        }
    }
    ++in_window_;
    welch_.push(value, in_window_);
    velocity_welch_.push(value, in_window_);
}

void Processor::feed(const std::array<int16_t, 3> *samples, size_t count)
{
    size_t first = count;  // sensor sample that completes the window's first output
    size_t i = 0;
    for (; i < count && !complete(); ++i) {
        if (first == count && resampler_.outputs() >= window_first_) {
            first = i;
        }
        const std::array<float, 3> xyz{static_cast<float>(samples[i][0]),
                                       static_cast<float>(samples[i][1]),
                                       static_cast<float>(samples[i][2])};
        std::array<float, 3> output;
        if (!resampler_.push(xyz, output, Dot{})) {
            continue;
        }
        for (auto &value : output) {
            value *= scale_;
        }
        push_output(output);
    }
    if (first < i) {
        for (size_t axis = 0; axis < signal_.size(); ++axis) {
            signal_[axis].add(samples[first].data() + axis, i - first, 3);
        }
        for (size_t k = first; k < i; ++k) {
            clipped_ += std::any_of(samples[k].begin(), samples[k].end(), [](int16_t raw) {
                return raw == INT16_MIN || raw == INT16_MAX;
            });
        }
    }
    for (auto &moments : moments_) {
        moments.flush();
    }
}

void Processor::feed_bytes(const uint8_t *bytes, size_t samples)
{
    std::array<std::array<int16_t, 3>, 64> block;
    while (samples > 0) {
        const size_t count = std::min(samples, block.size());
        for (size_t i = 0; i < count; ++i) {
            for (size_t axis = 0; axis < 3; ++axis) {
                const uint8_t *p = bytes + 6 * i + 2 * axis;
                block[i][axis] = std::bit_cast<int16_t>(static_cast<uint16_t>(p[0] | (p[1] << 8)));
            }
        }
        feed(block.data(), count);
        bytes += 6 * count;
        samples -= count;
    }
}

void Processor::finish(Result &out) const
{
    out.first_index = window_first_;
    out.window_samples = in_window_;
    out.fft_size = config_.fft_size;
    out.velocity_fft_size = config_.velocity_fft_size;
    out.algorithm = algorithm_revision;
    out.segments = welch_.segments();
    out.clipped_samples = static_cast<uint16_t>(std::min<uint32_t>(clipped_, 0xFFFF));
    if (clipped_ > 0) {
        out.quality |= quality::saturation;
    }
    if (!complete()) {
        out.flags |= flag::window_short;
    }

    const size_t velocity_first =
        processing::edge_bin(config_.velocity_low_hz, config_.velocity_fft_size, output_rate_hz);
    const size_t velocity_end =
        processing::edge_bin(config_.velocity_high_hz, config_.velocity_fft_size, output_rate_hz);
    for (size_t axis = 0; axis < out.axis.size(); ++axis) {
        AxisFeatures &features = out.axis[axis];
        if (in_window_ == 0) {
            features = {not_available,
                        not_available,
                        not_available,
                        not_available,
                        not_available,
                        not_available,
                        0,
                        not_available};
            continue;
        }
        processing::MomentAccumulator moments = moments_[axis];
        moments.flush();
        const processing::AxisStats stats = moments.finish(in_window_);
        features.mean = stats.mean;
        features.rms = stats.rms;
        features.peak = stats.peak;
        features.crest = stats.rms > 0 ? stats.peak / stats.rms : not_available;
        features.kurtosis = stats.kurtosis;
        if (velocity_welch_.segments() > 0) {
            const double v2 = velocity_welch_.velocity_mean_square(axis, velocity_first,
                                                                   velocity_end, output_rate_hz);
            features.velocity_rms_mm_s = static_cast<float>(std::sqrt(v2) * 1000.0);
        } else {
            features.velocity_rms_mm_s = not_available;
        }
        if (welch_.segments() > 0) {
            const size_t bin = welch_.strongest_bin(axis);
            features.strongest_bin = static_cast<uint16_t>(bin);
            features.strongest_amplitude = welch_.amplitude(axis, bin);
        } else {
            features.strongest_bin = 0;
            features.strongest_amplitude = not_available;
        }
    }

    out.bands = config_.bands;
    for (size_t axis = 0; axis < out.band_rms.size(); ++axis) {
        out.band_rms[axis].fill(not_available);
        if (welch_.segments() == 0) {
            continue;
        }
        for (size_t band = 0; band < config_.bands.count && band < max_bands; ++band) {
            const size_t first = processing::edge_bin(config_.bands.edges_hz[band],
                                                      config_.fft_size, output_rate_hz);
            const size_t end = processing::edge_bin(config_.bands.edges_hz[band + 1],
                                                    config_.fft_size, output_rate_hz);
            out.band_rms[axis][band] =
                static_cast<float>(std::sqrt(welch_.mean_square(axis, first, end)));
        }
    }
}

void mark_not_measured(Result &result, bool sensor_failed)
{
    result.window_samples = 0;
    result.flags &= static_cast<uint16_t>(~flag::window_short);
    result.quality = sensor_failed ? quality::capture_error : 0;
    result.clipped_samples = 0;
    result.segments = 0;
    for (AxisFeatures &axis : result.axis) {
        axis = {not_available,
                not_available,
                not_available,
                not_available,
                not_available,
                not_available,
                0,
                not_available};
    }
    result.deviation.fill(not_available);
    result.envelope_rms = not_available;
    result.repetition_hz = not_available;
    result.evidence = 0;
    result.verdict = 0;
    for (auto &axis : result.band_rms) {
        axis.fill(not_available);
    }
    result.bearing_count = 0;
}

}  // namespace cycle
