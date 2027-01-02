// Impact rule B against the study code. tests/fixtures/impact_rule.txt comes from
// tests/impact_rule_fixture.py, which runs rules.fit_channel and rules.replay of
// tools/research/impact_threshold. The lines and the run counter are the firmware code
// (learned_set::Snapshot, impact::fit, impact::advance). The replay loop below is a copy of
// rules.replay without probes, gap gate and recurrence, not monitor.cpp, which needs FreeRTOS.
#include <algorithm>
#include <array>
#include <bit>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <limits>
#include <optional>
#include <random>
#include <sstream>
#include <string>
#include <vector>

#include "impact_rule.hpp"
#include "monitor.hpp"
#include "monitor_learned_set.hpp"

namespace {

using monitor::impact::Lines;
using monitor::impact::Run;
namespace impact = monitor::impact;
namespace learned_set = monitor::learned_set;

constexpr std::array<float, 3> floors{0.1f, 0.5f, 6.0f};
constexpr uint32_t horizon = 3600;
constexpr uint32_t min_learned = 30;
constexpr uint32_t recompute_every = 10;
constexpr uint32_t apply_delay = 2;
constexpr uint32_t post_s = 2;
constexpr uint32_t max_s = 30;

std::array<learned_set::Block, learned_set::max_blocks> scratch_blocks;
std::array<float, learned_set::hour_windows> scratch_values;
learned_set::Snapshot scratch{scratch_values, scratch_blocks};
int failures = 0;

float parse(const std::string &text)
{
    if (text == "inf") {
        return std::numeric_limits<float>::infinity();
    }
    if (text == "-inf") {
        return -std::numeric_limits<float>::infinity();
    }
    return std::stof(text);
}

std::vector<float> read_floats(std::istream &in, size_t count)
{
    std::vector<float> out(count);
    std::string token;
    for (auto &value : out) {
        in >> token;
        value = parse(token);
    }
    return out;
}

bool close(float actual, float expected, double tolerance)
{
    if (std::isinf(expected) || std::isinf(actual)) {
        return actual == expected;
    }
    return std::fabs(static_cast<double>(actual) - expected) <=
           tolerance * std::max(1e-6, std::fabs(static_cast<double>(expected)));
}

// Lines of one channel from its learned set, as monitor.cpp computes them.
Lines lines_of(const std::vector<float> &values, size_t feature, float q, float k, float z,
               uint32_t *members = nullptr)
{
    const auto count = static_cast<uint32_t>(values.size());
    scratch.prepare(count, count);
    assert(scratch.block_count == 0 && scratch.raw_count == count);
    std::copy(values.begin(), values.end(), scratch.raw.begin());
    const auto stats = scratch.stats(q, z > 0.0f);
    const float floor = floors[feature];
    const float margin = k * stats.spread;
    const float on = std::max(stats.hi + margin, floor);
    const float off = std::max(stats.hi + 0.5f * margin, monitor::off_floor_ratio * floor);
    if (members != nullptr) {
        *members = stats.cluster.members;
    }
    return impact::fit(stats.center, stats.spread, on, off, k, floor, z, feature, stats.cluster);
}

void check_fit(std::istream &in, const std::string &header)
{
    std::istringstream head(header);
    std::string word;
    size_t feature = 0;
    size_t count = 0;
    std::string floor, q, k, z;
    head >> word >> feature >> floor >> q >> k >> z >> count;
    const auto values = read_floats(in, count);
    const auto expected = read_floats(in, 5);
    uint32_t expected_members = 0;
    in >> expected_members;
    uint32_t members = 0;
    const Lines got = lines_of(values, feature, parse(q), parse(k), parse(z), &members);
    const std::array<float, 5> actual{got.on, got.off, got.body_on, got.body_off, got.split};
    bool ok = members == expected_members;
    for (size_t i = 0; i < actual.size(); ++i) {
        ok = ok && close(actual[i], expected[i], 1e-4);
    }
    if (!ok) {
        ++failures;
        std::printf("FAIL fit feature %zu n %zu: members %u/%u", feature, count, members,
                    expected_members);
        for (size_t i = 0; i < actual.size(); ++i) {
            std::printf(" %.7g/%.7g", actual[i], expected[i]);
        }
        std::printf("\n");
    }
}

struct Start {
    size_t window;
    size_t channel;
    bool sustained;
    bool operator==(const Start &other) const
    {
        // The channel is compared only for a sustained rise: the firmware picks the channel
        // of a rise by distance in spreads, the replay by ratio to the trigger.
        return window == other.window && sustained == other.sustained &&
               (!sustained || channel == other.channel);
    }
};

struct Settings {
    float q, k, z;
    bool run;
    uint32_t learn;
    bool fixed;
};

struct Band {
    std::vector<Lines> lines;
};

Band compute_band(const std::vector<std::vector<float>> &sets, const Settings &s)
{
    Band band;
    for (size_t c = 0; c < sets.size(); ++c) {
        const auto &set = sets[c];
        const size_t first = set.size() > horizon ? set.size() - horizon : 0;
        band.lines.push_back(lines_of({set.begin() + first, set.end()}, c % 3, s.q, s.k, s.z));
    }
    return band;
}

// rules.replay for rules without probes, gap gate and recurrence.
std::vector<Start> replay(const std::vector<std::vector<float>> &rows, const Settings &s)
{
    const size_t channels = rows[0].size();
    const uint32_t target = std::max(s.learn, min_learned);
    std::vector<std::vector<float>> sets(channels);
    std::optional<Band> band;
    struct Job {
        size_t at;
        Band band;
        uint32_t basis;
    };
    std::optional<Job> job;
    std::optional<size_t> armed_at;
    uint32_t learned = 0, since_request = 0, basis = 0;
    bool in_event = false;
    uint32_t quiet = 0, length = 0;
    std::vector<Run> runs(channels, Run{0, 0});
    std::vector<uint8_t> ended(channels, 0);
    std::optional<size_t> held;
    std::vector<Start> starts;
    for (size_t i = 0; i < rows.size(); ++i) {
        const auto &row = rows[i];
        if (job && i >= job->at && !in_event) {
            band = job->band;
            basis = job->basis;
            job.reset();
            if (!armed_at) {
                // While learning, every window is in the set: the longest run over all of them.
                for (size_t c = 0; c < channels; ++c) {
                    Run scan{0, 0};
                    uint8_t best = 0;
                    for (size_t j = 0; j < i; ++j) {
                        impact::advance(scan, rows[j][c], band->lines[c].body_on);
                        best = std::max(best, scan.run);
                    }
                    runs[c].longest = best;
                }
            }
            if (!armed_at && basis >= target) {
                armed_at = i;
            }
        }
        const bool armed = armed_at.has_value();
        bool sustained = false;
        if (band) {
            for (size_t c = 0; c < channels; ++c) {
                const auto &line = band->lines[c];
                ended[c] = impact::advance(runs[c], row[c], line.body_on);
                sustained =
                    sustained || (s.run && impact::sustained(runs[c], std::isfinite(line.split)));
            }
        }
        if (armed && in_event) {
            bool calm = true;
            for (size_t c = 0; c < channels; ++c) {
                const auto &line = band->lines[c];
                calm = calm && row[c] <= (held == c ? line.body_off : line.off);
            }
            quiet = calm ? quiet + 1 : 0;
            ++length;
            in_event = quiet < post_s && length < max_s;
            continue;
        }
        bool rise = false;
        if (armed) {
            for (size_t c = 0; c < channels; ++c) {
                rise = rise || row[c] > band->lines[c].on;
            }
        }
        if (armed && (rise || sustained)) {
            size_t best = 0;
            double score = -std::numeric_limits<double>::infinity();
            for (size_t c = 0; c < channels; ++c) {
                const double value = rise ? static_cast<double>(row[c]) / band->lines[c].on
                                          : static_cast<double>(runs[c].run) - runs[c].longest;
                if (value > score) {
                    score = value;
                    best = c;
                }
            }
            starts.push_back({i, best, !rise});
            in_event = true;
            quiet = 0;
            length = 1;
            held = rise ? std::nullopt : std::optional<size_t>(best);
            continue;
        }
        if (band && !(armed && s.fixed)) {
            for (size_t c = 0; c < channels; ++c) {
                runs[c].longest = std::max(runs[c].longest, ended[c]);
            }
        }
        if (armed && s.fixed) {
            continue;
        }
        bool any = false;
        for (size_t c = 0; c < channels; ++c) {
            if (!armed || row[c] <= band->lines[c].off) {
                sets[c].push_back(row[c]);
                any = true;
            }
        }
        if (any) {
            ++learned;
            ++since_request;
        }
        if (!job &&
            (since_request >= recompute_every || (!armed && learned >= target && target > basis))) {
            job = Job{i + apply_delay, compute_band(sets, s), learned};
            since_request = 0;
        }
    }
    return starts;
}

void check_case(std::istream &in, const std::string &header)
{
    std::istringstream head(header);
    std::string word, name;
    size_t channels = 0, windows = 0;
    uint32_t learn = 0;
    int fixed = 0;
    head >> word >> name >> channels >> learn >> fixed >> windows;
    std::vector<std::vector<float>> rows;
    for (size_t i = 0; i < windows; ++i) {
        rows.push_back(read_floats(in, channels));
    }
    std::string line;
    in >> std::ws;
    while (in.peek() == 'r') {
        std::getline(in, line);
        std::istringstream rule(line);
        std::string label, q, k, z;
        int run = 0;
        size_t count = 0;
        rule >> word >> label >> q >> k >> z >> run >> count;
        std::vector<Start> expected;
        for (size_t i = 0; i < count; ++i) {
            Start start{};
            int sustained = 0;
            in >> start.window >> start.channel >> sustained;
            start.sustained = sustained != 0;
            expected.push_back(start);
        }
        in >> std::ws;
        const Settings settings{parse(q), parse(k), parse(z), run != 0, learn, fixed != 0};
        const auto actual = replay(rows, settings);
        const size_t sustained = static_cast<size_t>(std::count_if(
            actual.begin(), actual.end(), [](const Start &s) { return s.sustained; }));
        if (actual != expected) {
            ++failures;
            std::printf("FAIL replay %s/%s: %zu events, expected %zu\n", name.c_str(),
                        label.c_str(), actual.size(), expected.size());
            for (size_t i = 0; i < std::max(actual.size(), expected.size()); ++i) {
                if (i < actual.size() && i < expected.size() && actual[i] == expected[i]) {
                    continue;
                }
                std::printf("  first difference at event %zu\n", i);
                break;
            }
        } else {
            std::printf("ok replay %s/%s: %zu events (%zu sustained)\n", name.c_str(),
                        label.c_str(), actual.size(), sustained);
        }
    }
}

// Numpy `linear` quantile of sorted values, in double.
double exact_quantile(const std::vector<float> &sorted, double q)
{
    const double position = (sorted.size() - 1) * q;
    const auto lower = static_cast<size_t>(position);
    if (lower + 1 >= sorted.size()) {
        return sorted.back();
    }
    return sorted[lower] +
           (position - lower) * (static_cast<double>(sorted[lower + 1]) - sorted[lower]);
}

// The same search with the runs counted `age` values ago, as the band task does.
uint8_t prepared_run(const learned_set::History &history, float level, uint32_t age)
{
    const uint32_t at = history.seen - std::min(history.seen, age);
    auto scan = learned_set::History::begin_scan(at, level);
    while (scan.end < at) {
        history.extend(scan, std::min<uint32_t>(scan.end + learned_set::copy_chunk, at));
    }
    // The capture task looks at the whole hour when the scan does not cover it.
    const bool usable = history.covers(level, scan);
    assert(usable == (std::min(history.seen, age) <= learned_set::scan_margin));
    return usable ? history.longest_run(level, scan) : history.longest_run(level, history.seen);
}

// A quiet part ends a run: 10 values before it and 10 after it are not 20 in a row.
void check_run_borders()
{
    static learned_set::History history;
    history.seen = 0;
    for (uint32_t i = 0; i < 180; ++i) {
        history.append((i >= 50 && i < 60) || (i >= 120 && i < 130) ? 5.0f : 1.0f);
    }
    for (const uint32_t age : {0U, 55U, 60U, 125U}) {
        assert(prepared_run(history, 1.0f, age) == 10);  // a value on the line is not above it
    }
    assert(history.longest_run(1.0f, history.seen) == 10);
    // A scan of another level is not used.
    auto other = learned_set::History::begin_scan(history.seen, 0.0f);
    history.extend(other, history.seen);
    assert(other.longest == 180);
    assert(history.covers(0.0f, other) && !history.covers(1.0f, other));
    // Everything above the line: the runs of all three pieces join, and the counter saturates.
    for (const uint32_t count : {100U, 200U, 5000U}) {
        history.seen = 0;
        for (uint32_t i = 0; i < count; ++i) {
            history.append(5.0f);
        }
        assert(prepared_run(history, 1.0f, 7) == std::min<uint32_t>(count, impact::run_limit));
    }
}

// History::longest_run passes over quiet parts. It must find what a look at every value finds.
// So must the search with prepared runs, also when they are too old to be used.
void check_longest_run()
{
    std::mt19937 rng(8);
    std::normal_distribution<float> noise(0.0f, 1.0f);
    static learned_set::History history;
    size_t checks = 0;
    size_t longest_found = 0;
    for (const float drift : {0.0f, 0.98f}) {  // independent values, and slow swings with long runs
        history.seen = 0;
        float swing = 0.0f;
        for (uint32_t i = 0; i < 3 * learned_set::hour_windows; ++i) {
            swing = drift * swing + noise(rng);
            history.append(swing);
            if (i % 37 != 0 && i > 200) {
                continue;
            }
            for (const float level : {-20.0f, -0.5f, 0.5f, 1.5f, 3.0f, 20.0f}) {
                Run scan{0, 0};
                uint8_t longest = 0;
                for (uint32_t back = std::min(history.seen, learned_set::hour_windows);
                     back-- > 0;) {
                    impact::advance(scan, history.newest(back), level);
                    longest = std::max(longest, scan.run);
                }
                assert(history.longest_run(level, history.seen) == longest);
                // The search may come later: values added since then change nothing.
                static learned_set::History later;
                later = history;
                for (uint32_t extra = 0; extra < i % (learned_set::snapshot_margin - 60); ++extra) {
                    later.append(extra % 2 == 0 ? 30.0f : -30.0f);
                }
                assert(later.longest_run(level, history.seen) == longest);
                for (const uint32_t age : {0U, 2U, 37U, 60U, 61U, 400U}) {
                    assert(prepared_run(history, level, age) == longest);
                }
                longest_found = std::max<size_t>(longest_found, longest);
                ++checks;
            }
        }
    }
    std::printf("longest run: %zu comparisons, up to %zu\n", checks, longest_found);
}

// The hourly histograms answer the cluster queries within their bin width.
void check_hybrid()
{
    std::mt19937 rng(7);
    std::normal_distribution<float> noise(0.0f, 1.0f);
    std::lognormal_distribution<float> strength(0.0f, 0.5f);
    static learned_set::History history;
    history.seen = 0;
    std::vector<float> all;
    for (uint32_t i = 0; i < 3 * learned_set::hour_windows + 1234; ++i) {
        const float background = 0.05f * (1.0f + 0.01f * noise(rng));
        const float value =
            i % 3 == 0 ? std::sqrt(background * background + 0.002f * std::pow(strength(rng), 2.0f))
                       : background;
        history.append(value);
        all.push_back(value);
    }
    const auto count = static_cast<uint32_t>(all.size());
    scratch.prepare(history.seen, count);
    history.copy_raw(history.seen, 0, scratch.raw.data(), scratch.raw_count);
    for (uint32_t i = 0; i < scratch.block_count; ++i) {
        scratch.blocks[i] = history.block(scratch.next_block - 1 - i);
    }
    assert(scratch.block_count == 3);
    const float q = 0.99f;
    const auto stats = scratch.stats(q, true);
    std::sort(all.begin(), all.end());
    const float split = impact::split(stats.center, stats.spread);
    const auto members =
        static_cast<uint32_t>(all.end() - std::upper_bound(all.begin(), all.end(), split));
    const auto level = impact::levels(members, count, q);
    const std::array<std::pair<float, double>, 4> pairs{{
        {stats.cluster.a, exact_quantile(all, level.a)},
        {stats.cluster.b, exact_quantile(all, level.b)},
        {stats.cluster.c, exact_quantile(all, level.c)},
        {stats.cluster.body_hi, exact_quantile(all, level.body)},
    }};
    bool ok = stats.cluster.members > 1000 &&
              std::abs(static_cast<int>(stats.cluster.members) - static_cast<int>(members)) <= 3;
    for (const auto &[got, want] : pairs) {
        ok = ok && std::fabs(got - want) <= 0.02 * want;
    }
    if (!ok) {
        ++failures;
        std::printf(
            "FAIL hybrid cluster: members %u/%u, A %.6g/%.6g, B %.6g/%.6g, C %.6g/%.6g, "
            "body %.6g/%.6g\n",
            stats.cluster.members, members, pairs[0].first, pairs[0].second, pairs[1].first,
            pairs[1].second, pairs[2].first, pairs[2].second, pairs[3].first, pairs[3].second);
    } else {
        std::printf("ok hybrid cluster: %u members over %u values\n", stats.cluster.members, count);
    }
}

// The values that the quantiles of a snapshot stand for, one by one. Read before stats(), which
// changes the blocks.
std::vector<float> values_of(const learned_set::Snapshot &set, uint32_t count)
{
    std::vector<float> all(set.raw.begin(), set.raw.begin() + set.raw_count);
    for (uint32_t i = 0; i < set.block_count; ++i) {
        const auto &block = set.blocks[i];
        std::vector<float> hour;
        for (uint16_t b = 0; b < block.size; ++b) {
            const auto edge = [&](uint32_t index) {
                return std::bit_cast<float>(index << (15 + block.shift));
            };
            const uint32_t index = block.bins[b].index;
            const float low = edge(index);
            const float high = std::min(edge(index + 1), std::numeric_limits<float>::max());
            for (uint32_t j = 0; j < block.bins[b].count; ++j) {
                const float part = static_cast<float>(2 * j + 1) /
                                   static_cast<float>(2 * uint32_t{block.bins[b].count});
                hour.push_back(low < std::numeric_limits<float>::min() ? 0.0f
                                                                       : low + (high - low) * part);
            }
        }
        assert(hour.size() == learned_set::hour_windows);
        // Of the oldest hour only as many values count as the horizon still needs, evenly picked.
        const uint32_t needed = std::min<uint32_t>(count - static_cast<uint32_t>(all.size()),
                                                   learned_set::hour_windows);
        for (uint32_t j = 0; j < needed; ++j) {
            all.push_back(hour[(2 * j + 1) * learned_set::hour_windows / (2 * needed)]);
        }
    }
    assert(all.size() == count);
    std::sort(all.begin(), all.end());
    return all;
}

// The search over the hourly histograms gives exactly the quantiles of their values, for many
// kinds of learned sets, horizons and places within the running hour.
void check_hybrid_search()
{
    std::mt19937 rng(11);
    std::normal_distribution<float> noise(0.0f, 1.0f);
    std::uniform_real_distribution<float> flat(0.0f, 1.0f);
    static learned_set::History history;
    const auto exact = [](const std::vector<float> &sorted, double q) {
        return static_cast<float>(exact_quantile(sorted, q));
    };
    size_t sets = 0, clusters = 0;
    for (int kind = 0; kind < 6; ++kind) {
        history.seen = 0;
        float level = 0.03f;
        const uint32_t total = 25 * learned_set::hour_windows + 1800;
        for (uint32_t i = 0; i < total; ++i) {
            float value = 0.0f;
            switch (kind) {
                case 0:  // a quiet machine
                    value = 0.05f * (1.0f + 0.01f * noise(rng));
                    break;
                case 1:  // wide, with impacts
                    value = (0.02f + 0.0236f * flat(rng)) * (rng() % 20 == 0 ? 12.0f : 1.0f);
                    break;
                case 2:  // the level wanders, as far as the blocks are coarsened
                    level *= std::exp(0.02f * noise(rng));
                    level = std::clamp(level, 1e-4f, 1e3f);
                    value = level;
                    break;
                case 3:  // the same value again and again
                    value = 1.5f;
                    break;
                case 4:  // few different values, among them zero
                    value = 0.25f * static_cast<float>(rng() % 5);
                    break;
                default:  // two levels
                    value = (i / 5000 % 2 ? 0.4f : 0.1f) * (1.0f + 0.02f * noise(rng));
                    break;
            }
            history.append(value);
            const bool look = i + 1 == learned_set::hour_windows + 1 ||
                              i + 1 == 2 * learned_set::hour_windows || i + 1 == total ||
                              (i > learned_set::hour_windows && rng() % 20000 == 0);
            if (!look) {
                continue;
            }
            for (const uint32_t horizon : {3601U, 5000U, 7200U, 40000U, 86400U}) {
                const uint32_t count = std::min(history.seen, horizon);
                if (count <= learned_set::hour_windows) {
                    continue;
                }
                scratch.prepare(history.seen, count);
                history.copy_raw(history.seen, 0, scratch.raw.data(), scratch.raw_count);
                for (uint32_t b = 0; b < scratch.block_count; ++b) {
                    scratch.blocks[b] = history.block(scratch.next_block - 1 - b);
                }
                const auto all = values_of(scratch, count);
                const float q = sets % 2 ? 0.99f : 0.995f;
                const auto stats = scratch.stats(q, true);
                const float center = exact(all, 0.5);
                std::vector<float> distance;
                for (const float value : all) {
                    distance.push_back(value < center ? center - value : value - center);
                }
                std::sort(distance.begin(), distance.end());
                const float split = impact::split(stats.center, stats.spread);
                const auto members = static_cast<uint32_t>(
                    all.end() - std::upper_bound(all.begin(), all.end(), split));
                assert(stats.center == center);
                assert(stats.spread == 1.4826f * exact(distance, 0.5));
                assert(stats.lo == exact(all, 1.0f - q));
                assert(stats.hi == exact(all, q));
                assert((stats.cluster.members > 0) == impact::active(members, count, q, split));
                if (stats.cluster.members > 0) {
                    const auto levels = impact::levels(members, count, q);
                    assert(stats.cluster.members == members);
                    assert(stats.cluster.a == exact(all, levels.a));
                    assert(stats.cluster.b == exact(all, levels.b));
                    assert(stats.cluster.c == exact(all, levels.c));
                    assert(stats.cluster.body_hi == exact(all, levels.body));
                    ++clusters;
                }
                ++sets;
            }
        }
    }
    assert(sets > 100 && clusters > 10);
    std::printf("ok hybrid search: %zu sets, %zu with a cluster\n", sets, clusters);
}

void check_run()
{
    Run run{0, 0};
    for (int i = 0; i < 300; ++i) {
        impact::advance(run, 2.0f, 1.0f);
    }
    assert(run.run == impact::run_limit);
    assert(impact::advance(run, 0.5f, 1.0f) == impact::run_limit && run.run == 0);
    run.longest = 3;
    for (int i = 0; i < 4; ++i) {
        impact::advance(run, 2.0f, 1.0f);
    }
    assert(!impact::sustained(run, true));
    impact::advance(run, 2.0f, 1.0f);
    assert(impact::sustained(run, true) && !impact::sustained(run, false));
    run = {impact::run_limit, 253};
    assert(!impact::sustained(run, true));
    // Without an active cluster or with the rule off the lines are the stage A lines.
    const Lines off = impact::fit(1.0f, 0.1f, 2.0f, 1.5f, 3.0f, 0.1f, 0.0f, 0, {20, 3, 4, 5, 1});
    assert(off.on == 2.0f && off.body_on == 2.0f && std::isinf(off.split));
}

}  // namespace

int main(int argc, char **argv)
{
    check_run();
    check_longest_run();
    check_run_borders();
    check_hybrid();
    check_hybrid_search();
    if (argc < 2) {
        std::printf("usage: impact_rule_test <tests/fixtures/impact_rule.txt>\n");
        return 2;
    }
    std::ifstream in(argv[1]);
    if (!in) {
        std::printf("cannot open %s\n", argv[1]);
        return 2;
    }
    std::string line;
    size_t fits = 0, cases = 0;
    while (std::getline(in, line)) {
        if (line.rfind("fit ", 0) == 0) {
            check_fit(in, line);
            std::getline(in, line);
            ++fits;
        } else if (line.rfind("case ", 0) == 0) {
            check_case(in, line);
            ++cases;
        }
    }
    std::printf("%zu fits, %zu cases, %d failures\n", fits, cases, failures);
    return failures == 0 && fits > 0 && cases > 0 ? 0 : 1;
}
