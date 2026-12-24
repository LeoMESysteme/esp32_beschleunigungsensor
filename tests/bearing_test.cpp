// Host tests of the bearing core against the Python prototype. Argument: the folder
// tests/fixtures/bearing, written by tools/research/order_analysis/bearing_core_cases.py.
//
// Tolerances against Python, fixed on 2026-12-22 before the first comparison:
//   state, reason, repaired pulses, revolutions, suspect, owner   equal
//   speed                                                         1e-9 relative
//   orders                                                        1e-6
//   score from the samples                                        0.1 dB
//   confidence from the samples                                   0.1 / 16 + 0.0005
//   score and confidence from a given spectrum (contract.md)      0.001
// The step from no evidence to a suspect is 6 dB, so 0.1 dB cannot be seen in a diagnosis.
// The fixture script refuses cases within 0.1 dB of a decision limit.

#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstdio>
#include <fstream>
#include <limits>
#include <numbers>
#include <sstream>
#include <string>
#include <vector>

#include "../tools/bearing_cases.hpp"
#include "bearing.hpp"
#include "signal_check.hpp"

namespace {

constexpr double kScoreTolerance = 0.1;
constexpr double kConfidenceTolerance = 0.1 / 16 + 0.0005;
constexpr double kRuleTolerance = 0.001;

int checks = 0;
int failures = 0;

void check(bool ok, const std::string &what)
{
    ++checks;
    if (!ok) {
        ++failures;
        std::printf("FAILED: %s\n", what.c_str());
    }
}

void check_near(double actual, double expected, double tolerance, const std::string &what)
{
    char text[96];
    std::snprintf(text, sizeof text, ": %.9g, expected %.9g within %.3g", actual, expected,
                  tolerance);
    check(std::fabs(actual - expected) <= tolerance, what + text);
}

struct Expected {
    std::string name;
    int state = 0;
    std::string reason;
    double rpm = 0;
    uint32_t repaired = 0;
    uint32_t revolutions = 0;
    std::array<bearing::ComponentResult, bearing::kComponents> components{};
};

std::vector<Expected> read_expected(const std::string &path)
{
    std::ifstream file(path);
    std::string line;
    std::getline(file, line);
    std::vector<Expected> rows;
    while (std::getline(file, line)) {
        std::stringstream fields(line);
        std::string field;
        const auto next = [&] {
            std::getline(fields, field, ',');
            return field;
        };
        Expected row;
        row.name = next();
        row.state = std::stoi(next());
        row.reason = next();
        row.rpm = std::stod(next());
        row.repaired = static_cast<uint32_t>(std::stoul(next()));
        row.revolutions = static_cast<uint32_t>(std::stoul(next()));
        for (bearing::ComponentResult &c : row.components) {
            c.order = std::stod(next());
            c.score_db = std::stof(next());
            c.confidence = std::stof(next());
            c.suspect = std::stoi(next()) != 0;
            c.owner = static_cast<int8_t>(std::stoi(next()));
        }
        rows.push_back(row);
    }
    return rows;
}

constexpr std::array<const char *, bearing::kComponents> kNames = {"BPFO", "BPFI", "BSF", "FTF"};

// Returns the largest score difference.
double compare(const std::array<bearing::ComponentResult, bearing::kComponents> &actual,
               const Expected &expected, double score_tolerance, double confidence_tolerance)
{
    double largest = 0.0;
    for (size_t key = 0; key < bearing::kComponents; ++key) {
        const std::string what = expected.name + " " + kNames[key];
        const bearing::ComponentResult &a = actual[key];
        const bearing::ComponentResult &e = expected.components[key];
        check_near(a.order, e.order, 1e-6, what + " order");
        check_near(a.score_db, e.score_db, score_tolerance, what + " score");
        check_near(a.confidence, e.confidence, confidence_tolerance, what + " confidence");
        check(a.suspect == e.suspect, what + " suspect");
        check(a.owner == e.owner, what + " owner");
        largest = std::max(largest, std::fabs(static_cast<double>(a.score_db) - e.score_db));
    }
    return largest;
}

void test_golden_cases(const std::string &folder)
{
    const std::vector<Expected> expected = read_expected(folder + "/signals.csv");
    bearing_cases::Reader reader(folder + "/signals.bin", "BRG1");
    check(!expected.empty() && reader.count() == expected.size(), "signals.bin fits signals.csv");
    bearing_cases::Buffers buffers;
    double largest = 0.0;
    for (const Expected &e : expected) {
        const bearing_cases::Case c = reader.next_case();
        if (!reader.ok()) {
            check(false, "read " + e.name);
            return;
        }
        const bearing::Result r = bearing::analyse(c.samples, c.pulses, c.config, buffers.work());
        check(static_cast<int>(r.state) == e.state, e.name + " state");
        check(bearing::reason_text(r.reason) == e.reason,
              e.name + " reason: " + bearing::reason_text(r.reason));
        check(r.repaired == e.repaired, e.name + " repaired");
        check(r.revolutions == e.revolutions, e.name + " revolutions");
        check_near(r.speed_rpm, e.rpm, 1e-9 * e.rpm, e.name + " speed");
        largest =
            std::max(largest, compare(r.components, e, kScoreTolerance, kConfidenceTolerance));
    }
    std::printf("golden signals: %zu cases, largest score difference %.4f dB\n", expected.size(),
                largest);
}

void test_golden_spectra(const std::string &folder)
{
    const std::vector<Expected> expected = read_expected(folder + "/spectra.csv");
    bearing_cases::Reader reader(folder + "/spectra.bin", "BRS1");
    check(!expected.empty() && reader.count() == expected.size(), "spectra.bin fits spectra.csv");
    double largest = 0.0;
    for (const Expected &e : expected) {
        const bearing_cases::SpectrumCase c = reader.next_spectrum();
        std::vector<float> scratch(3 * c.revolutions + 2);
        std::array<bearing::ComponentResult, bearing::kComponents> components{};
        if (!reader.ok()) {
            check(false, "read " + e.name);
            return;
        }
        bearing::indicators(c.envelope, c.revolutions, c.orders, c.repaired > 0, scratch,
                            components);
        largest = std::max(largest, compare(components, e, kRuleTolerance, kRuleTolerance));
    }
    std::printf("golden spectra: %zu cases, largest score difference %.6f dB\n", expected.size(),
                largest);
}

// The FFT against sums of known tones at every size. Float32 rounding grows with log2 n.
void test_fft()
{
    std::vector<float> table(bearing::Work::kTableFloats);
    bearing::fill_table(table);
    for (size_t n = bearing::kMinFft; n <= bearing::kMaxFft; n *= 2) {
        std::vector<float> data(n + 2);
        const std::array<size_t, 5> bins = {0, 3, n / 4, n / 2 - 5, n / 2};
        for (size_t i = 0; i < n; ++i) {
            double value = 0.0;
            for (size_t tone = 0; tone < bins.size(); ++tone) {
                const size_t turn = bins[tone] * i % n;
                value += static_cast<double>(tone + 1) *
                         std::cos(2 * std::numbers::pi * static_cast<double>(turn) /
                                      static_cast<double>(n) +
                                  0.4);
            }
            data[i] = static_cast<float>(value);
        }
        bearing::real_fft(data, n, table);
        double worst = 0.0;
        for (size_t k = 0; k <= n / 2; ++k) {
            std::complex<double> expected = 0.0;
            for (size_t tone = 0; tone < bins.size(); ++tone) {
                if (bins[tone] == k) {
                    expected = k == 0 || k == n / 2
                                   ? std::complex<double>((tone + 1) * std::cos(0.4))
                                   : std::polar((tone + 1) / 2.0, 0.4);
                }
            }
            const std::complex<double> actual(data[2 * k], data[2 * k + 1]);
            worst = std::max(worst, std::abs(actual / static_cast<double>(n) - expected));
        }
        check_near(worst, 0.0, 2e-6, "FFT of " + std::to_string(n) + " points");
    }
}

struct Signal {
    std::vector<float> samples;
    std::vector<double> pulses;
};

// 1500 rpm with 12 pulses per revolution and a 3 kHz carrier modulated at 90 Hz, order 3.6.
Signal modulated(size_t count)
{
    Signal s;
    for (size_t i = 0; i < count; ++i) {
        const double t = static_cast<double>(i) / bearing::kRateHz;
        const double turn = 2 * std::numbers::pi * t;
        s.samples.push_back(static_cast<float>(
            0.05 * std::sin(25 * turn) + (1 + 0.6 * std::cos(90 * turn)) * std::sin(3000 * turn)));
    }
    for (size_t i = 0; static_cast<double>(i) / 300 < static_cast<double>(count) / 1e4; ++i) {
        s.pulses.push_back(static_cast<double>(i) / 300);
    }
    return s;
}

const bearing::Config kDefault = {{9, 8, 40, 0}, 12};

void test_modulated_carrier()
{
    const Signal s = modulated(20'000);
    bearing_cases::Buffers buffers;
    const bearing::Work work = buffers.work();
    const bearing::Result r = bearing::analyse(s.samples, s.pulses, kDefault, work);
    check(r.state == bearing::State::kOk && r.components[bearing::kBpfo].suspect,
          "modulated carrier is an outer race suspect");
    check_near(r.speed_rpm, 1500, 1e-6, "speed of the modulated carrier");
    const auto lines = work.fft.first(r.bins);
    const auto top = std::max_element(lines.begin(), lines.end());
    check_near(static_cast<double>(top - lines.begin()) / r.revolutions, 3.6, 0.02,
               "largest envelope line");
    // 0.6 g, less the Hann scallop of a line between two bins (at most 15 %).
    check(*top > 0.6 * 0.84 && *top < 0.6 * 1.01, "amplitude of the envelope line");
    check_near(lines[r.revolutions], 0.0, 1e-3, "whole order 1 is removed");
}

void test_in_place_and_invalid_inputs()
{
    Signal s = modulated(20'000);
    bearing_cases::Buffers buffers;
    const bearing::Work work = buffers.work();
    const bearing::Result separate = bearing::analyse(s.samples, s.pulses, kDefault, work);
    std::copy(s.samples.begin(), s.samples.end(), work.envelope.begin());
    const bearing::Result shared =
        bearing::analyse(work.envelope.first(s.samples.size()), s.pulses, kDefault, work);
    for (size_t key = 0; key < bearing::kComponents; ++key) {
        check(separate.components[key].score_db == shared.components[key].score_db,
              "samples in the envelope buffer give the same score");
    }

    const auto reason = [&](const Signal &signal, const bearing::Config &config) {
        const bearing::Result r = bearing::analyse(signal.samples, signal.pulses, config, work);
        return r.state == bearing::State::kInvalid ? r.reason : bearing::Reason::kNone;
    };
    Signal bad = s;
    bad.samples[777] = std::numeric_limits<float>::quiet_NaN();
    check(reason(bad, kDefault) == bearing::Reason::kAcceleration, "NaN sample");
    bad = s;
    bad.pulses[300] = std::numeric_limits<double>::quiet_NaN();
    check(reason(bad, kDefault) == bearing::Reason::kPulseTrain, "NaN pulse");
    bad = s;
    bad.pulses.clear();
    check(reason(bad, kDefault) == bearing::Reason::kPulseTrain, "no pulses");
    for (const int ppr : {0, 257}) {
        check(reason(s, {kDefault.geometry, ppr}) == bearing::Reason::kPulseTrain, "PPR range");
    }
    for (const bearing::Geometry &g :
         {bearing::Geometry{0, 8, 40, 0}, {9, 40, 40, 0}, {9, 8, 40, 90}, {20, 8, 40, 0}}) {
        check(reason(s, {g, 12}) == bearing::Reason::kGeometry, "impossible geometry");
    }
    check(reason(s, {kDefault.geometry, 12, 4000, 2000}) == bearing::Reason::kBand, "band");
    bearing::Work small = work;
    small.envelope = small.envelope.first(100);
    check(bearing::analyse(s.samples, s.pulses, kDefault, small).reason ==
              bearing::Reason::kWorkBuffer,
          "small work buffer");
}

void test_configured_speed()
{
    // 1500 rpm. The pulse times are rounded, so the limits keep clear of the exact value.
    const Signal s = modulated(20'000);
    bearing_cases::Buffers buffers;
    const auto reason = [&](double low, double high) {
        bearing::Config config = kDefault;
        config.min_rpm = low;
        config.max_rpm = high;
        return bearing::analyse(s.samples, s.pulses, config, buffers.work()).reason;
    };
    check(reason(1400, 1600) == bearing::Reason::kNone, "speed inside the configured range");
    check(reason(1501, 0) == bearing::Reason::kConfiguredSpeed, "speed below the range");
    check(reason(0, 1499) == bearing::Reason::kConfiguredSpeed, "speed above the range");
}

void test_unusable_signal_gets_no_diagnosis()
{
    // The samples alone would name the outer race.
    const Signal s = modulated(20'000);
    bearing_cases::Buffers buffers;
    const uint8_t problems = signal_check::problem::clipped | signal_check::problem::knock;
    const bearing::Result bad =
        bearing::diagnose(problems, s.samples, s.pulses, kDefault, buffers.work());
    check(bad.state == bearing::State::kInvalid && bad.reason == bearing::Reason::kSignal &&
              bad.signal_problems == problems,
          "unusable signal is invalid and says why");
    for (const bearing::ComponentResult &part : bad.components) {
        check(!part.suspect && part.score_db == 0.0f && part.order > 0.0,
              "unusable signal has orders and no score");
    }
    const bearing::Result good =
        bearing::diagnose(0, s.samples, s.pulses, kDefault, buffers.work());
    check(good.state == bearing::State::kOk && good.components[bearing::kBpfo].suspect,
          "usable signal is diagnosed");
}

// The warnings of geometry_warnings() in analysis.py for many bearings, written by
// geometry_warning_cases.py.
void test_geometry_warnings(const std::string &folder)
{
    std::ifstream file(folder + "/geometry_warnings.csv");
    std::string line;
    std::getline(file, line);  // heading
    size_t cases = 0, warned = 0;
    while (std::getline(file, line)) {
        std::istringstream in(line);
        bearing::Geometry g{};
        char comma = 0;
        size_t expected = 0;
        in >> g.balls >> comma >> g.ball_mm >> comma >> g.pitch_mm >> comma >> g.angle_deg >>
            comma >> expected;
        check(!in.fail(), "geometry case is readable");
        std::array<bearing::GeometryWarning, bearing::kMaxGeometryWarnings> got{};
        const size_t count = bearing::geometry_warnings(g, got);
        bool same = count == expected;
        for (size_t i = 0; i < expected; ++i) {
            int kind = 0, component = 0, doubled = 0;
            double order = 0.0, near = 0.0;
            in >> comma >> kind >> comma >> component >> comma >> doubled >> comma >> order >>
                comma >> near;
            same = same && !in.fail() && got[i].kind == kind && got[i].component == component &&
                   got[i].doubled == (doubled != 0) && std::fabs(got[i].order - order) < 1e-6 &&
                   std::fabs(got[i].near - near) < 1e-6;
        }
        check(same, "geometry warnings as in Python");
        ++cases;
        warned += expected > 0;
    }
    check(cases >= 300 && warned >= 50 && cases - warned >= 50, "enough geometry cases");
    std::array<bearing::GeometryWarning, bearing::kMaxGeometryWarnings> none{};
    check(bearing::geometry_warnings({0, 0.0, 0.0, 0.0}, none) == 0, "no bearing, no warning");
}

}  // namespace

int main(int argc, char **argv)
{
    if (argc != 2) {
        std::printf("usage: bearing_test <tests/fixtures/bearing>\n");
        return 2;
    }
    test_fft();
    test_modulated_carrier();
    test_in_place_and_invalid_inputs();
    test_configured_speed();
    test_unusable_signal_gets_no_diagnosis();
    test_geometry_warnings(argv[1]);
    test_golden_spectra(argv[1]);
    test_golden_cases(argv[1]);
    std::printf("%d checks, %d failures\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
