#include "signal_check.hpp"

#include <algorithm>
#include <cmath>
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

void AxisCheck::add(int16_t count)
{
    if (samples_ == max_samples) {
        return;
    }
    const int32_t value = count;
    sum_ += value;
    squares_ += value * value;
    clipped_ += value >= clip_counts || value <= -clip_counts;

    run_ = samples_ > 0 && count == previous_ ? run_ + 1 : 1;
    longest_run_ = std::max(longest_run_, run_);
    previous_ = count;
    ++samples_;

    Block &block = blocks_[block_];
    if (in_block_ == 0) {
        block = {count, count};
    } else {
        block.min = std::min(block.min, count);
        block.max = std::max(block.max, count);
    }
    if (++in_block_ == block_samples) {
        in_block_ = 0;
        ++block_;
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
