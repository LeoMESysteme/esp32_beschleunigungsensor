// Host tests of the healthy reference of the bearing diagnosis. Argument:
// tests/fixtures/bearing_reference.txt, written by
// tools/research/detection_improvements/bearing_reference_cases.py from the Python rule.
//
// Tolerances, fixed before the first comparison: status, band and flags equal, rise 0.0005,
// level ratio 1e-5 relative, line level 0.001 dB (Python rounds to three decimals). The fixture
// script refuses values within 0.0001 of a limit.

#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <span>
#include <string>
#include <vector>

#include "../tools/bearing_cases.hpp"
#include "bearing_reference.hpp"

namespace {

using namespace bearing_reference;

constexpr float NOT_A_NUMBER = std::numeric_limits<float>::quiet_NaN();
constexpr std::array<float, 4> HEALTHY = {60.0f, 72.5f, 48.0f, 35.0f};

// operator>> does not read "nan" everywhere.
float number(std::istream &in)
{
    std::string word;
    in >> word;
    assert(in);
    return std::strtof(word.c_str(), nullptr);
}

Cycle cycle_at(float rpm, float rms = 0.5f, float up = 0.0f)
{
    Cycle cycle{true, false, rpm, rms, HEALTHY};
    for (float &line : cycle.line_db) {
        line += up;
    }
    return cycle;
}

void learn(Reference &reference, float rpm, int cycles = learn_cycles)
{
    for (int i = 0; i < cycles; ++i) {
        assert(reference.update(cycle_at(rpm)).status == Status::learning);
    }
}

bool empty(const Extra &extra)
{
    return !extra.changed && !extra.level_high && !extra.level_low && !extra.notice &&
           std::isnan(extra.level_ratio) &&
           std::all_of(extra.rise.begin(), extra.rise.end(), [](float v) { return std::isnan(v); });
}

void test_golden(const char *path)
{
    std::ifstream file(path);
    std::string word;
    size_t count = 0;
    file >> word >> count;
    assert(file && word == "lines" && count > 0);

    // The line levels, from the same spectra as the golden test of the scoring rules.
    const std::string folder = std::string(path).substr(0, std::string(path).find_last_of("/\\"));
    bearing_cases::Reader spectra(folder + "/bearing/spectra.bin", "BRS1");
    assert(spectra.count() == count);
    float largest_line = 0.0f;
    for (size_t i = 0; i < count; ++i) {
        const bearing_cases::SpectrumCase c = spectra.next_spectrum();
        assert(spectra.ok());
        std::vector<float> scratch(3 * c.revolutions + 2);
        bearing::Result result;
        bearing::indicators(c.envelope, c.revolutions, c.orders, c.repaired > 0, scratch,
                            result.components);
        const Cycle cycle = make_cycle(result, 1.0f);
        for (const float line : cycle.line_db) {
            largest_line = std::max(largest_line, std::fabs(line - number(file)));
        }
    }
    assert(largest_line <= 0.001f);

    float largest_rise = 0.0f;
    size_t cycles = 0;
    size_t compared = 0;
    while (file >> word >> word >> count) {
        Reference reference;
        for (size_t i = 0; i < count; ++i) {
            Cycle cycle;
            cycle.usable = number(file) != 0.0f;
            cycle.rpm = number(file);
            cycle.rms = number(file);
            for (float &line : cycle.line_db) {
                line = number(file);
            }
            const Extra extra = reference.update(cycle);
            assert(static_cast<int>(extra.status) == static_cast<int>(number(file)));
            assert(extra.band == static_cast<int>(number(file)));
            assert(extra.changed == (number(file) != 0.0f));
            assert(extra.level_high == (number(file) != 0.0f));
            assert(extra.level_low == (number(file) != 0.0f));
            assert(!extra.notice);  // nobody confirmed
            const float ratio = number(file);
            assert(std::isnan(ratio) ? std::isnan(extra.level_ratio)
                                     : std::fabs(extra.level_ratio / ratio - 1.0f) <= 1e-5f);
            for (const float rise : extra.rise) {
                const float expected = number(file);
                assert(std::isnan(expected) == std::isnan(rise));
                if (!std::isnan(expected)) {
                    largest_rise = std::max(largest_rise, std::fabs(rise - expected));
                    ++compared;
                }
            }
        }
        cycles += count;
    }
    assert(file.eof() && compared > 0);
    std::printf("golden: %zu cycles, %zu rises, largest difference %.6f, line %.6f dB\n", cycles,
                compared, static_cast<double>(largest_rise), static_cast<double>(largest_line));
    assert(largest_rise <= 0.0005f);
}

void test_confirmation()
{
    Reference reference;
    assert(reference.confirm(1, reference.complete_bands()) == 0);  // nothing learned
    learn(reference, 1500.0f, learn_cycles - 1);
    assert(reference.confirm(1, reference.complete_bands()) == 0);  // not complete
    learn(reference, 1500.0f, 1);

    const Cycle damaged = cycle_at(1500.0f, 0.5f, 20.0f);
    Extra extra = reference.update(damaged);
    assert(extra.status == Status::unconfirmed && extra.changed && !extra.notice);
    assert(reference.confirm(2, reference.complete_bands()) == 0 &&
           reference.confirm(0, reference.complete_bands()) == 0);  // another version
    assert(reference.confirm(1, reference.complete_bands()) == 1 &&
           reference.confirm(1, reference.complete_bands()) == 0);
    extra = reference.update(damaged);
    assert(extra.status == Status::confirmed && extra.changed && extra.notice);
    assert(!reference.update(cycle_at(1500.0f)).notice);
    extra = reference.update(cycle_at(1500.0f, 1.0f));  // twice the level, no line
    assert(extra.level_high && !extra.changed && extra.notice);

    // A band completed after the confirmation needs its own one.
    learn(reference, 3000.0f);
    extra = reference.update(cycle_at(3000.0f, 0.5f, 20.0f));
    assert(extra.status == Status::unconfirmed && extra.changed && !extra.notice);
    assert(reference.confirm(1, reference.complete_bands()) == 1);
    assert(reference.update(cycle_at(3000.0f, 0.5f, 20.0f)).notice);
}

// A complete band never follows a slow rise.
void test_reference_stays()
{
    Reference reference;
    learn(reference, 1500.0f);
    const Bytes before = reference.save();
    for (int i = 0; i < 1000; ++i) {
        reference.update(cycle_at(1500.0f, 0.5f, 0.02f * static_cast<float>(i)));
    }
    assert(reference.save() == before);
}

// The cycles of a finding are learned like any other (the frozen rule), but counted, so that the
// person who confirms can see them.
void test_findings_while_learning()
{
    Reference reference;
    Cycle cycle = cycle_at(1500.0f);
    learn(reference, 1500.0f, 7);
    cycle.finding = true;
    for (int i = 0; i < 5; ++i) {
        reference.update(cycle);
    }
    assert(reference.bands()[0].complete() && reference.bands()[0].findings == 3);
}

void test_bearing_change()
{
    Reference reference(7);
    learn(reference, 1500.0f);
    reference.confirm(1, reference.complete_bands());
    reference.new_bearing();
    assert(reference.version() == 2 && reference.setup() == 7 && reference.bands().empty());
    const Extra extra = reference.compare(cycle_at(1500.0f, 0.5f, 20.0f));
    assert(extra.status == Status::no_band && extra.band == -1 && empty(extra));
    learn(reference, 1500.0f);
    assert(reference.confirm(1, reference.complete_bands()) ==
           0);  // a late confirmation of the old bearing
    assert(reference.update(cycle_at(1500.0f)).status == Status::unconfirmed);
    assert(reference.confirm(2, reference.complete_bands()) == 1);

    reference.change_setup(7);
    assert(reference.version() == 2 && reference.bands().size() == 1);
    reference.change_setup(8);
    assert(reference.version() == 3 && reference.setup() == 8 && reference.bands().empty());
}

void test_unusable_cycles()
{
    Reference reference;
    const float infinite = std::numeric_limits<float>::infinity();
    std::vector<Cycle> bad(8, cycle_at(1500.0f));
    bad[0].usable = false;
    bad[1].rpm = NOT_A_NUMBER;
    bad[2].rpm = 0.0f;
    bad[3].rms = NOT_A_NUMBER;
    bad[4].rms = 0.0f;
    bad[5].line_db[2] = NOT_A_NUMBER;  // not scored
    bad[6].line_db[0] = -infinite;
    bad[7].rpm = infinite;
    for (const Cycle &cycle : bad) {
        const Extra extra = reference.update(cycle);
        assert(extra.status == Status::not_usable && empty(extra) && reference.bands().empty());
    }
    learn(reference, 1500.0f);
    reference.confirm(1, reference.complete_bands());
    for (const Cycle &cycle : bad) {
        const Extra extra = reference.update(cycle);
        assert(extra.status == Status::not_usable && empty(extra));
    }

    // From the core: only state ok counts, and a NaN line stays a NaN.
    bearing::Result result;
    result.speed_rpm = 1500.0;
    for (bearing::ComponentResult &c : result.components) {
        c.line_g = 0.001f;
    }
    assert(!make_cycle(result, 0.5f).usable);
    result.state = bearing::State::kDegraded;
    assert(!make_cycle(result, 0.5f).usable);
    result.state = bearing::State::kOk;
    Cycle cycle = make_cycle(result, 0.5f);
    assert(cycle.usable && !cycle.finding && std::fabs(cycle.line_db[0] - 60.0f) < 1e-4f);
    result.components[1].suspect = true;
    result.components[1].line_g = NOT_A_NUMBER;
    result.components[2].line_g = 0.0f;
    cycle = make_cycle(result, 0.5f);
    assert(cycle.finding && std::isnan(cycle.line_db[1]) && cycle.line_db[2] == -120.0f);
}

void test_speed_bands()
{
    Reference reference;
    learn(reference, 1000.0f);
    assert(reference.compare(cycle_at(1049.0f)).status == Status::unconfirmed);
    assert(reference.compare(cycle_at(951.0f)).status == Status::unconfirmed);
    assert(reference.compare(cycle_at(1051.0f)).status == Status::no_band);
    assert(reference.bands().size() == 1);  // comparing opens no band
    for (size_t i = 1; i < max_bands; ++i) {
        learn(reference, 1000.0f + 200.0f * static_cast<float>(i));
    }
    assert(reference.bands().size() == max_bands);
    const Bytes before = reference.save();
    const Extra extra = reference.update(cycle_at(5000.0f, 5.0f, 40.0f));
    assert(extra.status == Status::no_band && extra.band == -1 && empty(extra));
    assert(reference.save() == before);
}

void test_saved()
{
    Reference reference(42);
    learn(reference, 1500.0f);
    reference.confirm(1, reference.complete_bands());
    learn(reference, 3000.0f, 4);
    const Bytes bytes = reference.save();

    Reference loaded(42);
    assert(loaded.load(bytes, 42) == Loaded::ok && loaded.save() == bytes);
    assert(loaded.version() == 1 && loaded.bands().size() == 2);
    // It goes on learning where it stopped.
    learn(loaded, 3000.0f, learn_cycles - 4);
    assert(loaded.update(cycle_at(3000.0f)).status == Status::unconfirmed);
    assert(loaded.update(cycle_at(1500.0f, 0.5f, 20.0f)).notice);

    // Every single damaged bit is found and leaves the object as it was.
    Reference other(42);
    learn(other, 700.0f);
    const Bytes own = other.save();
    for (size_t bit = 0; bit < 8 * bytes.size(); ++bit) {
        Bytes damaged = bytes;
        damaged[bit / 8] ^= static_cast<uint8_t>(1U << (bit % 8));
        assert(other.load(damaged, 42) == Loaded::damaged && other.save() == own);
    }
    for (size_t size = 0; size < bytes.size(); ++size) {
        assert(other.load(std::span(bytes).first(size), 42) == Loaded::damaged);
    }

    // Right checksum, wrong content.
    const auto sealed = [](Bytes changed) {
        uint32_t crc = 0xFFFFFFFFu;
        for (size_t i = 0; i + 4 < changed.size(); ++i) {
            crc ^= changed[i];
            for (int bit = 0; bit < 8; ++bit) {
                crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
            }
        }
        for (size_t i = 0; i < 4; ++i) {
            changed[changed.size() - 4 + i] = static_cast<uint8_t>(~crc >> (8 * i));
        }
        return changed;
    };
    const auto loads = [&](size_t at, uint8_t value) {
        Bytes changed = bytes;
        changed[at] = value;
        const Loaded result = other.load(sealed(changed), 42);
        assert(result == Loaded::ok || other.save() == own);
        return result;
    };
    const size_t counters = 12 + band_bytes - 4;
    assert(loads(0, 0) == Loaded::damaged);                          // magic
    assert(loads(2, layout + 1) == Loaded::newer);                   // layout
    assert(loads(2, 0) == Loaded::damaged);                          // no such layout
    assert(loads(3, max_bands + 1) == Loaded::damaged);              // bands
    assert(loads(12 + 3, 0xFF) == Loaded::damaged);                  // speed not a number
    assert(loads(counters, learn_cycles + 1) == Loaded::damaged);    // learned too many
    assert(loads(counters, 0) == Loaded::damaged);                   // learned nothing
    assert(loads(counters + band_bytes + 2, 1) == Loaded::damaged);  // confirmed, not complete

    // Learned with another setup: nothing is taken over, and the version goes on.
    assert(other.load(bytes, 43) == Loaded::other_setup);
    assert(other.version() == 2 && other.setup() == 43 && other.bands().empty());
}

void a_band_completed_after_the_look_is_not_confirmed()
{
    bearing_reference::Reference reference;
    bearing_reference::Cycle cycle;
    cycle.usable = true;
    cycle.rms = 1.0f;
    cycle.line_db.fill(40.0f);
    const auto learn = [&](float rpm) {
        cycle.rpm = rpm;
        for (int i = 0; i < 10; ++i) {
            reference.update(cycle);
        }
    };
    learn(1000.0f);
    const uint8_t seen = reference.complete_bands();
    learn(2000.0f);
    assert(seen == 0b01 && reference.complete_bands() == 0b11);
    assert(reference.confirm(1, seen) == 1);
    cycle.rpm = 1000.0f;
    assert(reference.compare(cycle).status == bearing_reference::Status::confirmed);
    cycle.rpm = 2000.0f;
    assert(reference.compare(cycle).status == bearing_reference::Status::unconfirmed);
    assert(reference.confirm(1, 0xFF) == 1);  // bits of unused bands have no effect
}

}  // namespace

int main(int argc, char **argv)
{
    assert(argc == 2);
    test_golden(argv[1]);
    test_confirmation();
    test_reference_stays();
    test_findings_while_learning();
    test_bearing_change();
    test_unusable_cycles();
    test_speed_bands();
    test_saved();
    std::printf("reference: %zu bytes RAM, %zu bytes saved\n", sizeof(Reference), saved_bytes);
    a_band_completed_after_the_look_is_not_confirmed();
    return 0;
}
