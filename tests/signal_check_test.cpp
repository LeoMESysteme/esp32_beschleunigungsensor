// Host tests of the signal check against the Python prototype. Argument: the folder
// tests/fixtures/signal, written by tools/research/order_analysis/signal_check_cases.py.
//
// Tolerances, fixed on 2026-12-22 before the first comparison:
//   problems, samples, clipped samples, longest run, blocks   equal
//   RMS and peak ratio                                        1e-6 relative

#include <cmath>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "../tools/signal_cases.hpp"

namespace {

int failures = 0;

void check(bool ok, const std::string &what)
{
    if (!ok) {
        ++failures;
        std::printf("FAILED: %s\n", what.c_str());
    }
}

bool near(double actual, double expected)
{
    return actual == expected || std::fabs(actual - expected) <= 1e-6 * std::fabs(expected);
}

// The rules ignore what follows max_samples: a rail there must not count.
void test_limit()
{
    signal_check::AxisCheck axis;
    axis.begin();
    for (uint32_t i = 0; i < signal_check::max_samples; ++i) {
        axis.add(static_cast<int16_t>(i % 2 ? 500 : -500));
    }
    for (int i = 0; i < 10'000; ++i) {
        axis.add(INT16_MAX);
    }
    const signal_check::Report r = axis.finish();
    check(r.usable() && r.samples == signal_check::max_samples && r.clipped == 0, "window limit");
    // begin() forgets the old cycle.
    axis.begin();
    check(axis.finish().problems == signal_check::problem::too_short, "restart");
}

}  // namespace

int main(int argc, char **argv)
{
    if (argc != 2) {
        std::printf("usage: signal_check_test fixtures\n");
        return 2;
    }
    const std::string folder = argv[1];
    signal_cases::Reader reader(folder + "/cases.bin");
    std::ifstream table(folder + "/cases.csv");
    std::string line;
    std::getline(table, line);
    uint32_t cases = 0;
    while (std::getline(table, line)) {
        std::stringstream fields(line);
        std::string name;
        std::string field;
        std::getline(fields, name, ',');
        std::vector<double> want;
        while (std::getline(fields, field, ',')) {
            want.push_back(std::stod(field));
        }
        const signal_check::Report r = reader.next();
        if (!reader.ok() || want.size() != 7) {
            check(false, "read " + name);
            break;
        }
        ++cases;
        check(r.problems == want[0], name + " problems " + std::to_string(r.problems));
        check(r.samples == want[1] && r.clipped == want[2], name + " samples or clipped");
        check(r.longest_run == want[3], name + " run " + std::to_string(r.longest_run));
        check(r.blocks == want[4], name + " blocks " + std::to_string(r.blocks));
        check(near(r.rms_counts, want[5]), name + " RMS");
        check(near(r.peak_ratio, want[6]), name + " peak ratio");
    }
    check(cases > 0 && cases == reader.count(), "cases.bin fits cases.csv");
    test_limit();
    std::printf("signal check: %u cases, %d failures\n", cases, failures);
    return failures == 0 ? 0 : 1;
}
