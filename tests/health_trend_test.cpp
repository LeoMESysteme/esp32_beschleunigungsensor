#include <algorithm>
#include <bit>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <limits>
#include <string>
#include <vector>

#include "health_trend.hpp"

namespace {

using namespace health_trend;

constexpr Provenance provenance{4, 1, 1, 7};
constexpr uint32_t revision = 42;
constexpr uint64_t epoch = 0x1'0000'0002;

struct Segment {
    uint32_t count;
    Window first;
    Values slope;
};

struct ExpectedNotice {
    size_t channel;
    int direction;
    unsigned causes;
    uint32_t start;
    int end;
    float change;
};

float read_float(std::istream &input)
{
    uint32_t word = 0;
    assert(input >> word);
    return std::bit_cast<float>(word);
}

Segment read_segment(std::istream &input)
{
    Segment segment{};
    unsigned quality = 0;
    assert(input >> segment.count >> quality);
    segment.first.quality = static_cast<Quality>(quality);
    for (float &value : segment.first.values)
        value = read_float(input);
    for (float &value : segment.slope)
        value = read_float(input);
    return segment;
}

Window window_at(const Segment &segment, uint32_t index)
{
    auto window = segment.first;
    for (size_t channel = 0; channel < channels; ++channel) {
        const float delta = segment.slope[channel] * static_cast<float>(index);
        window.values[channel] += delta;
    }
    return window;
}

void check_notice(const Notice &notice, uint32_t number, const ExpectedNotice &expected)
{
    assert(notice.window == number);
    assert(notice.start_window == expected.start);
    assert(notice.channel == expected.channel);
    assert(static_cast<int>(notice.direction) == expected.direction);
    assert(notice.causes == expected.causes);
    assert(std::abs(notice.change - expected.change) < 1e-6f);
}

uint32_t mix_trend(uint32_t hash, const Trend &state)
{
    const std::array words{static_cast<uint32_t>(state.accumulator),
                           static_cast<uint32_t>(state.up), static_cast<uint32_t>(state.down),
                           state.up_windows, state.down_windows};
    for (uint32_t word : words)
        hash = (hash ^ word) * 16777619u;
    return hash;
}

void check_fixture(std::istream &input)
{
    size_t segments = 0;
    uint32_t repeats = 0;
    assert(input >> segments >> repeats);
    std::vector<Window> cycle;
    for (size_t i = 0; i < segments; ++i) {
        const auto segment = read_segment(input);
        for (uint32_t j = 0; j < segment.count; ++j)
            cycle.push_back(window_at(segment, j));
    }
    std::vector<Window> learned;
    for (uint32_t i = 0; i < repeats; ++i)
        learned.insert(learned.end(), cycle.begin(), cycle.end());
    std::vector<float> scratch(learned.size());

    Reference reference{};
    assert(fit_reference(learned, scratch, provenance, revision, {}, reference));
    assert(reference.learned_windows == learned.size());
    for (const auto &channel : reference.channel) {
        assert(channel.center == read_float(input));
        assert(channel.spread == read_float(input));
        assert(channel.lo == read_float(input));
        assert(channel.hi == read_float(input));
        assert(channel.scale == read_float(input));
        assert(1.0f / channel.scale == read_float(input));
        int32_t bias = 0;
        assert(input >> bias);
        assert(channel.bias == bias);
    }

    size_t cases = 0;
    assert(input >> cases);
    for (size_t c = 0; c < cases; ++c) {
        std::string name;
        uint32_t restart = 0;
        assert(input >> name >> segments >> restart);
        std::vector<Segment> steps;
        for (size_t i = 0; i < segments; ++i)
            steps.push_back(read_segment(input));

        uint32_t expected_hash = 0;
        size_t notice_count = 0;
        assert(input >> expected_hash >> notice_count);
        std::vector<ExpectedNotice> expected(notice_count);
        for (auto &row : expected)
            assert(input >> row.channel >> row.direction >> row.causes >> row.start >> row.end >>
                   row.change);

        Detector detector(provenance);
        assert(detector.approve(reference));
        ReferenceBytes original{};
        assert(detector.save_reference(original));
        uint32_t signature = 2166136261u;
        uint32_t number = 0;
        size_t starts = 0, ends = 0;
        for (const auto &segment : steps) {
            for (uint32_t i = 0; i < segment.count; ++i, ++number) {
                if (restart != 0 && number == restart) {
                    CheckpointBytes checkpoint{};
                    assert(detector.save_checkpoint(checkpoint, {epoch, number - 1}));
                    Detector restored(provenance);
                    assert(restored.load_reference(original));
                    uint32_t last_window = 0;
                    assert(restored.load_checkpoint(checkpoint, epoch, last_window));
                    assert(last_window == number - 1);
                    CheckpointBytes roundtrip{};
                    assert(restored.save_checkpoint(roundtrip, {epoch, last_window}));
                    assert(roundtrip == checkpoint);
                    detector = restored;
                }
                const auto notices = detector.step(window_at(segment, i), number);
                for (const auto &notice : notices) {
                    if (notice.edge == Edge::start) {
                        assert(starts < expected.size());
                        assert(number == expected[starts].start);
                        check_notice(notice, number, expected[starts++]);
                    } else {
                        const auto match = std::find_if(
                            expected.begin(), expected.end(), [&](const ExpectedNotice &entry) {
                                return entry.channel == notice.channel &&
                                       entry.start == notice.start_window;
                            });
                        assert(match != expected.end());
                        assert(match->end >= 0 && number == static_cast<uint32_t>(match->end));
                        check_notice(notice, number, *match);
                        ++ends;
                    }
                }
                for (const auto &channel : detector.trend())
                    signature = mix_trend(signature, channel);
            }
        }
        assert(starts == expected.size());
        assert(static_cast<std::ptrdiff_t>(ends) ==
               std::count_if(expected.begin(), expected.end(),
                             [](const ExpectedNotice &entry) { return entry.end >= 0; }));
        assert(signature == expected_hash);
        ReferenceBytes after{};
        assert(detector.save_reference(after));
        assert(original == after);
    }
    std::string extra;
    assert(!(input >> extra));
}

Window constant(float value)
{
    Window window{};
    window.values.fill(value);
    return window;
}

Reference simple_reference(const Parameters &parameters = {}, float value = 1.0f)
{
    std::array<Window, min_learned> windows;
    windows.fill(constant(value));
    std::array<float, min_learned> scratch{};
    Reference reference{};
    assert(fit_reference(windows, scratch, provenance, revision, parameters, reference));
    return reference;
}

void check_approval_and_quality()
{
    const auto normal = constant(1.0f);
    const auto rise = constant(1.3f);
    auto gap = constant(100.0f);
    gap.quality = Quality::gap;
    auto saturated = gap;
    saturated.quality = Quality::saturation;
    auto error = gap;
    error.quality = Quality::capture_error;
    auto nonfinite = constant(100.0f);
    nonfinite.values.back() = std::numeric_limits<float>::infinity();

    const auto reference = simple_reference();
    std::vector<Window> learning(min_learned - 1, normal);
    learning.insert(learning.end(), {gap, saturated, error, nonfinite});
    std::array<float, min_learned> scratch{};
    Reference candidate{};
    assert(!fit_reference(learning, scratch, provenance, revision, {}, candidate));
    learning.push_back(normal);
    assert(fit_reference(learning, scratch, provenance, revision, {}, candidate));
    assert(candidate.learned_windows == min_learned);
    assert(!fit_reference(learning, std::span{scratch}.first(min_learned - 1), provenance, revision,
                          {}, candidate));

    Detector detector(provenance);
    assert(detector.reference() == nullptr);
    for (uint32_t i = 0; i < 80; ++i)
        assert(detector.step(rise, i).empty());
    assert(detector.trend()[0].accumulator == 0);

    assert(detector.approve(candidate));
    Detector clean(provenance);
    assert(clean.approve(reference));
    ReferenceBytes approved{}, expected{};
    assert(detector.save_reference(approved) && clean.save_reference(expected));
    assert(approved == expected);
    assert(detector.step(rise, 80).empty());
    CheckpointBytes before{}, after{};
    constexpr CheckpointPosition position{epoch, 80};
    uint32_t last_window = 0;
    assert(detector.save_checkpoint(before, position));
    for (const auto &invalid : {gap, saturated, error}) {
        assert(detector.step(invalid, 81).empty());
        assert(detector.save_checkpoint(after, position));
        assert(after == before);
    }

    const std::array mismatched{Provenance{8, 1, 1, 7}, Provenance{4, 2, 1, 7},
                                Provenance{4, 1, 2, 7}, Provenance{4, 1, 1, 8}};
    for (auto current : mismatched) {
        Detector mismatch(current);
        assert(!mismatch.approve(reference));
        assert(!mismatch.load_reference(approved));
        assert(!mismatch.load_checkpoint(before, epoch, last_window));
        assert(mismatch.step(rise, 0).empty());
    }
    detector.set_provenance(provenance);
    assert(detector.save_checkpoint(after, position) && after == before);
    detector.set_provenance(mismatched.front());
    detector.set_provenance(provenance);
    assert(detector.reference() == nullptr);
    assert(detector.load_reference(approved));
    assert(detector.trend()[0].accumulator == 0);

    assert(!detector.load_reference(std::span{approved}.first(approved.size() - 1)));
    approved[4] ^= 1;  // format version
    assert(!detector.load_reference(approved));
    assert(
        !detector.load_checkpoint(std::span{before}.first(before.size() - 1), epoch, last_window));
    assert(detector.reference()->revision == revision);
    detector.discard();
    assert(detector.reference() == nullptr);
    assert(detector.trend()[0].accumulator == 0);
}

void check_corruption(auto bytes, auto load)
{
    for (auto &byte : bytes) {
        for (unsigned bit = 0; bit < 8; ++bit) {
            const auto mask = static_cast<uint8_t>(1u << bit);
            byte ^= mask;
            assert(!load(bytes));
            byte ^= mask;
        }
    }
}

void check_record_integrity()
{
    Detector detector(provenance);
    assert(detector.approve(simple_reference()));
    ReferenceBytes approved{};
    assert(detector.save_reference(approved));
    assert(detector.load_reference(approved));
    check_corruption(approved, [&](const auto &bytes) { return detector.load_reference(bytes); });
    ReferenceBytes after{};
    assert(detector.save_reference(after) && after == approved);

    assert(detector.step(constant(1.3f), 5).empty());
    CheckpointBytes checkpoint{};
    assert(detector.save_checkpoint(checkpoint, {epoch, 5}));
    uint32_t last_window = 0;
    assert(detector.load_checkpoint(checkpoint, epoch, last_window));
    assert(last_window == 5);
    check_corruption(checkpoint, [&](const auto &bytes) {
        return detector.load_checkpoint(bytes, epoch, last_window);
    });
    assert(last_window == 5);
    assert(detector.save_reference(after) && after == approved);
    assert(approved[4] == 2 && checkpoint[4] == 2);
}

void check_checkpoint_identity()
{
    const auto previous = simple_reference();
    Detector detector(provenance);
    assert(detector.approve(previous));
    const auto rise = constant(1.3f);
    assert(detector.step(rise, 87).empty());
    CheckpointBytes checkpoint{};
    assert(detector.save_checkpoint(checkpoint, {epoch, 87}));

    uint32_t last_window = 0;
    Detector empty(provenance);
    assert(!empty.load_checkpoint(checkpoint, epoch, last_window));
    assert(empty.reference() == nullptr && last_window == 0);

    const uint64_t other_epoch = epoch + (uint64_t{1} << 32);
    assert(!detector.load_checkpoint(checkpoint, other_epoch, last_window));
    assert(detector.trend()[0].accumulator == 0);
    assert(detector.reference()->revision == revision && last_window == 0);

    assert(detector.load_checkpoint(checkpoint, epoch, last_window));
    assert(last_window == 87 && detector.trend()[0].accumulator != 0);

    auto current = simple_reference({}, 2.0f);
    ++current.revision;
    assert(detector.approve(current));
    assert(detector.step(constant(2.6f), 88).empty());
    assert(detector.trend()[0].accumulator != 0);
    assert(!detector.load_checkpoint(checkpoint, epoch, last_window));
    assert(detector.reference()->revision == current.revision);
    assert(detector.reference()->channel[0].center == 2.0f);
    assert(detector.trend()[0].accumulator == 0 && last_window == 87);
}

void check_feature_scales()
{
    Parameters parameters{};
    parameters.scale_rel = {0.125f, 0.25f, 0.5f};
    const auto reference = simple_reference(parameters, 16.0f);
    const std::array expected_scales{2.0f, 4.0f, 8.0f};
    const std::array expected_accumulators{160, 80, 40};
    Detector detector(provenance);
    assert(detector.approve(reference));
    ReferenceBytes approved{};
    assert(detector.save_reference(approved));
    Detector restored(provenance);
    assert(restored.load_reference(approved));
    assert(restored.reference()->parameters.scale_rel == parameters.scale_rel);
    assert(restored.step(constant(17.25f), 0).empty());
    const auto trend = restored.trend();
    for (size_t channel = 0; channel < channels; ++channel) {
        const auto feature = channel % expected_scales.size();
        assert(restored.reference()->channel[channel].scale == expected_scales[feature]);
        assert(trend[channel].accumulator == expected_accumulators[feature]);
    }

    auto invalid = reference;
    invalid.parameters.scale_rel[0] = -0.1f;
    assert(!restored.approve(invalid));
    invalid.parameters.scale_rel[0] = std::numeric_limits<float>::quiet_NaN();
    assert(!restored.approve(invalid));
}

void check_nonfinite_channel()
{
    Detector detector(provenance);
    assert(detector.approve(simple_reference()));
    const auto rise = constant(1.3f);
    for (uint32_t number = 0; number < 59; ++number)
        assert(detector.step(rise, number).empty());

    auto missing = rise;
    missing.values.back() = std::numeric_limits<float>::quiet_NaN();
    const auto before = detector.trend().back();
    const auto start = detector.step(missing, 59);
    assert(start.size() == channels - 1 && start.front().channel == 0);
    const auto after = detector.trend().back();
    assert(after.accumulator == before.accumulator && after.up == before.up &&
           after.down == before.down && after.up_windows == before.up_windows &&
           after.down_windows == before.down_windows);

    const auto resumed = detector.step(rise, 60);
    assert(resumed.size() == 1 && resumed.front().channel == channels - 1);
    assert(resumed.front().start_window == 60);
}

void check_quantisation()
{
    Detector detector(provenance);
    assert(detector.approve(simple_reference({}, 20.0f)));  // Scale and inverse are both 1.
    const std::array offsets{2.5f, 3.5f, -2.5f, -3.5f, 100000.0f, -100000.0f, 0.0f, 0.0f, 0.0f};
    const std::array expected{2, 4, -2, -4, 2048, -2048, 0, 0, 0};
    Window window{};
    for (size_t c = 0; c < channels; ++c)
        window.values[c] = 20.0f + offsets[c] / q8;
    assert(detector.step(window, 0).empty());
    const auto trend = detector.trend();
    for (size_t c = 0; c < channels; ++c)
        assert(trend[c].accumulator == expected[c]);
}

void check_configuration()
{
    Parameters parameters{};
    parameters.cusum_h = 256;
    parameters.minimum_windows = 3;
    parameters.falls = false;
    Detector detector(provenance);
    assert(detector.approve(simple_reference(parameters)));
    const auto rise = constant(1.3f);
    // The first window crosses the CUSUM threshold. A gap pauses the minimum duration.
    assert(detector.step(rise, 0).empty());
    assert(detector.step(rise, 1).empty());
    auto gap = rise;
    gap.quality = Quality::gap;
    assert(detector.step(gap, 2).empty());
    CheckpointBytes checkpoint{};
    assert(detector.save_checkpoint(checkpoint, {epoch, 2}));
    Detector resumed(provenance);
    assert(resumed.approve(*detector.reference()));
    uint32_t last_window = 0;
    assert(resumed.load_checkpoint(checkpoint, epoch, last_window));
    assert(last_window == 2);
    const auto start = resumed.step(rise, 3);
    assert(start.size() == channels);
    assert(start.front().edge == Edge::start && start.front().start_window == 3);
    const auto end = resumed.step(constant(1.0f), 4);
    assert(end.size() == channels && end.front().edge == Edge::end);

    detector.reset_trend();
    const auto fall = constant(0.7f);
    for (uint32_t i = 0; i < 60; ++i)
        assert(detector.step(fall, i).empty());
    assert(detector.trend()[0].down > 0);

    auto invalid = *detector.reference();
    invalid.parameters.ewma_shift = 32;
    assert(!detector.approve(invalid));
    assert(detector.reference()->parameters.ewma_shift == parameters.ewma_shift);

    // Derived scale for a zero center is finite. A relative change has no denominator.
    parameters.minimum_windows = 1;
    assert(detector.approve(simple_reference(parameters, 0.0f)));
    const auto extreme = detector.step(constant(std::numeric_limits<float>::max()), 0);
    assert(extreme.size() == channels && std::isnan(extreme.front().change));
}

}  // namespace

int main(int argc, char **argv)
{
    assert(argc == 2);
    std::ifstream input(argv[1]);
    assert(input);
    check_fixture(input);
    check_approval_and_quality();
    check_record_integrity();
    check_checkpoint_identity();
    check_feature_scales();
    check_nonfinite_channel();
    check_quantisation();
    check_configuration();
}
