#pragma once

// Reader of the bearing case files that tools/research/order_analysis/bearing_core_cases.py
// writes, and the CSV line of one result. Shared by tests/bearing_test.cpp and
// tools/bearing_replay.cpp. Little-endian, no padding:
//
//   "BRG1"  uint32 count, then per case
//   uint32  samples, uint32 pulses, int32 kind, int32 pulses per revolution, int32 balls
//   float64 lsb in g, ball mm, pitch mm, angle in degrees, band low Hz, band high Hz
//   kind 0: samples x int16 counts      kind 1: samples x float32 g      kind 2: silence
//   pulses x float64 seconds
//
// The spectrum file has "BRS1", uint32 count, then per case uint32 lines, uint32 revolutions,
// uint32 repaired, 4 x float64 orders, lines x float32.

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include "bearing.hpp"

namespace bearing_cases {

struct Case {
    std::vector<float> samples;
    std::vector<double> pulses;
    bearing::Config config{};
};

struct SpectrumCase {
    std::vector<float> envelope;
    std::array<double, bearing::kComponents> orders{};
    uint32_t revolutions = 0;
    uint32_t repaired = 0;
};

class Reader {
public:
    Reader(const std::string &path, const char *magic)
        : file_(std::fopen(path.c_str(), "rb"), &std::fclose)
    {
        char head[4];
        ok_ = file_ && std::fread(head, 1, 4, file_.get()) == 4 && std::memcmp(head, magic, 4) == 0;
        count_ = value<uint32_t>();
    }

    bool ok() const
    {
        return ok_;
    }
    uint32_t count() const
    {
        return ok_ ? count_ : 0;
    }

    Case next_case()
    {
        Case c;
        const uint32_t samples = value<uint32_t>();
        const uint32_t pulses = value<uint32_t>();
        const int32_t kind = value<int32_t>();
        c.config.pulses_per_rev = value<int32_t>();
        c.config.geometry.balls = value<int32_t>();
        const double lsb = value<double>();
        c.config.geometry.ball_mm = value<double>();
        c.config.geometry.pitch_mm = value<double>();
        c.config.geometry.angle_deg = value<double>();
        c.config.band_low_hz = value<double>();
        c.config.band_high_hz = value<double>();
        if (kind == 0) {
            for (const int16_t count : values<int16_t>(samples)) {
                c.samples.push_back(static_cast<float>(count) * static_cast<float>(lsb));
            }
        } else if (kind == 1) {
            c.samples = values<float>(samples);
        } else {
            c.samples.assign(ok_ ? samples : 0, 0.0f);
        }
        c.pulses = values<double>(pulses);
        return c;
    }

    SpectrumCase next_spectrum()
    {
        SpectrumCase c;
        const uint32_t lines = value<uint32_t>();
        c.revolutions = value<uint32_t>();
        c.repaired = value<uint32_t>();
        for (double &order : c.orders) {
            order = value<double>();
        }
        c.envelope = values<float>(lines);
        return c;
    }

private:
    template <typename T>
    T value()
    {
        T out{};
        ok_ = ok_ && std::fread(&out, sizeof out, 1, file_.get()) == 1;
        return out;
    }

    template <typename T>
    std::vector<T> values(size_t count)
    {
        std::vector<T> out(ok_ ? count : 0);
        ok_ = ok_ && std::fread(out.data(), sizeof(T), count, file_.get()) == count;
        return out;
    }

    std::unique_ptr<std::FILE, int (*)(std::FILE *)> file_;
    bool ok_ = false;
    uint32_t count_ = 0;
};

// Owns the work buffers of one analysis.
class Buffers {
public:
    Buffers()
        : envelope_(bearing::kWindowSamples),
          fft_(bearing::Work::kFftFloats),
          table_(bearing::Work::kTableFloats)
    {
        bearing::fill_table(table_);
    }

    bearing::Work work()
    {
        return {envelope_, fft_, table_};
    }

private:
    std::vector<float> envelope_;
    std::vector<float> fft_;
    std::vector<float> table_;
};

}  // namespace bearing_cases
