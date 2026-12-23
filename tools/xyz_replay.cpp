// Replays an .xyz recording through the portable processing core on the PC.
//
//   xyz_replay <file.xyz> [--window S] [--interval S] [--offset S] [--csv out.csv]
//              [--frames out.cyc] [--golden expected.csv | --write-golden expected.csv]
//              [--no-verify] [--quiet]
//
// 1. Recomputes every 1 s window and every spectrum with the firmware's resampler and
//    statistics code and compares them with the recorded STATS and SPECTRUM frames.
// 2. Cuts cycles (window S seconds every interval S seconds, from offset S) and computes the
//    cycle result of each, as the interval mode would. Writes CSV and 0xE7 frames, or
//    compares with a golden CSV.
//
// Built by scripts/check_setup.ps1. Format of the cycle result: docs/firmware/zyklusergebnis.md.

#include <algorithm>
#include <array>
#include <bit>
#include <cinttypes>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

#include "cycle.hpp"
#include "cycle_record.hpp"
#include "frames.hpp"
#include "moments.hpp"
#include "resampler.hpp"
#include "welch.hpp"

namespace {

constexpr double sensor_rate_hz = 26666.0 + 2.0 / 3.0;
constexpr uint32_t stats_window = 10000;
constexpr size_t fft_size = 4096;
constexpr size_t fft_hop = 2048;
constexpr size_t spectrum_bins = fft_size / 2 + 1;
// Outputs after a restart of the resampler before its history matches the device.
constexpr uint64_t settle_outputs = 64;

using Sample = std::array<int16_t, 3>;

struct Frame {
    uint8_t type;
    uint32_t config_number;
    uint64_t index;
    uint64_t timestamp_us;
    const uint8_t *body;
    size_t body_size;
};

uint16_t be16(const uint8_t *p)
{
    return static_cast<uint16_t>((p[0] << 8) | p[1]);
}

uint32_t be32(const uint8_t *p)
{
    return (static_cast<uint32_t>(be16(p)) << 16) | be16(p + 2);
}

uint64_t be64(const uint8_t *p)
{
    return (static_cast<uint64_t>(be32(p)) << 32) | be32(p + 4);
}

float bef(const uint8_t *p)
{
    return std::bit_cast<float>(be32(p));
}

// Splits the byte stream into frames. Bytes that do not form a valid frame are skipped.
class FrameScanner {
public:
    explicit FrameScanner(const std::vector<uint8_t> &data) : data_(data) {}

    std::optional<Frame> next()
    {
        while (pos_ + frames::envelope_bytes + frames::header_bytes <= data_.size()) {
            const uint8_t *p = data_.data() + pos_;
            if (p[0] != frames::prefix) {
                ++pos_;
                ++skipped_;
                continue;
            }
            const size_t payload = be16(p + 2);
            const size_t size = payload + frames::envelope_bytes;
            if (payload < frames::header_bytes || pos_ + size > data_.size() ||
                p[size - 1] != frames::suffix ||
                frames::crc16(p + 1, size - 4) != be16(p + size - 3)) {
                ++pos_;
                ++skipped_;
                continue;
            }
            pos_ += size;
            const uint8_t *header = p + 4;
            return Frame{p[1],
                         be32(header),
                         be64(header + 8),
                         be64(header + 16),
                         header + frames::header_bytes,
                         payload - frames::header_bytes};
        }
        return std::nullopt;
    }

    size_t skipped() const
    {
        return skipped_;
    }

private:
    const std::vector<uint8_t> &data_;
    size_t pos_ = 0;
    size_t skipped_ = 0;
};

struct Options {
    std::string input;
    double window_s = 0.0;  // 0 = default window of the cycle configuration
    double interval_s = 0.0;
    double offset_s = 0.0;
    std::string csv;
    std::string frames;
    std::string golden;
    std::string write_golden;
    bool verify = true;
    bool quiet = false;
};

// --- Comparison with the recorded STATS and SPECTRUM frames --------------------------------

struct Mismatch {
    size_t compared = 0;
    size_t failed = 0;
    double worst = 0.0;  // largest error relative to the tolerance
};

bool within(double actual, double expected, double relative, double absolute, Mismatch &m)
{
    ++m.compared;
    if (std::isnan(actual) && std::isnan(expected)) {
        return true;
    }
    const double tolerance = absolute + relative * std::fabs(expected);
    const double error = std::fabs(actual - expected);
    m.worst = std::max(m.worst, error / tolerance);
    if (!(error <= tolerance)) {
        ++m.failed;
        return false;
    }
    return true;
}

class Verifier {
public:
    // A new INFO frame starts a session whose indices count from 0 again.
    void info(uint32_t spectrum_interval_s)
    {
        interval_windows_ = spectrum_interval_s;
        ++session_;
        active_ = false;
    }

    void start(uint64_t first_input, float gain)
    {
        gain_ = gain;
        resampler_.reset(first_input);
        windows_.reset();
        welch_.reset();
        first_output_ = resampler_.outputs();
        // From the session start the device primes its history the same way.
        settle_ = first_input == 0 ? 0 : settle_outputs;
        in_window_ = false;
        active_ = true;
    }

    void stop()
    {
        active_ = false;
    }

    void stats(uint64_t index, const uint8_t *body, size_t size)
    {
        if (size < 84) {
            return;
        }
        std::array<processing::AxisStats, 3> axes;
        for (size_t axis = 0; axis < 3; ++axis) {
            const uint8_t *p = body + 12 + 24 * axis;
            axes[axis] = {bef(p), bef(p + 4), bef(p + 8), bef(p + 12), bef(p + 16), bef(p + 20)};
        }
        recorded_stats_[key(index)] = axes;
    }

    void spectrum(uint64_t index, const uint8_t *body, size_t size)
    {
        if (size < 22 || body[1] != 0) {
            return;
        }
        const size_t axis = body[0];
        const size_t first = be16(body + 2);
        const size_t count = be16(body + 4);
        if (axis > 2 || first + count > spectrum_bins || size < 22 + 4 * count) {
            return;
        }
        auto &entry = recorded_spectra_[key(index)];
        entry.segments = be16(body + 8);
        auto &values = entry.amplitude[axis];
        values.resize(spectrum_bins, std::nanf(""));
        for (size_t bin = 0; bin < count; ++bin) {
            values[first + bin] = bef(body + 22 + 4 * bin);
        }
    }

    void push(const Sample &raw)
    {
        if (!active_) {
            return;
        }
        std::array<float, 3> output;
        if (!resampler_.push({float(raw[0]), float(raw[1]), float(raw[2])}, output,
                             processing::PlainDot{})) {
            return;
        }
        for (auto &value : output) {
            value *= gain_;
        }
        const uint64_t index = resampler_.outputs() - 1;
        const bool settled = index >= first_output_ + settle_;
        if (!in_window_ && settled && index % stats_window == 0) {
            in_window_ = true;
            windows_.reset();
        }
        if (in_window_) {
            std::array<processing::AxisStats, 3> axes;
            if (windows_.add(output, axes)) {
                computed_stats_[key(index + 1 - stats_window)] = axes;
            }
        }
        welch_.push(output, index + 1);
        if (interval_windows_ > 0 && (index + 1) % (interval_windows_ * stats_window) == 0) {
            const uint64_t period = static_cast<uint64_t>(interval_windows_) * stats_window;
            const uint64_t first = index + 1 - period;
            // Every segment of the period must lie after the settling of the resampler.
            if (first + 1 >= first_output_ + settle_ + fft_size && welch_.segments() > 0) {
                auto &entry = computed_spectra_[key(first)];
                entry.segments = welch_.segments();
                for (size_t axis = 0; axis < 3; ++axis) {
                    entry.amplitude[axis].resize(spectrum_bins);
                    for (size_t bin = 0; bin < spectrum_bins; ++bin) {
                        entry.amplitude[axis][bin] = welch_.amplitude(axis, bin);
                    }
                }
            }
            welch_.clear_sums();
        }
    }

    void block_end()
    {
        windows_.flush();
    }

    // Returns false on a mismatch beyond the tolerances.
    bool report(bool quiet)
    {
        Mismatch mean, spread, kurtosis, spectrum;
        size_t windows = 0;
        for (const auto &[index, computed] : computed_stats_) {
            const auto found = recorded_stats_.find(index);
            if (found == recorded_stats_.end()) {
                continue;
            }
            ++windows;
            for (size_t axis = 0; axis < 3; ++axis) {
                const auto &a = computed[axis];
                const auto &e = found->second[axis];
                within(a.mean, e.mean, 1e-5, 1e-4, mean);
                within(a.min, e.min, 1e-5, 1e-4, mean);
                within(a.max, e.max, 1e-5, 1e-4, mean);
                within(a.rms, e.rms, 1e-4, 1e-4, spread);
                within(a.peak, e.peak, 1e-4, 1e-4, spread);
                within(a.kurtosis, e.kurtosis, 1e-3, 0.0, kurtosis);
            }
        }
        size_t spectra = 0;
        size_t incomplete = 0;
        size_t segment_mismatches = 0;
        for (const auto &[index, computed] : computed_spectra_) {
            const auto found = recorded_spectra_.find(index);
            if (found == recorded_spectra_.end()) {
                continue;
            }
            const auto &recorded = found->second.amplitude;
            const bool whole = std::all_of(recorded.begin(), recorded.end(), [](const auto &axis) {
                return axis.size() == spectrum_bins &&
                       std::none_of(axis.begin(), axis.end(),
                                    [](float v) { return std::isnan(v); });
            });
            if (!whole) {
                ++incomplete;  // a chunk was lost
                continue;
            }
            ++spectra;
            segment_mismatches += found->second.segments != computed.segments ? 1 : 0;
            for (size_t axis = 0; axis < 3; ++axis) {
                const auto &a = computed.amplitude[axis];
                const auto &e = found->second.amplitude[axis];
                if (e.size() != spectrum_bins) {
                    continue;
                }
                const double largest = *std::max_element(a.begin(), a.end());
                for (size_t bin = 0; bin < spectrum_bins; ++bin) {
                    within(a[bin], e[bin], 1e-3, 1e-5 * largest, spectrum);
                }
            }
        }
        const bool ok = mean.failed + spread.failed + kurtosis.failed + spectrum.failed == 0 &&
                        segment_mismatches == 0;
        if (!quiet || !ok) {
            std::printf(
                "verify: %zu windows (%zu recorded), mean/min/max %zu/%zu off, rms/peak %zu/%zu "
                "off, kurtosis %zu/%zu off, worst %.3g of tolerance\n",
                windows, recorded_stats_.size(), mean.failed, mean.compared, spread.failed,
                spread.compared, kurtosis.failed, kurtosis.compared,
                std::max({mean.worst, spread.worst, kurtosis.worst}));
            std::printf(
                "verify: %zu spectra (%zu recorded, %zu incomplete), %zu/%zu bins off, %zu segment "
                "counts off, worst %.3g of tolerance\n",
                spectra, recorded_spectra_.size(), incomplete, spectrum.failed, spectrum.compared,
                segment_mismatches, spectrum.worst);
        }
        compared_windows_ = windows;
        compared_spectra_ = spectra;
        return ok;
    }

    size_t compared_spectra() const
    {
        return compared_spectra_;
    }
    size_t recorded_spectra() const
    {
        return recorded_spectra_.size();
    }
    size_t compared_windows() const
    {
        return compared_windows_;
    }

private:
    struct SpectrumEntry {
        uint16_t segments = 0;
        std::array<std::vector<float>, 3> amplitude;
    };

    float gain_ = 0.0f;
    bool active_ = false;
    bool in_window_ = false;
    uint64_t first_output_ = 0;
    uint32_t interval_windows_ = 0;
    processing::Resampler resampler_;
    processing::WindowAccumulator windows_{stats_window};
    processing::FftBlock fft_block_;
    processing::WelchAccumulator welch_{fft_size, fft_hop, fft_block_};
    // Session number in the top 16 bits, 10 kHz index below.
    uint64_t key(uint64_t index) const
    {
        return (static_cast<uint64_t>(session_) << 48) | index;
    }

    uint32_t session_ = 0;
    uint64_t settle_ = settle_outputs;
    std::map<uint64_t, std::array<processing::AxisStats, 3>> recorded_stats_;
    std::map<uint64_t, std::array<processing::AxisStats, 3>> computed_stats_;
    std::map<uint64_t, SpectrumEntry> recorded_spectra_;
    std::map<uint64_t, SpectrumEntry> computed_spectra_;
    size_t compared_spectra_ = 0;
    size_t compared_windows_ = 0;
};

// --- Cycles ---------------------------------------------------------------------------------

std::vector<std::string> csv_header()
{
    std::vector<std::string> columns{"cycle",    "first_index", "window_samples",
                                     "segments", "quality",     "clipped"};
    const char *axes = "xyz";
    for (size_t axis = 0; axis < 3; ++axis) {
        for (const char *name : {"mean", "rms", "peak", "crest", "kurtosis", "velocity_mm_s",
                                 "strongest_bin", "strongest_amplitude"}) {
            columns.push_back(std::string(1, axes[axis]) + "_" + name);
        }
    }
    for (size_t axis = 0; axis < 3; ++axis) {
        for (size_t band = 0; band < cycle::machine_bands.count; ++band) {
            columns.push_back(std::string(1, axes[axis]) + "_band" + std::to_string(band));
        }
    }
    return columns;
}

std::vector<double> csv_values(const cycle::Result &r)
{
    std::vector<double> values{double(r.cycle_number),   double(r.first_index),
                               double(r.window_samples), double(r.segments),
                               double(r.quality),        double(r.clipped_samples)};
    for (const auto &a : r.axis) {
        for (double v : {double(a.mean), double(a.rms), double(a.peak), double(a.crest),
                         double(a.kurtosis), double(a.velocity_rms_mm_s), double(a.strongest_bin),
                         double(a.strongest_amplitude)}) {
            values.push_back(v);
        }
    }
    for (const auto &axis : r.band_rms) {
        for (size_t band = 0; band < r.bands.count; ++band) {
            values.push_back(axis[band]);
        }
    }
    return values;
}

std::string csv_line(const std::vector<double> &values)
{
    std::string line;
    char text[32];
    for (size_t i = 0; i < values.size(); ++i) {
        std::snprintf(text, sizeof(text), "%.9g", values[i]);
        line += (i ? "," : "") + std::string(text);
    }
    return line;
}

bool same_result(const cycle::Result &a, const cycle::Result &b)
{
    const auto va = csv_values(a);
    const auto vb = csv_values(b);
    for (size_t i = 0; i < va.size(); ++i) {
        if (!(va[i] == vb[i] || (std::isnan(va[i]) && std::isnan(vb[i])))) {
            return false;
        }
    }
    return va.size() == vb.size() && a.kind == b.kind && a.range_g == b.range_g &&
           a.done_us == b.done_us && a.config_number == b.config_number && a.flags == b.flags &&
           a.lost_blocks == b.lost_blocks && a.fft_size == b.fft_size &&
           a.velocity_fft_size == b.velocity_fft_size && a.algorithm == b.algorithm;
}

// Compares the cycles with a golden CSV. Returns false on any difference beyond tolerance.
bool compare_golden(const std::string &path, const std::vector<cycle::Result> &results)
{
    std::ifstream file(path);
    if (!file) {
        std::printf("golden: cannot read %s\n", path.c_str());
        return false;
    }
    const auto header = csv_header();
    std::string line;
    auto read_line = [&]() {
        if (!std::getline(file, line)) {
            return false;
        }
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();  // a checkout with CRLF line ends
        }
        return true;
    };
    read_line();
    std::string expected_header;
    for (size_t i = 0; i < header.size(); ++i) {
        expected_header += (i ? "," : "") + header[i];
    }
    if (line != expected_header) {
        std::printf("golden: header differs\n");
        return false;
    }
    size_t row = 0;
    size_t failed = 0;
    while (read_line()) {
        if (line.empty()) {
            continue;
        }
        if (row >= results.size()) {
            std::printf("golden: %s has more cycles than the replay (%zu)\n", path.c_str(),
                        results.size());
            return false;
        }
        std::vector<double> expected;
        std::stringstream fields(line);
        std::string field;
        while (std::getline(fields, field, ',')) {
            expected.push_back(std::strtod(field.c_str(), nullptr));
        }
        const auto actual = csv_values(results[row]);
        if (expected.size() != actual.size()) {
            std::printf("golden: cycle %zu has %zu values, expected %zu\n", row, actual.size(),
                        expected.size());
            return false;
        }
        for (size_t i = 0; i < actual.size(); ++i) {
            const std::string &name = header[i];
            const bool exact = i < 6 || name.ends_with("strongest_bin");
            const bool loose = name.ends_with("kurtosis") || name.ends_with("crest");
            const double relative = exact ? 0.0 : (loose ? 1e-4 : 1e-5);
            const double absolute = exact ? 0.0 : 1e-6;
            Mismatch m;
            if (!within(actual[i], expected[i], relative, absolute, m)) {
                std::printf("golden: cycle %zu %s = %.9g, expected %.9g\n", row, name.c_str(),
                            actual[i], expected[i]);
                ++failed;
            }
        }
        ++row;
    }
    if (row != results.size()) {
        std::printf("golden: replay has %zu cycles, %s has %zu\n", results.size(), path.c_str(),
                    row);
        return false;
    }
    std::printf("golden: %zu cycles, %zu values off\n", row, failed);
    return failed == 0;
}

class CycleCutter {
public:
    CycleCutter(const cycle::Config &config, uint64_t offset, uint64_t interval)
        : processor_(config), offset_(offset), next_start_(offset), interval_(interval)
    {}

    // A new session: an unfinished cycle is dropped, the offset counts again.
    void info(uint32_t config_number, uint8_t range_g, float gain)
    {
        running_ = false;
        based_ = false;
        next_start_ = offset_;
        config_number_ = config_number;
        range_g_ = range_g;
        gain_ = gain;
    }

    // One RAW block of the sensor stream, `first` is the session index of its first sample.
    void block(uint64_t first, const std::vector<Sample> &samples, uint64_t timestamp_us)
    {
        if (!based_) {
            // The offset counts from the first sample of the recording.
            next_start_ += first;
            based_ = true;
        }
        if (running_ && first != expected_) {
            // A gap breaks the resampler history: close the cycle as short.
            finish(timestamp_us, cycle::quality::gap);
        }
        if (!running_ && first >= next_start_) {
            processor_.begin(gain_, first);
            running_ = true;
        }
        expected_ = first + samples.size();
        if (!running_) {
            return;
        }
        processor_.feed(samples.data(), samples.size());
        if (processor_.complete()) {
            finish(timestamp_us, 0);
        }
    }

    void end()
    {
        running_ = false;  // an unfinished cycle at the end of the file is dropped
    }

    const std::vector<cycle::Result> &results() const
    {
        return results_;
    }

private:
    void finish(uint64_t timestamp_us, uint8_t quality)
    {
        cycle::Result r;
        r.config_number = config_number_;
        r.sequence = static_cast<uint32_t>(results_.size());
        r.done_us = timestamp_us;
        r.kind = cycle::Kind::replay;
        r.cycle_number = static_cast<uint32_t>(results_.size());
        r.range_g = range_g_;
        r.quality = quality;
        if (quality & cycle::quality::gap) {
            r.lost_blocks = 1;
        }
        processor_.finish(r);
        results_.push_back(r);
        running_ = false;
        // When the window and its pre-roll are longer than the interval, the next cycle starts
        // with the next block.
        next_start_ += interval_;
    }

    cycle::Processor processor_;
    uint64_t offset_;
    uint64_t next_start_;
    uint64_t interval_;
    uint64_t expected_ = 0;
    bool running_ = false;
    bool based_ = false;
    uint32_t config_number_ = 0;
    uint8_t range_g_ = 2;
    float gain_ = 0.061e-3f * 9.80665f;
    std::vector<cycle::Result> results_;
};

bool parse_options(int argc, char **argv, Options &o)
{
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        auto value = [&]() -> const char * { return i + 1 < argc ? argv[++i] : nullptr; };
        const char *v = nullptr;
        if (arg == "--no-verify") {
            o.verify = false;
        } else if (arg == "--quiet") {
            o.quiet = true;
        } else if (arg == "--window" && (v = value())) {
            o.window_s = std::atof(v);
        } else if (arg == "--interval" && (v = value())) {
            o.interval_s = std::atof(v);
        } else if (arg == "--offset" && (v = value())) {
            o.offset_s = std::atof(v);
        } else if (arg == "--csv" && (v = value())) {
            o.csv = v;
        } else if (arg == "--frames" && (v = value())) {
            o.frames = v;
        } else if (arg == "--golden" && (v = value())) {
            o.golden = v;
        } else if (arg == "--write-golden" && (v = value())) {
            o.write_golden = v;
        } else if (!arg.starts_with("--") && o.input.empty()) {
            o.input = arg;
        } else {
            return false;
        }
    }
    return !o.input.empty();
}

}  // namespace

int main(int argc, char **argv)
{
    Options options;
    if (!parse_options(argc, argv, options)) {
        std::fprintf(stderr,
                     "usage: xyz_replay <file.xyz> [--window S] [--interval S] [--offset S] "
                     "[--csv out.csv] [--frames out.cyc] [--golden expected.csv | "
                     "--write-golden expected.csv] [--no-verify] [--quiet]\n");
        return 2;
    }
    std::ifstream file(options.input, std::ios::binary);
    if (!file) {
        std::fprintf(stderr, "xyz_replay: cannot read %s\n", options.input.c_str());
        return 2;
    }
    const std::vector<uint8_t> data((std::istreambuf_iterator<char>(file)),
                                    std::istreambuf_iterator<char>());

    cycle::Config config;
    if (options.window_s > 0) {
        config.window_samples = static_cast<uint32_t>(std::lround(options.window_s * 10000.0));
    }
    const double window_s = config.window_samples / 10000.0;
    const double interval_s = options.interval_s > 0 ? options.interval_s : window_s;
    CycleCutter cutter(config, static_cast<uint64_t>(options.offset_s * sensor_rate_hz),
                       static_cast<uint64_t>(interval_s * sensor_rate_hz));
    Verifier verifier;

    FrameScanner scanner(data);
    bool have_info = false;
    float gain = 0.0f;
    uint64_t expected_raw = 0;
    bool raw_started = false;
    size_t raw_gaps = 0;
    std::vector<Sample> samples;
    while (const auto frame = scanner.next()) {
        const auto type = static_cast<frames::Type>(frame->type);
        if (type == frames::Type::info && frame->body_size >= 28) {
            gain = bef(frame->body + 24);
            const uint8_t range = frame->body[2];
            verifier.info(be32(frame->body + 20));
            cutter.info(frame->config_number, range, gain);
            have_info = true;
            raw_started = false;
        } else if (type == frames::Type::raw && have_info && frame->body_size >= 4 &&
                   frame->body[0] == 0 && frame->body[1] == 3) {
            const size_t count = be16(frame->body + 2);
            if (frame->body_size < 4 + 6 * count) {
                continue;
            }
            samples.resize(count);
            for (size_t i = 0; i < count; ++i) {
                const uint8_t *p = frame->body + 4 + 6 * i;
                samples[i] = {static_cast<int16_t>(be16(p)), static_cast<int16_t>(be16(p + 2)),
                              static_cast<int16_t>(be16(p + 4))};
            }
            if (!raw_started || frame->index != expected_raw) {
                if (raw_started) {
                    ++raw_gaps;
                }
                verifier.start(frame->index, gain);
                raw_started = true;
            }
            expected_raw = frame->index + count;
            for (const Sample &sample : samples) {
                verifier.push(sample);
            }
            verifier.block_end();
            cutter.block(frame->index, samples, frame->timestamp_us);
        } else if (type == frames::Type::stats) {
            verifier.stats(frame->index, frame->body, frame->body_size);
        } else if (type == frames::Type::spectrum) {
            verifier.spectrum(frame->index, frame->body, frame->body_size);
        }
    }
    cutter.end();

    bool ok = true;
    if (!have_info) {
        std::printf("xyz_replay: no INFO frame in %s\n", options.input.c_str());
        return 1;
    }
    if (!options.quiet) {
        std::printf("read: %zu bytes, %zu skipped, %zu raw gaps, gain %.6g m/s^2 per count\n",
                    data.size(), scanner.skipped(), raw_gaps, gain);
    }
    if (options.verify) {
        ok = verifier.report(options.quiet) && ok;
        if (!options.golden.empty() || !options.write_golden.empty()) {
            // A golden clip must actually be checked against the device.
            if (verifier.compared_windows() == 0 ||
                (verifier.recorded_spectra() > 0 && verifier.compared_spectra() == 0)) {
                std::printf("verify: no STATS window or no spectrum to compare\n");
                ok = false;
            }
        }
    }

    const auto &results = cutter.results();
    std::vector<uint8_t> frame_bytes;
    for (const auto &r : results) {
        std::array<uint8_t, cycle::max_frame_bytes> buffer;
        const size_t size = cycle::encode_frame(r, buffer.data(), buffer.size());
        cycle::Result decoded;
        if (size == 0 ||
            cycle::decode_frame(buffer.data(), size, decoded) != cycle::DecodeError::none ||
            !same_result(r, decoded)) {
            std::printf("cycle %" PRIu32 ": frame round trip failed\n", r.cycle_number);
            ok = false;
        }
        frame_bytes.insert(frame_bytes.end(), buffer.begin(), buffer.begin() + size);
    }
    if (!options.quiet) {
        std::printf("cycles: %zu of %.4g s every %.4g s\n", results.size(), window_s, interval_s);
    }

    const auto header = csv_header();
    std::string text;
    for (size_t i = 0; i < header.size(); ++i) {
        text += (i ? "," : "") + header[i];
    }
    text += "\n";
    for (const auto &r : results) {
        text += csv_line(csv_values(r)) + "\n";
    }
    for (const std::string &path : {options.csv, options.write_golden}) {
        if (path.empty()) {
            continue;
        }
        std::ofstream out(path, std::ios::binary);
        out << text;
        if (!out) {
            std::printf("xyz_replay: cannot write %s\n", path.c_str());
            ok = false;
        }
    }
    if (!options.frames.empty()) {
        std::ofstream out(options.frames, std::ios::binary);
        out.write(reinterpret_cast<const char *>(frame_bytes.data()),
                  static_cast<std::streamsize>(frame_bytes.size()));
        if (!out) {
            std::printf("xyz_replay: cannot write %s\n", options.frames.c_str());
            ok = false;
        }
    }
    if (!options.golden.empty()) {
        ok = compare_golden(options.golden, results) && ok;
    }
    return ok ? 0 : 1;
}
