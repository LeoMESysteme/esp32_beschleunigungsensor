// Runs the signal check (main/signal_check.cpp) over a case file on the PC, one CSV line per
// case, for tools/research/order_analysis/signal_check_compare.py. scripts/check_setup.ps1 -Keep
// leaves it as build-host/signal_check_replay.exe.

#include <cstdio>

#include "signal_cases.hpp"

int main(int argc, char **argv)
{
    if (argc != 2) {
        std::fprintf(stderr, "usage: signal_check_replay cases.bin\n");
        return 2;
    }
    signal_cases::Reader reader(argv[1]);
    for (uint32_t i = 0; i < reader.count(); ++i) {
        const signal_check::Report r = reader.next();
        if (!reader.ok()) {
            break;
        }
        std::printf("%u,%u,%u,%u,%u,%.17g,%.17g\n", r.problems, r.samples, r.clipped, r.longest_run,
                    r.blocks, r.rms_counts, r.peak_ratio);
    }
    if (!reader.ok()) {
        std::fprintf(stderr, "signal_check_replay: cannot read the case file\n");
        return 1;
    }
    return 0;
}
