#include <cassert>
#include <cmath>
#include <fstream>

#include "band_values.hpp"

using namespace processing::bands;

enum class Case { edges, sine, noise, silence };

PowerSums power_sums(Case input, uint32_t axis, uint16_t segments)
{
    PowerSums power{};
    if (input == Case::edges) {
        const std::array<size_t, 5> edges{5, 82, 410, 984, 1844};
        for (size_t i = 0; i < edges.size(); ++i) {
            power[edges[i] - 1] = static_cast<float>((axis + 1) * (4 * i + 1));
            power[edges[i]] = static_cast<float>((axis + 1) * (4 * i + 3));
        }
    } else if (input == Case::sine) {
        const std::array<size_t, 4> bins{41, 246, 696, 1229};
        for (size_t band = 0; band < bins.size(); ++band) {
            const float amplitude =
                static_cast<float>((axis + 1) * (band + 1) * processing::fft_size / 256);
            const float side = segments * amplitude * amplitude;
            power[bins[band] - 1] = side;
            power[bins[band]] = 4 * side;
            power[bins[band] + 1] = side;
        }
    } else if (input == Case::noise) {
        uint32_t state = axis + 1;
        for (float &value : power) {
            state = 1664525U * state + 1013904223U;
            value = static_cast<float>((state >> 24) * (1 + axis * segments));
        }
    }
    return power;
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    std::ifstream fixture(argv[1]);
    assert(fixture);
    const std::array<uint16_t, 4> segment_counts{3, 5, 4, 5};
    for (size_t i = 0; i < segment_counts.size(); ++i) {
        const auto input = static_cast<Case>(i);
        const uint16_t segments = segment_counts[i];
        for (uint32_t axis = 0; axis < 3; ++axis) {
            const auto power = power_sums(input, axis, segments);
            const auto values = rms(power, segments);
            for (float value : values) {
                float expected;
                assert(fixture >> expected);
                assert(std::abs(value - expected) <= 1e-6f * expected);
            }
        }
    }
    float extra;
    assert(!(fixture >> extra) && fixture.eof());
}
