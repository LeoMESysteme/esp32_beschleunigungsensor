// Runs the bearing core (main/bearing.cpp) over a case file on the PC and prints one CSV line
// per case, for tools/research/order_analysis/bearing_core_compare.py. scripts/check_setup.ps1
// -Keep leaves it as build-host/bearing_replay.exe.
//
//   bearing_replay cases.bin          results
//   bearing_replay --time cases.bin   run time on this PC, not on the ESP32-S3

#include <chrono>
#include <cstdio>
#include <cstring>

#include "bearing_cases.hpp"

int main(int argc, char **argv)
{
    const bool timed = argc == 3 && std::strcmp(argv[1], "--time") == 0;
    if (argc != 2 && !timed) {
        std::fprintf(stderr, "usage: bearing_replay [--time] cases.bin\n");
        return 2;
    }
    bearing_cases::Reader reader(argv[argc - 1], "BRG1");
    bearing_cases::Buffers buffers;
    for (uint32_t i = 0; i < reader.count(); ++i) {
        const bearing_cases::Case c = reader.next_case();
        if (!reader.ok()) {
            break;
        }
        if (timed) {
            constexpr int kRuns = 20;
            bearing::Result result;
            const auto begin = std::chrono::steady_clock::now();
            for (int run = 0; run < kRuns; ++run) {
                result = bearing::analyse(c.samples, c.pulses, c.config, buffers.work());
            }
            const std::chrono::duration<double, std::milli> spent =
                std::chrono::steady_clock::now() - begin;
            std::printf("%u,%zu samples,%u points,%.3f ms on this PC\n", i, c.samples.size(),
                        result.fft_size, spent.count() / kRuns);
            continue;
        }
        const bearing::Result r = bearing::analyse(c.samples, c.pulses, c.config, buffers.work());
        std::printf("%u,%d,%s,%.12g,%u,%u,%u", i, static_cast<int>(r.state),
                    bearing::reason_text(r.reason), r.speed_rpm, r.repaired, r.revolutions,
                    r.fft_size);
        for (const bearing::ComponentResult &part : r.components) {
            std::printf(",%.6f,%.6f,%.6f,%d,%d", part.order, static_cast<double>(part.score_db),
                        static_cast<double>(part.confidence), part.suspect ? 1 : 0, part.owner);
        }
        std::printf("\n");
    }
    if (!reader.ok()) {
        std::fprintf(stderr, "bearing_replay: cannot read the case file\n");
        return 1;
    }
    return 0;
}
