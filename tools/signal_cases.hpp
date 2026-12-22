#pragma once

// Reader of the case files of tools/research/order_analysis/signal_check_cases.py, shared by
// tests/signal_check_test.cpp and tools/signal_check_replay.cpp. Little-endian, no padding:
//   "SIG1"  uint32 count, then per case: uint32 samples, float64 reference RMS in counts,
//   samples x int16 counts at the sensor rate

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include "signal_check.hpp"

namespace signal_cases {

class Reader {
public:
    explicit Reader(const std::string &path) : file_(std::fopen(path.c_str(), "rb"), &std::fclose)
    {
        char head[4];
        ok_ =
            file_ && std::fread(head, 1, 4, file_.get()) == 4 && std::memcmp(head, "SIG1", 4) == 0;
        read(&count_, 1);
    }

    bool ok() const
    {
        return ok_;
    }
    uint32_t count() const
    {
        return ok_ ? count_ : 0;
    }

    signal_check::Report next()
    {
        uint32_t samples = 0;
        double reference = 0.0;
        read(&samples, 1);
        read(&reference, 1);
        counts_.assign(ok_ ? samples : 0, 0);
        read(counts_.data(), counts_.size());
        check_.begin();
        for (const int16_t count : counts_) {
            check_.add(count);
        }
        return check_.finish(reference);
    }

private:
    template <typename T>
    void read(T *out, size_t count)
    {
        ok_ = ok_ && std::fread(out, sizeof(T), count, file_.get()) == count;
    }

    std::unique_ptr<std::FILE, int (*)(std::FILE *)> file_;
    bool ok_ = false;
    uint32_t count_ = 0;
    std::vector<int16_t> counts_;
    signal_check::AxisCheck check_;
};

}  // namespace signal_cases
