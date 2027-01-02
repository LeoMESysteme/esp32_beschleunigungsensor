#include "monitor_learned_set.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <limits>
#include <utility>

#include "monitor.hpp"

namespace monitor::learned_set {
namespace {

constexpr uint32_t bin_shift = 15;  // keep the exponent and 8 mantissa bits
constexpr uint32_t sign_bit = 1U << 31;

uint32_t ordered_bits(float value)
{
    const uint32_t bits = std::bit_cast<uint32_t>(value);
    return bits ^ ((bits & sign_bit) ? UINT32_MAX : sign_bit);
}

float ordered_float(uint32_t key)
{
    return std::bit_cast<float>(key ^ ((key & sign_bit) ? sign_bit : UINT32_MAX));
}

float bin_edge(uint32_t index, uint8_t shift)
{
    return std::bit_cast<float>(index << (bin_shift + shift));
}

float bin_value(const Bin &bin, uint8_t shift, uint32_t rank, uint32_t count)
{
    // Bins below the smallest normal float stand for zero. This keeps the result independent
    // of how the FPU treats subnormal numbers, and equal to learned_set.py.
    if ((static_cast<uint32_t>(bin.index) << (bin_shift + shift)) < 0x00800000u) {
        return 0.0f;
    }
    const float lower = bin_edge(bin.index, shift);
    const float upper = std::min(bin_edge(bin.index + 1, shift), std::numeric_limits<float>::max());
    const float fraction = static_cast<float>(2 * rank + 1) / static_cast<float>(2 * count);
    return lower + (upper - lower) * fraction;
}

// The place in a snapshot block where `before` turns false. `low` and `high` enclose it. The
// counts in a snapshot are cumulative.
template <typename Predicate>
Place find(const Block &block, const Place &low, const Place &high, Predicate before)
{
    if (low.full == high.full) {
        return low;
    }
    const auto *const bins = block.bins.data();
    const auto previous = [bins](uint32_t bin) {
        return bin == 0 ? 0U : uint32_t{bins[bin - 1].count};
    };
    // First the bin whose last value fails the predicate, then the value within that bin.
    uint32_t bin = low.bin;
    for (uint32_t end = high.bin; bin < end;) {
        const uint32_t mid = bin + (end - bin) / 2;
        const uint32_t count = bins[mid].count - previous(mid);
        if (before(bin_value(bins[mid], block.shift, count - 1, count))) {
            bin = mid + 1;
        } else {
            end = mid;
        }
    }
    const uint32_t start = previous(bin);
    uint32_t first = bin == low.bin ? low.rank : 0;
    if (bin < block.size) {
        const uint32_t count = bins[bin].count - start;
        for (uint32_t last = bin == high.bin ? high.rank : count; first < last;) {
            const uint32_t mid = first + (last - first) / 2;
            if (before(bin_value(bins[bin], block.shift, mid, count))) {
                first = mid + 1;
            } else {
                last = mid;
            }
        }
    }
    return {static_cast<uint16_t>(bin), static_cast<uint16_t>(first),
            static_cast<uint16_t>(start + first)};
}

// Counts the values of a snapshot for which a predicate holds, which must be true for all values
// up to some place and false after it. A bisection asks for many predicates in a row. Each answer
// limits the places that later ones can have, so most blocks are soon not read any more. They are
// in PSRAM, and with a busy Wi-Fi reading them all every time took 3 s for a band from 24 h.
class Counter {
public:
    Counter(const Snapshot &set, uint32_t oldest_size, Places &places)
        : set_(set), oldest_size_(oldest_size), places_(places)
    {
        from_start();
        unlimit();
    }

    template <typename Predicate>
    uint32_t count(Predicate before)
    {
        const auto start = set_.raw.begin();
        auto &raw = places_.found[max_blocks];
        raw.full = static_cast<uint16_t>(std::partition_point(start + places_.low[max_blocks].full,
                                                              start + places_.high[max_blocks].full,
                                                              before) -
                                         start);
        uint32_t count = raw.full;
        for (uint32_t i = 0; i < set_.block_count; ++i) {
            places_.found[i] = find(set_.blocks[i], places_.low[i], places_.high[i], before);
            const uint32_t full = places_.found[i].full;
            // How many of the picked ranks (2j + 1) * hour_windows / (2 * needed)
            // are below 'full'? Only the oldest block can be partial.
            count += i + 1 < set_.block_count
                         ? full
                         : (2 * oldest_size_ * full + hour_windows - 1) / (2 * hour_windows);
        }
        return count;
    }

    // No later place is before, or after, the ones found last.
    void not_before()
    {
        places_.low = places_.found;
    }
    void not_after()
    {
        places_.high = places_.found;
    }
    void from_start()
    {
        places_.low.fill({});
    }
    void unlimit()
    {
        for (uint32_t i = 0; i < set_.block_count; ++i) {
            places_.high[i] = {set_.blocks[i].size, 0, hour_windows};
        }
        places_.high[max_blocks].full = static_cast<uint16_t>(set_.raw_count);
    }

private:
    const Snapshot &set_;
    uint32_t oldest_size_;
    Places &places_;
};

// Values up to a level.
struct Below {
    Counter counter;

    uint32_t operator()(float level)
    {
        return counter.count([level](float x) { return x <= level; });
    }
    void only_higher()
    {
        counter.not_before();
    }
    void only_lower()
    {
        counter.not_after();
    }
    void any_higher()
    {
        counter.unlimit();
    }
};

// Values up to a distance from the center. Counts on each side using the actual float32
// subtraction, including when several distances round to the same value.
struct Near {
    float center;
    Counter above;
    Counter below;

    uint32_t operator()(float radius)
    {
        const auto after = above.count([&](float x) { return x - center <= radius; });
        return after - below.count([&](float x) { return center - x > radius; });
    }
    void only_higher()
    {
        above.not_before();
        below.not_after();
    }
    void only_lower()
    {
        above.not_after();
        below.not_before();
    }
    // On the lower side a wider radius moves the place towards the start.
    void any_higher()
    {
        above.unlimit();
        below.from_start();
    }
};

// The first key from `first` on with more than `rank` values up to it, or `last`. `beyond` becomes
// the lowest key seen with more than `rank` + 1 values.
template <typename CountAtMost>
uint32_t select(uint32_t first, uint32_t last, uint32_t rank, CountAtMost &at_most,
                uint32_t &beyond)
{
    while (first < last) {
        const uint32_t mid = first + (last - first) / 2;
        const uint32_t count = at_most(ordered_float(mid));
        if (count > rank) {
            last = mid;
            at_most.only_lower();
            if (count > rank + 1) {
                beyond = mid;
            }
        } else {
            first = mid + 1;
            at_most.only_higher();
        }
    }
    return first;
}

// Numpy's linear quantile with float32 inputs and double interpolation weights.
template <typename SelectPair>
float quantile(uint32_t count, double q, SelectPair pair)
{
    const double position = static_cast<double>(count - 1) * q;
    const auto rank = static_cast<uint32_t>(position);
    const double fraction = position - rank;
    const bool interpolate = fraction > 0.0 && rank + 1 < count;
    const auto [below, above] = pair(rank, interpolate);
    return interpolate ? static_cast<float>(below + fraction * (static_cast<double>(above) - below))
                       : below;
}

// Values sorted in ascending order.
float sorted_quantile(const float *values, uint32_t count, double q)
{
    return quantile(count, q, [&](uint32_t rank, bool next) {
        return std::pair{values[rank], values[next ? rank + 1 : rank]};
    });
}

// Median of |x - center| over sorted values, from the two sides of the center outwards.
float sorted_mad(const float *values, uint32_t count, float center)
{
    const auto middle =
        static_cast<uint32_t>(std::lower_bound(values, values + count, center) - values);
    return quantile(count, 0.5, [&](uint32_t rank, bool next) {
        uint32_t left = middle;
        uint32_t right = middle;
        std::array<float, 2> out{};
        constexpr float none = std::numeric_limits<float>::infinity();
        for (uint32_t step = 0; step <= rank + (next ? 1 : 0); ++step) {
            const float below = left > 0 ? center - values[left - 1] : none;
            const float above = right < count ? values[right] - center : none;
            const float deviation = below <= above ? below : above;
            if (below <= above) {
                --left;
            } else {
                ++right;
            }
            if (step >= rank) {
                out[step - rank] = deviation;
            }
        }
        return std::pair{out[0], next ? out[1] : out[0]};
    });
}

template <typename CountAtMost>
float quantile_of(uint32_t count, double q, float min, float max, CountAtMost at_most)
{
    return quantile(count, q, [&](uint32_t rank, bool next) {
        const uint32_t last = ordered_bits(max);
        uint32_t beyond = last;
        const uint32_t key = select(ordered_bits(min), last, rank, at_most, beyond);
        const float below = ordered_float(key);
        if (!next || key >= beyond || at_most(below) > rank + 1) {
            return std::pair{below, below};
        }
        at_most.only_higher();
        at_most.any_higher();
        uint32_t unused;
        return std::pair{below, ordered_float(select(key + 1, beyond, rank + 1, at_most, unused))};
    });
}

}  // namespace

void Block::append(float value)
{
    const uint32_t index = value > 0.0f ? std::bit_cast<uint32_t>(value) >> bin_shift : 0;
    for (;;) {
        const auto begin = bins.begin();
        const auto end = begin + size;
        const auto key = static_cast<uint16_t>(index >> shift);
        const auto slot = std::lower_bound(
            begin, end, key, [](const Bin &bin, uint16_t k) { return bin.index < k; });
        if (slot != end && slot->index == key) {
            ++slot->count;
            return;
        }
        if (size < bins.size()) {
            std::move_backward(slot, end, end + 1);
            *slot = {key, 1};
            ++size;
            return;
        }

        // The number of distinct bins can only grow during an hour. Coarsening as soon as
        // the block fills chooses the same final shift as binning the full hour at once.
        uint16_t used = 0;
        for (auto it = begin; it != end; ++it) {
            const auto coarser = static_cast<uint16_t>(it->index >> 1);
            if (used > 0 && bins[used - 1].index == coarser) {
                bins[used - 1].count += it->count;
            } else {
                bins[used++] = {coarser, it->count};
            }
        }
        size = used;
        ++shift;
    }
}

void History::append(float value)
{
    const uint32_t at = seen % raw.size();
    raw[at] = value;
    float &largest = part_max[at / part];
    largest = at % part == 0 ? value : std::max(largest, value);
    auto &current = blocks[(seen / hour_windows) % blocks.size()];
    if (seen % hour_windows == 0) {
        current.size = 0;
        current.shift = 0;
    }
    current.append(value);
    ++seen;
}

void History::copy_raw(uint32_t at, uint32_t offset, float *to, uint32_t count) const
{
    for (uint32_t i = 0; i < count; ++i) {
        to[i] = raw[(at - 1 - offset - i) % raw.size()];
    }
}

float History::newest(uint32_t back) const
{
    return raw[(seen - 1 - back) % raw.size()];
}

uint8_t History::longest_run(float level, uint32_t last) const
{
    impact::Run scan{0, 0};
    for (uint32_t at = last - std::min(last, hour_windows); at < last;) {
        const uint32_t slot = at % raw.size();
        const uint32_t end = std::min(at + part - slot % part, last);
        if (part_max[slot / part] > level) {
            for (const float *value = &raw[slot]; at < end; ++at, ++value) {
                impact::advance(scan, *value, level);
                scan.longest = std::max(scan.longest, scan.run);
            }
        } else {
            scan.run = 0;
            at = end;
        }
    }
    return scan.longest;
}

RunScan History::begin_scan(uint32_t at, float level)
{
    const uint32_t first = at - std::min(at, hour_windows - scan_margin);
    return {level, first, first, 0, 0, 0};
}

void History::extend(RunScan &scan, uint32_t to) const
{
    for (; scan.end < to; ++scan.end) {
        if (!(raw[scan.end % raw.size()] > scan.level)) {
            scan.trail = 0;
            continue;
        }
        ++scan.trail;
        scan.longest = std::max(scan.longest, scan.trail);
        if (scan.trail == scan.end - scan.first + 1) {
            scan.lead = scan.trail;
        }
    }
}

bool History::covers(float level, const RunScan &prepared) const
{
    const uint32_t start = seen - std::min(seen, hour_windows);
    return prepared.level == level && prepared.end <= seen && seen - prepared.end <= scan_margin &&
           prepared.first >= start && prepared.first - start <= scan_margin;
}

uint8_t History::longest_run(float level, const RunScan &prepared) const
{
    const uint32_t start = seen - std::min(seen, hour_windows);
    // The values before the scan, then the scan itself, then the values after it.
    RunScan all{level, start, start, 0, 0, 0};
    extend(all, prepared.first);
    all.longest = std::max({all.longest, prepared.longest, all.trail + prepared.lead});
    all.trail = prepared.trail == prepared.end - prepared.first ? all.trail + prepared.trail
                                                                : prepared.trail;
    all.end = prepared.end;
    extend(all, seen);
    return static_cast<uint8_t>(std::min<uint32_t>(all.longest, impact::run_limit));
}

const Block &History::block(uint32_t number) const
{
    return blocks[number % blocks.size()];
}

void Snapshot::prepare(uint32_t seen, uint32_t count)
{
    count_ = count;
    raw_count = count <= hour_windows ? count : (seen - 1) % hour_windows + 1;
    next_block = (seen - raw_count) / hour_windows;
    block_count = (count - raw_count + hour_windows - 1) / hour_windows;
}

Stats Snapshot::stats(float q, bool cluster)
{
    if (count_ == 0) {
        const float nan = std::numeric_limits<float>::quiet_NaN();
        return {nan, nan, nan, nan, {}};
    }
    if (block_count == 0) {
        float *const values = raw.data();
        std::sort(values, values + raw_count);
        const float center = sorted_quantile(values, raw_count, 0.5);
        Stats out{center,
                  sigma_per_mad * sorted_mad(values, raw_count, center),
                  sorted_quantile(values, raw_count, 1.0f - q),
                  sorted_quantile(values, raw_count, q),
                  {}};
        if (cluster) {
            const float split = impact::split(out.center, out.spread);
            const auto members = static_cast<uint32_t>(
                values + raw_count - std::upper_bound(values, values + raw_count, split));
            if (impact::active(members, raw_count, q, split)) {
                const auto level = impact::levels(members, raw_count, q);
                out.cluster = {members, sorted_quantile(values, raw_count, level.a),
                               sorted_quantile(values, raw_count, level.b),
                               sorted_quantile(values, raw_count, level.c),
                               sorted_quantile(values, raw_count, level.body)};
            }
        }
        return out;
    }

    std::sort(raw.begin(), raw.begin() + raw_count);
    float min = raw_count ? raw[0] : std::numeric_limits<float>::infinity();
    float max = raw_count ? raw[raw_count - 1] : -std::numeric_limits<float>::infinity();
    for (uint32_t i = 0; i < block_count; ++i) {
        auto &block = blocks[i];
        const auto &last = block.bins[block.size - 1];
        min = std::min(min, bin_edge(block.bins[0].index, block.shift));
        max = std::max(max, bin_value(last, block.shift, last.count - 1, last.count));
        for (uint16_t bin = 1; bin < block.size; ++bin) {
            block.bins[bin].count += block.bins[bin - 1].count;
        }
    }
    const uint32_t oldest = count_ - raw_count - (block_count - 1) * hour_windows;
    const auto below = [&] { return Below{{*this, oldest, places_[0]}}; };
    const float center = quantile_of(count_, 0.5, min, max, below());
    const float lo = quantile_of(count_, 1.0f - q, min, max, below());
    const float hi = quantile_of(count_, q, min, max, below());
    const float farthest = std::max(center - min, max - center);
    const float mad =
        quantile_of(count_, 0.5, 0.0f, farthest,
                    Near{center, {*this, oldest, places_[0]}, {*this, oldest, places_[1]}});
    Stats out{center, sigma_per_mad * mad, lo, hi, {}};
    if (cluster) {
        const float split = impact::split(out.center, out.spread);
        const uint32_t members = count_ - below()(split);
        if (impact::active(members, count_, q, split)) {
            const auto level = impact::levels(members, count_, q);
            out.cluster = {members, quantile_of(count_, level.a, min, max, below()),
                           quantile_of(count_, level.b, min, max, below()),
                           quantile_of(count_, level.c, min, max, below()),
                           quantile_of(count_, level.body, min, max, below())};
        }
    }
    return out;
}

}  // namespace monitor::learned_set
