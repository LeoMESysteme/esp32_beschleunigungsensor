#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace monitor {

inline constexpr uint32_t impact_sample_rate = 10000;

struct Impact {
    uint64_t sample;
    float strength;
    uint8_t axis;
};

class ImpactDetector {
public:
    static constexpr uint32_t max_delay = 252;  // sample indices, including the filter delay
    bool push(const std::array<float, 3> &value, uint64_t sample, float threshold, Impact &impact);

private:
    std::array<float, 3> previous_{};
    std::array<float, 3> earlier_{};
    Impact candidate_{};
    uint64_t first_crossing_{};
    uint64_t last_crossing_{};
    float strength_energy_{};
    unsigned history_{};
    bool pending_{};
};

enum class ImpactKind : uint8_t { training, expected, extra, strength_observation, strength_alarm };

struct RhythmStatus {
    uint64_t last_extra{};
    uint64_t last_missing{};
    uint32_t normal{};
    uint32_t extra{};
    uint32_t missing{};
    uint32_t strength_observations{};
    uint32_t strength_alarms{};
    uint32_t extra_incidents{};
    float period_ms{};
    float tolerance_ms{};
    uint16_t learning_impacts{};
    bool accepted{};
    bool acceptance_rejected{};
    bool extra_open{};
};

class ImpactRhythm {
public:
    bool accept(uint64_t sample);  // freeze the measured reference, once per calibration
    void advance(uint64_t sample);
    ImpactKind observe(const Impact &impact);
    const RhythmStatus &status() const
    {
        return status_;
    }

private:
    static constexpr size_t training_capacity = 64;
    std::array<Impact, training_capacity> training_{};
    size_t training_next_{};
    RhythmStatus status_{};
    uint64_t last_clean_{};
    double next_expected_{};
    double reference_period_{};
    double period_{};
    double reference_width_{};
    double width_{};
    double reference_strength_{};
    double strength_{};
    double strength_width_{};
    uint8_t strength_streak_{};
};

}  // namespace monitor
