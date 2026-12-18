#include "envelope.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numbers>
#include <string>
#include <vector>

using envelope::Analyzer;
using envelope::Config;
using envelope::Evidence;
using envelope::Window;

namespace {

using Windows = std::vector<Window>;

void collect(const Window &window, void *context)
{
    static_cast<Windows *>(context)->push_back(window);
}

void feed(Analyzer &analyzer, std::span<const float> samples, uint64_t first, Windows &output,
          size_t block = 137)
{
    for (size_t i = 0; i < samples.size(); i += block) {
        analyzer.push(first + i, samples.subspan(i, std::min(block, samples.size() - i)), collect,
                      &output);
    }
}

float sine(double frequency, double seconds)
{
    return static_cast<float>(std::sin(2 * std::numbers::pi * frequency * seconds));
}

std::vector<float> modulated(float first_hz, float second_hz = 0)
{
    std::vector<float> samples(41'000);
    for (size_t i = 0; i < samples.size(); ++i) {
        const double seconds = static_cast<double>(i) / 10'000;
        samples[i] = (1 + 0.4F * sine(first_hz, seconds) + 0.25F * sine(second_hz, seconds)) *
                     sine(2700, seconds);
    }
    return samples;
}

void check_fixtures(const char *path)
{
    std::ifstream input(path);
    assert(input.is_open());
    std::string name;
    size_t rows = 0;
    while (input >> name) {
        ++rows;
        Config config;
        config.narrow[0] = {102, 108, 0.001F};
        if (name == "weak_line") {
            config.min_peak_rms = 0.025F;
        } else if (name == "alias") {
            config.min_peak_rms = 0.005F;
        }
        config.narrow[1] = {124, 132, 0.001F};
        float offset, carrier, other_carrier, carrier_scale, first_hz, first_depth, second_hz,
            second_depth;
        float expected_first, expected_second;
        int expected_evidence;
        assert(input >> config.carrier_low_hz >> config.carrier_high_hz >> offset >> carrier >>
               other_carrier >> carrier_scale >> first_hz >> first_depth >> second_hz >>
               second_depth >> expected_first >> expected_second >> expected_evidence);
        Analyzer analyzer;
        assert(analyzer.configure(config));
        std::vector<float> samples(31'000);
        for (size_t i = 0; i < samples.size(); ++i) {
            const double seconds = static_cast<double>(i) / 10'000;
            samples[i] = offset +
                         (1 + first_depth * sine(first_hz, seconds) +
                          second_depth * sine(second_hz, seconds)) *
                             sine(carrier, seconds) +
                         carrier_scale * sine(other_carrier, seconds);
        }
        Windows output;
        feed(analyzer, samples, 0, output);
        assert(output.size() == 3);
        assert(output.front().first_sample == 1000 && output.front().end_sample == 11'000);
        const Window &stable = output.back();
        assert(std::abs(stable.narrow[0].rms - expected_first) < 0.000002F);
        assert(std::abs(stable.narrow[1].rms - expected_second) < 0.000002F);
        if (static_cast<int>(stable.evidence) != expected_evidence) {
            std::cerr << name << ": evidence " << static_cast<int>(stable.evidence) << ", expected "
                      << expected_evidence << '\n';
            for (size_t i = 0; i < stable.peak_count; ++i) {
                std::cerr << stable.peaks[i].hz << " Hz " << stable.peaks[i].rms << " RMS, "
                          << stable.peaks[i].windows << " windows\n";
            }
            assert(false);
        }
        if (name == "alias") {
            assert(stable.narrow[0].rms < 0.00095F);
        } else if (name == "weak_line") {
            assert(stable.peak_count == 1 && std::abs(stable.peaks[0].hz - 64) < 0.2F);
            assert(stable.narrow[0].peak.windows == 3);
            assert(std::abs(stable.narrow[0].peak.hz - 105) < 0.2F);
        } else if (name == "harmonic") {
            assert(std::abs(stable.estimated_repetition_hz - 105) < 0.2F);
            assert(std::abs(stable.peak_spacing_hz - 105) < 0.3F);
            assert(stable.harmonic_count == 1 && stable.estimated_shaft_rpm == 0);
        } else if (name == "ambiguous") {
            assert(stable.peak_spacing_hz > 104 && stable.peak_spacing_hz < 106);
            assert(stable.estimated_repetition_hz == 0 && stable.estimated_shaft_rpm == 0);
        }
    }
    assert(input.eof() && rows == 5);
}

void check_steady_carriers()
{
    Analyzer analyzer;
    Config config;
    assert(analyzer.configure(config));
    std::vector<float> samples(31'000);
    Windows output;
    const auto check_tone = [&](unsigned hz) {
        for (size_t i = 0; i < samples.size(); ++i) {
            samples[i] = sine(hz, static_cast<double>(i) / 10'000);
        }
        analyzer.reset();
        output.clear();
        feed(analyzer, samples, 0, output);
        assert(output.size() == 3);
        for (const auto &window : output) {
            if (window.peak_count > 0) {
                std::cerr << "Steady carrier " << hz << " Hz gives a false line at "
                          << window.peaks[0].hz << " Hz, " << window.peaks[0].rms << " RMS\n";
            }
            assert(window.peak_count == 0 && window.evidence == Evidence::none);
        }
    };
    check_tone(2450);
    check_tone(3010);
    for (unsigned hz = 2400; hz <= 3200; hz += 7) {
        check_tone(hz);
    }
    check_tone(3200);
    config.carrier_low_hz = 100;
    config.carrier_high_hz = 4500;
    assert(analyzer.configure(config));
    for (unsigned hz : {100, 115, 175, 4500}) {
        check_tone(hz);
    }
}

void check_fifth_harmonic_tolerance()
{
    Analyzer analyzer;
    assert(analyzer.configure(Config{}));
    Windows output;

    feed(analyzer, modulated(53, 267.25F), 0, output);
    assert(output.back().evidence == Evidence::harmonic_series);
    assert(output.back().harmonic_count == 1);

    analyzer.reset();
    output.clear();
    feed(analyzer, modulated(53, 268.5F), 0, output);
    assert(output.back().evidence == Evidence::ambiguous);
    assert(output.back().estimated_repetition_hz == 0);
}

void check_gap_and_reacquisition()
{
    Analyzer analyzer;
    Config config;
    config.repetitions_per_shaft_turn = 3;
    assert(analyzer.configure(config));
    Windows output;
    const auto first = modulated(105, 210);
    feed(analyzer, first, 50, output);
    assert(output.back().evidence == Evidence::harmonic_series);
    assert(std::abs(output.back().estimated_shaft_rpm - 2100) < 5);

    const auto new_speed = modulated(75, 150);
    feed(analyzer, std::span(new_speed).first(15'000), 41'060, output, 15'000);
    assert(output.size() == 5);
    assert(output.back().first_sample == 42'060);
    assert(output.back().evidence == Evidence::none);
    feed(analyzer, std::span(new_speed).subspan(15'000), 56'060, output, 26'000);
    assert(output.size() == 8);
    assert(output.back().evidence == Evidence::harmonic_series);
    assert(std::abs(output.back().estimated_repetition_hz - 75) < 0.2F);
}

void check_speed_change_and_impact()
{
    Analyzer analyzer;
    assert(analyzer.configure(Config{}));
    Windows output;
    feed(analyzer, modulated(105), 0, output);
    assert(output.back().evidence == Evidence::single_line);
    const auto changed = modulated(75);
    feed(analyzer, changed, 41'000, output);
    assert(output[4].evidence == Evidence::none);
    assert(output.back().evidence == Evidence::single_line);
    assert(std::abs(output.back().estimated_repetition_hz - 75) < 0.2F);

    analyzer.reset();
    output.clear();
    std::vector<float> samples(41'000, 25);
    for (size_t i = 17'500; i < samples.size(); ++i) {
        const double time = (i - 17'500) / 10'000.0;
        samples[i] += 30 * static_cast<float>(std::exp(-time / 0.004)) * sine(2700, time);
    }
    feed(analyzer, samples, 0, output);
    assert(output.size() == 4);
    for (const auto &window : output) {
        assert(window.evidence == Evidence::none);
    }
}

void check_constant_and_invalid_input()
{
    Analyzer analyzer;
    Config invalid;
    invalid.carrier_high_hz = 5000;
    assert(!analyzer.configure(invalid));
    Config config;
    config.narrow[0] = {102, 108, 0};
    assert(analyzer.configure(config));
    Windows output;
    std::vector<float> samples(31'000, 300);
    samples[12'000] = NAN;
    feed(analyzer, samples, 0, output, 31'000);
    assert(output.size() == 2);
    assert(output[0].first_sample == 1000);
    assert(output[1].first_sample == 13'001);
    for (const auto &window : output) {
        assert(window.evidence == Evidence::none && window.peak_count == 0);
        assert(window.narrow[0].rms == 0);
    }
}

}  // namespace

int main(int argc, char **argv)
{
    assert(argc == 2);
    check_steady_carriers();
    check_fifth_harmonic_tolerance();
    check_fixtures(argv[1]);
    check_gap_and_reacquisition();
    check_speed_change_and_impact();
    check_constant_and_invalid_input();
    std::cout << "D4 analyzer storage: " << sizeof(Analyzer) << " bytes\n";
}
