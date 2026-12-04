#include "impact_rhythm.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <limits>
#include <numbers>
#include <random>
#include <string_view>
#include <vector>

namespace {

using Sample = std::array<float, 3>;
using monitor::Impact;
using monitor::ImpactDetector;
using monitor::ImpactKind;
using monitor::ImpactRhythm;

constexpr uint64_t rate = monitor::impact_sample_rate;
constexpr uint64_t calibration = 300 * rate;
constexpr uint64_t enable_extra = 900 * rate;
constexpr uint64_t end = enable_extra + 24 * 3600 * rate;
constexpr uint64_t pulse_period = 3 * rate;
constexpr float threshold = 0.80f;  // above the largest noise peak of the first 30 s
constexpr size_t calibration_background = 30 * rate;
constexpr size_t quiet_holdout = 15 * rate;

class PulseTrain {
public:
    PulseTrain(uint64_t first, unsigned seed) : rng_(seed), nominal_(first)
    {
        schedule();
        for (size_t i = 0; i < shape_.size(); ++i) {
            const double seconds = static_cast<double>(i) / rate;
            shape_[i] = static_cast<float>(std::sin(4000 * std::numbers::pi * seconds) *
                                           std::exp(-seconds / 0.00125));
        }
    }

    float at(uint64_t sample)
    {
        if (sample == next_) {
            last_ = sample;
            amplitude_ = amplitude_distribution_(rng_);
            nominal_ += pulse_period;
            schedule();
        }
        return sample - last_ < shape_.size() && sample >= last_
                   ? amplitude_ * shape_[sample - last_]
                   : 0.0f;
    }

    bool near(uint64_t sample) const
    {
        return sample >= last_ && sample - last_ <= 20;
    }

private:
    void schedule()
    {
        next_ = static_cast<uint64_t>(static_cast<int64_t>(nominal_) + jitter_(rng_));
    }

    std::mt19937 rng_;
    std::uniform_int_distribution<int> jitter_{-50, 50};
    std::uniform_real_distribution<float> amplitude_distribution_{0.94f, 1.06f};
    uint64_t nominal_;
    uint64_t next_{};
    uint64_t last_ = std::numeric_limits<uint64_t>::max();
    float amplitude_{};
    std::array<float, 60> shape_{};
};

std::vector<Sample> read_background(const char *path)
{
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    if (!input) {
        return {};
    }
    const auto bytes = static_cast<std::streamoff>(input.tellg());
    if (bytes <= 0 || bytes % sizeof(Sample) != 0) {
        return {};
    }
    std::vector<Sample> samples(static_cast<size_t>(bytes) / sizeof(Sample));
    input.seekg(0);
    if (!input.read(reinterpret_cast<char *>(samples.data()), bytes)) {
        return {};
    }
    return samples;
}

bool replay(const std::vector<Sample> &background, bool full_holdout)
{
    ImpactDetector background_detector;
    Impact impact{};
    std::vector<uint64_t> measured_impacts;
    for (size_t i = 0; i < background.size(); ++i) {
        if (background_detector.push(background[i], i, threshold, impact)) {
            measured_impacts.push_back(impact.sample);
        }
    }
    const size_t holdout_size =
        full_holdout ? background.size() - calibration_background : quiet_holdout;

    PulseTrain normal(rate, 20261204);
    PulseTrain added(enable_extra + rate + 12000, 20261205);
    ImpactDetector detector;
    ImpactRhythm rhythm;
    size_t cursor = 0;
    unsigned training = 0;
    unsigned normal_assigned = 0;
    unsigned true_extra = 0;
    unsigned last_hour = 0;
    unsigned recorded_extra = 0;
    unsigned wrong_extra = 0;
    for (uint64_t sample = 0; sample < end; ++sample) {
        if (sample == calibration) {
            if (!rhythm.accept(sample)) {
                std::fprintf(stderr, "reference rejected after %u detected training impacts\n",
                             training);
                return false;
            }
            cursor = 0;
        }
        const bool learning = sample < calibration;
        Sample value = background[(learning ? 0 : calibration_background) + cursor];
        if (++cursor == (learning ? calibration_background : holdout_size)) {
            cursor = 0;
        }
        value[0] += normal.at(sample) + added.at(sample);
        if (detector.push(value, sample, threshold, impact)) {
            const auto kind = rhythm.observe(impact);
            if (kind == ImpactKind::training) {
                ++training;
            } else if (kind == ImpactKind::extra) {
                if (added.near(impact.sample)) {
                    ++true_extra;
                    last_hour += impact.sample >= end - 3600 * rate;
                } else if (impact.sample >= calibration) {
                    const uint64_t source =
                        calibration_background + (impact.sample - calibration) % holdout_size;
                    const bool measured = std::any_of(
                        measured_impacts.begin(), measured_impacts.end(),
                        [&](uint64_t peak) { return peak + 20 >= source && peak <= source + 20; });
                    if (measured) {
                        ++recorded_extra;
                    } else {
                        ++wrong_extra;
                    }
                }
            } else if (normal.near(impact.sample)) {
                ++normal_assigned;
            }
        }
        if (sample % 25 == 0 && sample >= ImpactDetector::max_delay) {
            rhythm.advance(sample - ImpactDetector::max_delay);
        }
    }
    const auto &status = rhythm.status();
    std::printf(
        "{\"sensor_background_samples\":%zu,\"holdout_samples\":%zu,\"sensor_only_impacts\":%zu,"
        "\"samples_replayed\":%llu,\"training_impacts\":%u,\"normal_assigned\":%u,"
        "\"true_extra\":%u,\"extra_in_last_hour\":%u,\"recorded_extra\":%u,\"false_extra\":%u,"
        "\"missing\":%u,\"strength_observations\":%u,\"strength_alarms\":%u,"
        "\"extra_incidents\":%u,\"extra_open\":%s}\n",
        background.size(), holdout_size, measured_impacts.size(),
        static_cast<unsigned long long>(end), training, normal_assigned, true_extra, last_hour,
        recorded_extra, wrong_extra, status.missing, status.strength_observations,
        status.strength_alarms, status.extra_incidents, status.extra_open ? "true" : "false");
    if (full_holdout) {
        return training == 100 && true_extra >= 28512 && last_hour >= 1188 && status.extra_open;
    }
    return training == 100 && normal_assigned == 29000 && true_extra == 28800 &&
           last_hour == 1200 && recorded_extra == 0 && wrong_extra == 0 && status.missing == 0 &&
           status.strength_alarms == 0 && status.extra_incidents == 1 && status.extra_open;
}

}  // namespace

int main(int argc, char **argv)
{
    const bool full_holdout = argc == 3 && std::string_view(argv[2]) == "--full-holdout";
    const auto samples =
        argc == 2 || full_holdout ? read_background(argv[1]) : std::vector<Sample>{};
    if (samples.size() < calibration_background + quiet_holdout) {
        std::fputs("Provide at least 45 s of interleaved little-endian 10 kHz XYZ floats.\n",
                   stderr);
        return 2;
    }
    return replay(samples, full_holdout) ? 0 : 1;
}
