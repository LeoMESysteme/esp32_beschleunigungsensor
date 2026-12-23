#include "signal_check.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

namespace signal_check {
namespace {

// |count| >= clip_level * 32768, rounded up to whole counts.
constexpr int32_t clip_counts = static_cast<int32_t>(clip_level * 32'768.0) + 1;
static_assert(clip_counts == 32'113);

}  // namespace

void AxisCheck::begin()
{
    sum_ = squares_ = 0;
    samples_ = clipped_ = run_ = longest_run_ = in_block_ = block_ = 0;
}

void AxisCheck::add(const int16_t *counts, size_t length, size_t stride)
{
    length = std::min<size_t>(length, max_samples - samples_);
    while (length > 0) {
        // Up to the end of the running block, with everything in local variables: this runs for
        // every sensor sample and axis.
        const auto part =
            static_cast<uint32_t>(std::min<size_t>(length, block_samples - in_block_));
        Block block = in_block_ == 0 ? Block{*counts, *counts} : blocks_[block_];
        int32_t low = block.min;
        int32_t high = block.max;
        int32_t sum = 0;  // at most 1,333 values of 16 bits
        int64_t squares = 0;
        uint32_t clipped = 0;
        uint32_t run = run_;
        uint32_t longest = longest_run_;
        // No count has this value, so the very first sample starts a run.
        int32_t previous = samples_ > 0 ? previous_ : INT32_MAX;
        for (uint32_t i = 0; i < part; ++i, counts += stride) {
            const int32_t value = *counts;
            sum += value;
            squares += value * value;
            clipped += value >= clip_counts || value <= -clip_counts;
            run = value == previous ? run + 1 : 1;
            longest = std::max(longest, run);
            previous = value;
            low = std::min(low, value);
            high = std::max(high, value);
        }
        blocks_[block_] = {static_cast<int16_t>(low), static_cast<int16_t>(high)};
        sum_ += sum;
        squares_ += squares;
        clipped_ += clipped;
        run_ = run;
        longest_run_ = longest;
        previous_ = static_cast<int16_t>(previous);
        samples_ += part;
        in_block_ += part;
        length -= part;
        if (in_block_ == block_samples) {
            in_block_ = 0;
            ++block_;
        }
    }
}

Report AxisCheck::finish(double reference_rms_counts) const
{
    Report report;
    report.samples = samples_;
    report.clipped = clipped_;
    report.longest_run = longest_run_ > 1 ? longest_run_ : 0;
    if (samples_ < min_samples) {
        report.problems = problem::too_short;
        return report;
    }
    if (longest_run_ == samples_) {
        report.problems = problem::flat;
        return report;
    }
    const double n = samples_;
    const double mean = static_cast<double>(sum_) / n;
    report.rms_counts = std::sqrt(static_cast<double>(squares_) / n - mean * mean);
    if (clipped_ / n > clip_share) {
        report.problems |= problem::clipped;
    }
    if (longest_run_ >= dropout_samples) {
        report.problems |= problem::dropout;
    }
    if (reference_rms_counts > 0.0 && report.rms_counts < low_ratio * reference_rms_counts) {
        report.problems |= problem::low_level;
    }

    // Whole blocks only. The extremes give the exact peak around the mean, which is known
    // only now.
    report.blocks = block_;
    if (block_ < min_knock_blocks) {
        return report;
    }
    const auto peak = [&](uint32_t i) {
        return std::max(blocks_[i].max - mean, mean - blocks_[i].min);
    };
    // Float keeps the stack small and is exact enough for the median.
    std::array<float, max_blocks> peaks;
    double top = 0.0;
    for (uint32_t i = 0; i < block_; ++i) {
        peaks[i] = static_cast<float>(peak(i));
        top = std::max(top, peak(i));
    }
    std::sort(peaks.begin(), peaks.begin() + block_);
    const double median = (static_cast<double>(peaks[(block_ - 1) / 2]) + peaks[block_ / 2]) / 2.0;
    report.peak_ratio = median > 0.0 ? top / median : std::numeric_limits<double>::infinity();
    report.blocks = 0;
    for (uint32_t i = 0; i < block_; ++i) {
        report.blocks += peak(i) >= top / 2.0;
    }
    if (report.peak_ratio > knock_ratio && report.blocks <= knock_blocks) {
        report.problems |= problem::knock;
    }
    return report;
}

const char *problem_text(uint8_t bit)
{
    switch (bit) {
        case problem::too_short:
            return "signal: invalid samples";
        case problem::flat:
            return "signal: flat";
        case problem::clipped:
            return "signal: clipped";
        case problem::dropout:
            return "signal: dropout";
        case problem::low_level:
            return "signal: far below the learned level";
        case problem::knock:
            return "signal: single knock";
        default:
            return "";
    }
}

}  // namespace signal_check
