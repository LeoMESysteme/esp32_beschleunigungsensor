// Scoring rules of the bearing diagnosis. The section names follow "Scoring rules" in
// tools/research/order_analysis/contract.md. Any change must be made there and in
// analysis.py first.

#include <algorithm>
#include <cmath>
#include <limits>

#include "bearing.hpp"

namespace bearing {
namespace {

constexpr double kSuspectDb = 16.0;
constexpr double kEvidenceDb = 10.0;
constexpr double kCombRatio = 0.5;
constexpr double kCompleteRatio = 0.7;
constexpr size_t kMaxCarriers = 4;
constexpr std::array<size_t, kComponents> kCarriers = {2, 2, 4, 1};

struct Line {
    double peak;
    double at;
};

struct Found {
    double order;
    double at;
    double peak;
    double score;
    std::array<Line, kMaxCarriers> carriers;
};

struct Comb {
    double spacing;
    std::array<double, 3> lines;

    double weakest() const
    {
        return std::min({lines[0], lines[1], lines[2]});
    }
};

class Spectrum {
public:
    Spectrum(std::span<const float> envelope, uint32_t revolutions, std::span<float> scratch)
        : envelope_(envelope), scratch_(scratch), rev_(revolutions), window_(2.0 / revolutions)
    {}

    // The window of the pattern rules.
    double window() const
    {
        return window_;
    }

    // Largest line within centre +- half. The lowest one wins a tie.
    Line line(double centre, double half) const
    {
        const size_t begin =
            first((centre - half) * rev_, [&](double order) { return order - centre >= -half; });
        const size_t end =
            first((centre + half) * rev_, [&](double order) { return order - centre > half; });
        if (centre <= 0.1 || begin >= end) {
            return {0.0, centre};
        }
        size_t top = begin;
        for (size_t i = begin + 1; i < end; ++i) {
            if (envelope_[i] > envelope_[top]) {
                top = i;
            }
        }
        return {envelope_[top], static_cast<double>(top) / rev_};
    }

    // Amplitude of the line at an order within the window of the pattern rules.
    double height(double order) const
    {
        return line(order, window_).peak;
    }

    double half_width(double order) const
    {
        return std::max(0.025 * order, 0.65 / rev_);
    }

    // Line within the tolerance of an order against the local median floor.
    Line contrast(double order, double &score) const
    {
        const double half = half_width(order);
        const Line top = line(order, half);
        const double inner = half + window_;
        const double outer = half + 1.5;
        const size_t audible = first(0.1 * rev_, [](double at) { return at > 0.1; });
        const auto edge = [&](double offset, auto beyond) {
            return std::max(audible, first((order + offset) * rev_,
                                           [&](double at) { return beyond(at - order); }));
        };
        size_t count = 0;
        const auto collect = [&](size_t begin, size_t end) {
            for (size_t i = begin; i < end && count < scratch_.size(); ++i) {
                scratch_[count++] = envelope_[i];
            }
        };
        collect(edge(-outer, [&](double d) { return d > -outer; }),
                edge(-inner, [&](double d) { return d >= -inner; }));
        collect(edge(inner, [&](double d) { return d > inner; }),
                edge(outer, [&](double d) { return d >= outer; }));
        const double floor = std::max(1e-8, median(count));
        score = 20.0 * std::log10(std::max(top.peak, floor) / floor);
        return top;
    }

    // Measured spacing of a comb near a nominal order and its first three lines.
    Comb comb(double order) const
    {
        const Line first_line = line(order, 0.1 * order);
        double spacing = first_line.at;
        for (const int multiple : {2, 4, 8}) {
            const Line next = line(multiple * spacing, window_);
            if (next.peak < kCombRatio * first_line.peak) {
                break;
            }
            spacing = next.at / multiple;
        }
        return {spacing, {first_line.peak, height(2 * spacing), height(3 * spacing)}};
    }

private:
    // First line whose order fulfils a condition that stays true from there on. The guess
    // is off by rounding only, so the exact comparison runs for two or three lines.
    template <typename Condition>
    size_t first(double guess, Condition condition) const
    {
        const double limit = static_cast<double>(envelope_.size());
        size_t i = static_cast<size_t>(std::clamp(std::floor(guess), 0.0, limit));
        while (i > 0 && condition(static_cast<double>(i - 1) / rev_)) {
            --i;
        }
        while (i < envelope_.size() && !condition(static_cast<double>(i) / rev_)) {
            ++i;
        }
        return i;
    }

    double median(size_t count) const
    {
        if (count == 0) {
            return 0.0;
        }
        const auto begin = scratch_.begin();
        const auto middle = begin + static_cast<std::ptrdiff_t>(count / 2);
        std::nth_element(begin, middle, begin + static_cast<std::ptrdiff_t>(count));
        const double upper = *middle;
        return count % 2 == 1 ? upper : (*std::max_element(begin, middle) + upper) / 2.0;
    }

    std::span<const float> envelope_;
    std::span<float> scratch_;
    double rev_;
    double window_;
};

using Owners = std::array<int8_t, kComponents>;
using Table = std::array<Found, kComponents>;

double round_half_up(double value)
{
    return std::floor(value + 0.5);
}

// Rule 1: a line at a whole multiple of the measured spacing of a complete comb.
void own_combs(const Spectrum &spectrum, const Table &found,
               const std::array<Comb, kComponents> &combs, Owners &owners)
{
    std::array<int8_t, kComponents> rising = {kBpfo, kBpfi, kBsf, kFtf};
    // Insertion sort: stable and without the buffer of std::stable_sort.
    for (size_t i = 1; i < rising.size(); ++i) {
        for (size_t j = i; j > 0 && found[rising[j]].order < found[rising[j - 1]].order; --j) {
            std::swap(rising[j], rising[j - 1]);
        }
    }
    for (size_t key = 0; key < kComponents; ++key) {
        const Found &c = found[key];
        if (c.score < kEvidenceDb) {
            continue;
        }
        const double least = kCombRatio * c.peak;
        for (const int8_t other : rising) {
            const Comb &comb = combs[other];
            const double k = round_half_up(c.at / comb.spacing);
            if (found[other].order >= c.order || k < 2 ||
                std::fabs(c.at - k * comb.spacing) > spectrum.window() || comb.weakest() < least) {
                continue;
            }
            if (spectrum.height(c.at - comb.spacing) >= least &&
                spectrum.height(c.at + comb.spacing) >= least) {
                owners[key] = other;
                break;
            }
        }
    }
}

// Rule 2: impacts once or twice per revolution, on exact whole orders.
void own_shaft_comb(const Spectrum &spectrum, const Table &found, Owners &owners)
{
    for (const double spacing : {1.0, 2.0}) {
        const double weakest = std::min(
            {spectrum.height(spacing), spectrum.height(2 * spacing), spectrum.height(3 * spacing)});
        for (size_t key = 0; key < kComponents; ++key) {
            const Found &c = found[key];
            const double least = kCombRatio * c.peak;
            const double k = round_half_up(c.at / spacing);
            if (owners[key] != kNoOwner || c.score < kEvidenceDb || k < 1 ||
                std::fabs(c.at - k * spacing) > spectrum.window() || weakest < least) {
                continue;
            }
            if ((k < 2 || spectrum.height((k - 1) * spacing) >= least) &&
                spectrum.height((k + 1) * spacing) >= least) {
                owners[key] = kShaftOwner;
            }
        }
    }
}

// Strongest carrier of a head that explains the line of c as a sideband, or 0.
double strongest_carrier(const Spectrum &spectrum, const Found &c, const Found &head,
                         size_t carriers, double step)
{
    const double least = kCombRatio * c.peak;
    double best = 0.0;
    for (size_t i = 0; i < carriers; ++i) {
        const Line &carrier = head.carriers[i];
        if (carrier.peak < least) {
            continue;
        }
        for (const int n : {-4, -3, -2, -1, 1, 2, 3, 4}) {
            if (std::fabs(c.at - (carrier.at + n * step)) <= spectrum.window() &&
                spectrum.height(carrier.at - n * step) >= least) {
                best = std::max(best, carrier.peak);
            }
        }
    }
    return best;
}

// Rule 3: sidebands of a race fault at the shaft order or of a rolling element fault at the
// cage order. The strongest carrier wins.
void own_sidebands(const Spectrum &spectrum, const Table &found, double cage_spacing,
                   Owners &owners)
{
    struct Candidate {
        double carrier;
        int8_t member;
        int8_t head;
    };
    std::array<Candidate, 9> candidates;
    size_t count = 0;
    for (const int8_t head : {kBpfo, kBpfi, kBsf}) {
        if (owners[head] != kNoOwner || found[head].score < kEvidenceDb) {
            continue;
        }
        const double step = head == kBsf ? cage_spacing : 1.0;
        for (int8_t key = 0; key < kComponents; ++key) {
            if (key == head || owners[key] != kNoOwner || found[key].score < kSuspectDb) {
                continue;
            }
            const double best =
                strongest_carrier(spectrum, found[key], found[head], kCarriers[head], step);
            if (best > 0.0) {
                candidates[count++] = {best, key, head};
            }
        }
    }
    // Heads and members were visited in rank order, so a stable sort settles the ties.
    for (size_t i = 1; i < count; ++i) {
        for (size_t j = i; j > 0 && candidates[j].carrier > candidates[j - 1].carrier; --j) {
            std::swap(candidates[j], candidates[j - 1]);
        }
    }
    for (size_t i = 0; i < count; ++i) {
        const Candidate &c = candidates[i];
        if (owners[c.member] == kNoOwner && owners[c.head] == kNoOwner) {
            owners[c.member] = c.head;
        }
    }
}

// Rule 4: a cage line that is only the modulation of a rolling element line.
void own_modulation(const Spectrum &spectrum, const Table &found, const Comb &cage, Owners &owners)
{
    const Found &ball = found[kBsf];
    if (found[kFtf].score < kSuspectDb || ball.score < kEvidenceDb || owners[kBsf] != kNoOwner ||
        owners[kFtf] != kNoOwner ||
        std::min(cage.lines[1], cage.lines[2]) >= kCompleteRatio * cage.lines[0]) {
        return;
    }
    for (size_t i = 0; i < 2; ++i) {
        const Line &carrier = ball.carriers[i];
        const double least = kCombRatio / 2 * carrier.peak;
        if (carrier.peak >= kCombRatio * ball.peak &&
            spectrum.height(carrier.at - cage.spacing) >= least &&
            spectrum.height(carrier.at + cage.spacing) >= least) {
            owners[kFtf] = kBsf;
            return;
        }
    }
}

}  // namespace

void indicators(std::span<const float> envelope, uint32_t revolutions,
                const std::array<double, kComponents> &orders, bool repaired,
                std::span<float> scratch, std::array<ComponentResult, kComponents> &components)
{
    const Spectrum spectrum(envelope, revolutions, scratch);
    Table found{};
    for (size_t key = 0; key < kComponents; ++key) {
        Found &c = found[key];
        c.order = orders[key];
        const Line top = spectrum.contrast(c.order, c.score);
        c.at = top.at;
        c.peak = top.peak;
        c.carriers[0] = top;
        for (size_t m = 2; m <= kCarriers[key]; ++m) {
            const double order = static_cast<double>(m) * c.order;
            c.carriers[m - 1] = spectrum.line(order, spectrum.half_width(order));
        }
    }
    // A rolling element defect hits both races in one spin.
    double twice_score = 0.0;
    const Line twice = spectrum.contrast(2 * found[kBsf].order, twice_score);
    if (twice_score > found[kBsf].score) {
        found[kBsf].at = twice.at;
        found[kBsf].peak = twice.peak;
        found[kBsf].score = twice_score;
    }

    std::array<Comb, kComponents> combs;
    for (size_t key = 0; key < kComponents; ++key) {
        combs[key] = spectrum.comb(found[key].order);
    }
    Owners owners;
    owners.fill(kNoOwner);
    own_combs(spectrum, found, combs, owners);
    own_shaft_comb(spectrum, found, owners);
    own_sidebands(spectrum, found, combs[kFtf].spacing, owners);
    own_modulation(spectrum, found, combs[kFtf], owners);

    // The pattern is evidence for the component at the top of the chain of owners.
    std::array<double, kComponents> final_score;
    for (size_t key = 0; key < kComponents; ++key) {
        final_score[key] = found[key].score;
    }
    for (size_t member = 0; member < kComponents; ++member) {
        int8_t top = static_cast<int8_t>(member);
        while (top != kShaftOwner && owners[top] != kNoOwner) {
            top = owners[top];
        }
        if (top != kShaftOwner) {
            final_score[top] = std::max(final_score[top], found[member].score);
        }
    }
    for (size_t key = 0; key < kComponents; ++key) {
        const bool own = owners[key] == kNoOwner;
        const double strength = std::clamp((final_score[key] - kEvidenceDb) / 16.0, 0.0, 1.0);
        ComponentResult &c = components[key];
        c.order = orders[key];
        c.score_db = static_cast<float>(final_score[key]);
        c.confidence = own ? static_cast<float>(strength * (repaired ? 0.75 : 1.0)) : 0.0f;
        c.suspect = own && final_score[key] >= kSuspectDb;
        c.owner = owners[key];
        c.line_g = static_cast<float>(found[key].peak);
    }
}

}  // namespace bearing
