#include "band_values.hpp"

#include <cmath>

namespace processing::bands {
namespace {

constexpr uint32_t first_bin(uint32_t hz)
{
    // Round up so each bin belongs to exactly one half-open [low, high) range.
    return (hz * fft_size + output_rate_hz - 1) / output_rate_hz;
}

constexpr std::array edges{
    first_bin(10), first_bin(200), first_bin(1000), first_bin(2400), first_bin(4500),
};
constexpr float normalization = 16.0f / (3.0f * fft_size * fft_size);

}  // namespace

AxisRms rms(const PowerSums &power, uint16_t segments)
{
    AxisRms out{};
    if (segments == 0) {
        return out;
    }
    const float inverse_segments = 1.0f / segments;
    for (size_t band = 0; band < out.size(); ++band) {
        float total = 0.0f;
        for (size_t bin = edges[band]; bin < edges[band + 1]; ++bin) {
            total += power[bin];
        }
        out[band] = std::sqrt(total * inverse_segments * normalization);
    }
    return out;
}

uint16_t strongest_bin(const PowerSums &power)
{
    uint16_t best = 2;  // Ignore DC and the bin next to it, as in the spectrum summary.
    for (uint16_t bin = 3; bin < power.size(); ++bin) {
        if (power[bin] > power[best]) {
            best = bin;
        }
    }
    return best;
}

}  // namespace processing::bands
