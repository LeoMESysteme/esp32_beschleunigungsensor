#include "bearing.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <complex>
#include <numbers>
#include <utility>

namespace bearing {
namespace {

constexpr double kPi = std::numbers::pi;
constexpr double kLowpassOrders = 32.0;
constexpr double kLowpassMaxHz = 2'000.0;
constexpr uint32_t kMinRevolutions = 16;
constexpr double kMinOrders = 12.0;
// Lines that fold back into the scored orders start this far above the low-pass edge. The
// two passes of eighth order attenuate them by 1 + 1.6^16, which is 65 dB.
constexpr double kAliasMargin = 1.6;

// ---------------------------------------------------------------- pulses

double median5(std::array<double, 5> v)
{
    std::nth_element(v.begin(), v.begin() + 2, v.end());
    return v[2];
}

// Shaft turns over time. Single missing pulses are inferred only when the neighbours agree.
class PulseTrack {
public:
    PulseTrack(std::span<const double> times, int pulses_per_rev)
        : times_(times), pulses_per_rev_(pulses_per_rev)
    {}

    Reason check(double duration)
    {
        const size_t count = times_.size();
        if (pulses_per_rev_ < 1 || pulses_per_rev_ > 256 || count < 10 ||
            !std::all_of(
                times_.begin(), times_.end(), [](double t) { return std::isfinite(t); }) ||
            std::adjacent_find(
                times_.begin(), times_.end(), [](double a, double b) { return b <= a; }) !=
                times_.end()) {
            return Reason::kPulseTrain;
        }
        const double first = interval(0);
        const double last = interval(intervals() - 1);
        if (times_.front() < -first || times_.back() > duration + last ||
            times_.front() > 2 * first || duration - times_.back() > 2 * last) {
            return Reason::kPulseCoverage;
        }
        size_t previous_gap = 0;
        for (size_t i = 0; i < intervals(); ++i) {
            const double ratio = interval(i) / reference(i);
            if (is_gap(ratio)) {
                if ((repaired_ > 0 && i - previous_gap < 3) || i < 2 || i + 2 >= intervals()) {
                    return Reason::kPulseSpacing;
                }
                previous_gap = i;
                ++repaired_;
            } else if (std::fabs(ratio - 1.0) > 0.2) {
                return Reason::kPulseSpacing;
            }
        }
        if (static_cast<double>(repaired_) > 0.03 * static_cast<double>(intervals())) {
            return Reason::kPulseSpacing;
        }
        double previous = 0.0;
        pitches_ = 0;
        for (size_t i = 0; i < intervals(); ++i) {
            const uint32_t steps = pitches(i);
            const double speed = steps / (interval(i) * pulses_per_rev_);
            if (i > 0 && std::fabs((speed - previous) / previous) > 0.25) {
                return Reason::kSpeedStep;
            }
            slowest_ = i == 0 ? speed : std::min(slowest_, speed);
            fastest_ = i == 0 ? speed : std::max(fastest_, speed);
            previous = speed;
            pitches_ += steps;
        }
        return Reason::kNone;
    }

    size_t intervals() const
    {
        return times_.size() - 1;
    }
    double interval(size_t i) const
    {
        return times_[i + 1] - times_[i];
    }
    double time(size_t i) const
    {
        return times_[i];
    }
    // Pulse pitches in an interval: 2 for a repaired gap.
    uint32_t pitches(size_t i) const
    {
        return repaired_ > 0 && is_gap(interval(i) / reference(i)) ? 2 : 1;
    }
    double turns(uint64_t pitches) const
    {
        return static_cast<double>(pitches) / pulses_per_rev_;
    }
    // Turns at a time, held constant outside the pulses.
    double turns_at(double time) const
    {
        if (time <= times_.front()) {
            return 0.0;
        }
        uint64_t before = 0;
        for (size_t i = 0; i < intervals(); ++i) {
            const uint32_t steps = pitches(i);
            if (time < times_[i + 1]) {
                const double slope = (turns(before + steps) - turns(before)) / interval(i);
                return slope * (time - times_[i]) + turns(before);
            }
            before += steps;
        }
        return turns(before);
    }

    uint32_t repaired() const
    {
        return repaired_;
    }
    double slowest() const
    {
        return slowest_;
    }
    double fastest() const
    {
        return fastest_;
    }
    double mean_speed() const
    {
        return turns(pitches_) / (times_.back() - times_.front());
    }

private:
    static bool is_gap(double ratio)
    {
        return ratio > 1.75 && ratio < 2.25;
    }
    // Median of five intervals. The end intervals repeat.
    double reference(size_t i) const
    {
        const size_t last = intervals() - 1;
        return median5({interval(i < 2 ? 0 : i - 2), interval(i < 1 ? 0 : i - 1), interval(i),
                        interval(std::min(i + 1, last)), interval(std::min(i + 2, last))});
    }

    std::span<const double> times_;
    int pulses_per_rev_;
    uint32_t repaired_ = 0;
    uint64_t pitches_ = 0;
    double slowest_ = 0.0;
    double fastest_ = 0.0;
};

// ---------------------------------------------------------------- filters

// Four second-order sections in transposed direct form II, run forward and backward like
// scipy.signal.sosfiltfilt: odd extension by 27 samples and steady-state start values.
class ZeroPhaseFilter {
public:
    // Butterworth of eighth order.
    static ZeroPhaseFilter lowpass(double cutoff_hz)
    {
        const double k = std::tan(kPi * cutoff_hz / kRateHz);
        ZeroPhaseFilter filter;
        for (size_t i = 0; i < kSections; ++i) {
            const double damping =
                2.0 * std::cos(kPi * (2.0 * static_cast<double>(i) + 1.0) / (4.0 * kSections));
            const double a0 = 1.0 + damping * k + k * k;
            const double b = k * k / a0;
            filter.set(i, {b, 2.0 * b, b}, 2.0 * (k * k - 1.0) / a0,
                       (1.0 - damping * k + k * k) / a0);
        }
        return filter;
    }

    // Butterworth band-pass from a prototype of fourth order.
    static ZeroPhaseFilter bandpass(double low_hz, double high_hz)
    {
        using Complex = std::complex<double>;
        const double low = std::tan(kPi * low_hz / kRateHz);
        const double high = std::tan(kPi * high_hz / kRateHz);
        const double centre_square = low * high;
        const double centre = 2.0 * std::atan(std::sqrt(centre_square));
        const Complex z1 = std::polar(1.0, -centre);
        ZeroPhaseFilter filter;
        size_t section = 0;
        for (const double angle : {5.0 * kPi / 8.0, 7.0 * kPi / 8.0}) {
            const Complex half = std::polar((high - low) / 2.0, angle);
            const Complex root = std::sqrt(half * half - centre_square);
            for (const Complex pole : {half + root, half - root}) {
                const Complex z = (1.0 + pole) / (1.0 - pole);
                const double a1 = -2.0 * z.real();
                const double a2 = std::norm(z);
                // Gain 1 at the centre in every section keeps float32 in range.
                const double gain = std::abs((1.0 + a1 * z1 + a2 * z1 * z1) / (1.0 - z1 * z1));
                filter.set(section++, {gain, 0.0, -gain}, a1, a2);
            }
        }
        return filter;
    }

    void run(std::span<float> x) const
    {
        std::array<float, kPad> before;
        std::array<float, kPad> after;
        const size_t n = x.size();
        for (size_t i = 0; i < kPad; ++i) {
            before[i] = 2.0f * x[0] - x[kPad - i];
            after[i] = 2.0f * x[n - 1] - x[n - 2 - i];
        }
        State state = steady(before[0]);
        filter(before.data(), kPad, 1, state);
        filter(x.data(), n, 1, state);
        filter(after.data(), kPad, 1, state);
        state = steady(after[kPad - 1]);
        filter(after.data() + kPad - 1, kPad, -1, state);
        filter(x.data() + n - 1, n, -1, state);
    }

private:
    static constexpr size_t kSections = 4;
    static constexpr size_t kPad = 27;
    static constexpr size_t kBlock = 512;
    using State = std::array<std::array<float, 2>, kSections>;

    struct Section {
        float b0, b1, b2, a1, a2;
        float z1, z2;  // state for a constant input of 1 to the whole filter
    };

    void set(size_t index, const std::array<double, 3> &b, double a1, double a2)
    {
        const double input = index == 0 ? 1.0 : level_;
        level_ = input * (b[0] + b[1] + b[2]) / (1.0 + a1 + a2);
        sections_[index] = {static_cast<float>(b[0]),
                            static_cast<float>(b[1]),
                            static_cast<float>(b[2]),
                            static_cast<float>(a1),
                            static_cast<float>(a2),
                            static_cast<float>(level_ - b[0] * input),
                            static_cast<float>(b[2] * input - a2 * level_)};
    }

    State steady(float value) const
    {
        State state;
        for (size_t i = 0; i < kSections; ++i) {
            state[i] = {sections_[i].z1 * value, sections_[i].z2 * value};
        }
        return state;
    }

    // All sections run over a block before the next one, so that the window passes through
    // the cache of the PSRAM once per direction and not once per section.
    void filter(float *x, size_t count, std::ptrdiff_t step, State &state) const
    {
        while (count > 0) {
            const size_t block = std::min(count, kBlock);
            for (size_t s = 0; s < kSections; ++s) {
                run_section(sections_[s], x, block, step, state[s]);
            }
            x += static_cast<std::ptrdiff_t>(block) * step;
            count -= block;
        }
    }

    static void run_section(const Section &c, float *x, size_t count, std::ptrdiff_t step,
                            std::array<float, 2> &state)
    {
        const float b0 = c.b0, b1 = c.b1, b2 = c.b2, a1 = c.a1, a2 = c.a2;
        float z1 = state[0];
        float z2 = state[1];
        for (size_t i = 0; i < count; ++i) {
            const float in = x[static_cast<std::ptrdiff_t>(i) * step];
            const float out = b0 * in + z1;
            z1 = b1 * in - a1 * out + z2;
            z2 = b2 * in - a2 * out;
            x[static_cast<std::ptrdiff_t>(i) * step] = out;
        }
        state = {z1, z2};
    }

    std::array<Section, kSections> sections_{};
    double level_ = 0.0;
};

// Replaces every sample by the magnitude of its analytic signal. The quadrature part comes
// from a windowed Hilbert filter of 63 taps, half of them zero.
void magnitude(std::span<float> x)
{
    constexpr size_t kReach = 31;
    constexpr size_t kTaps = 2 * kReach + 1;
    std::array<float, (kReach + 1) / 2> taps;  // for distances 1, 3, 5 ...
    for (size_t i = 0; i < taps.size(); ++i) {
        const double distance = 2.0 * static_cast<double>(i) + 1.0;
        const double phase = kPi * distance / (kReach + 1);
        const double blackman = 0.42 + 0.5 * std::cos(phase) + 0.08 * std::cos(2.0 * phase);
        taps[i] = static_cast<float>(2.0 / (kPi * distance) * blackman);
    }
    // The last kTaps input values, stored twice so that they are always contiguous.
    std::array<float, 2 * kTaps> history{};
    size_t pos = 0;
    const size_t n = x.size();
    for (size_t i = 0; i < n + kReach; ++i) {
        const float in = i < n ? x[i] : 0.0f;
        history[pos] = in;
        history[pos + kTaps] = in;
        pos = pos + 1 == kTaps ? 0 : pos + 1;
        if (i < kReach) {
            continue;
        }
        const float *centre = history.data() + pos + kReach;
        float quadrature = 0.0f;
        for (size_t tap = 0; tap < taps.size(); ++tap) {
            const std::ptrdiff_t distance = 2 * static_cast<std::ptrdiff_t>(tap) + 1;
            quadrature += taps[tap] * (centre[-distance] - centre[distance]);
        }
        x[i - kReach] = std::sqrt(centre[0] * centre[0] + quadrature * quadrature);
    }
}

// The mean is no use to the spectrum and only costs float32 precision in the low-pass.
void remove_mean(std::span<float> x)
{
    constexpr size_t kBlock = 256;
    double total = 0.0;
    for (size_t start = 0; start < x.size(); start += kBlock) {
        float sum = 0.0f;
        for (const float value : x.subspan(start, std::min(kBlock, x.size() - start))) {
            sum += value;
        }
        total += sum;
    }
    const float mean = static_cast<float>(total / static_cast<double>(x.size()));
    for (float &value : x) {
        value -= mean;
    }
}

// ---------------------------------------------------------------- order spectrum

// Reads x at points equal angle steps over whole revolutions, linear between samples.
void resample_angle(std::span<const float> x, const PulseTrack &track, double start,
                    uint32_t revolutions, std::span<float> out)
{
    const double points_per_turn = static_cast<double>(out.size()) / revolutions;
    const float last = static_cast<float>(x.size() - 1);
    size_t point = 0;
    uint64_t before = 0;
    for (size_t i = 0; i < track.intervals() && point < out.size(); ++i) {
        const double turn = track.turns(before);
        before += track.pitches(i);
        const double next_turn = track.turns(before);
        const double first_point = std::ceil((next_turn - start) * points_per_turn);
        const size_t end = i + 1 == track.intervals()
                               ? out.size()
                               : static_cast<size_t>(
                                     std::clamp(first_point, 0.0, static_cast<double>(out.size())));
        if (end <= point) {
            continue;
        }
        const double samples_per_turn = kRateHz * track.interval(i) / (next_turn - turn);
        const double position =
            kRateHz * track.time(i) +
            (start + static_cast<double>(point) / points_per_turn - turn) * samples_per_turn;
        // Double precision per interval, float32 for the offset from its first point.
        const double base = std::clamp(std::floor(position), 0.0, static_cast<double>(last));
        const size_t base_index = static_cast<size_t>(base);
        const float offset = static_cast<float>(position - base);
        const float step = static_cast<float>(samples_per_turn / points_per_turn);
        const float *from = x.data() + base_index;
        const size_t reach = x.size() - 1 - base_index;
        for (size_t k = 0; point < end; ++point, ++k) {
            const float at = std::max(0.0f, offset + static_cast<float>(k) * step);
            const size_t whole = static_cast<size_t>(at);
            if (whole >= reach) {
                out[point] = from[reach];
                continue;
            }
            const float fraction = at - static_cast<float>(whole);
            out[point] = from[whole] + fraction * (from[whole + 1] - from[whole]);
        }
    }
}

// cos and sin of 2 pi index / kMaxFft for index < kMaxFft / 2.
inline std::pair<float, float> twiddle(std::span<const float> table, size_t index)
{
    constexpr size_t kQuarter = kMaxFft / 4;
    if (index <= kQuarter) {
        return {table[kQuarter - index], table[index]};
    }
    return {-table[index - kQuarter], table[2 * kQuarter - index]};
}

// Amplitudes of the bins 0 to bins - 1, written over the spectrum of n real points. Whole
// shaft orders are zeroed before the Hann window, which is applied to the spectrum. This
// equals subtracting the mean revolution from every revolution.
void amplitudes(std::span<float> spectrum, size_t n, uint32_t revolutions, size_t bins)
{
    using Bin = std::array<float, 2>;
    const auto load = [&](size_t i) -> Bin {
        return i % revolutions == 0 ? Bin{0.0f, 0.0f} : Bin{spectrum[2 * i], spectrum[2 * i + 1]};
    };
    const float scale = 4.0f / static_cast<float>(n);
    Bin previous = load(0);
    Bin current = load(1);
    spectrum[0] = 0.0f;
    for (size_t i = 1; i < bins; ++i) {
        const Bin next = load(i + 1);
        const float re = 0.5f * current[0] - 0.25f * (previous[0] + next[0]);
        const float im = 0.5f * current[1] - 0.25f * (previous[1] + next[1]);
        spectrum[i] = scale * std::sqrt(re * re + im * im);
        previous = current;
        current = next;
    }
}

}  // namespace

const char *reason_text(Reason reason)
{
    switch (reason) {
        case Reason::kNone:
            return "";
        case Reason::kGeometry:
            return "Check geometry and units";
        case Reason::kBand:
            return "Envelope band must lie between 500 and 4500 Hz";
        case Reason::kAcceleration:
            return "Invalid acceleration";
        case Reason::kPulseTrain:
            return "Invalid pulse train or PPR";
        case Reason::kPulseCoverage:
            return "Pulse coverage";
        case Reason::kPulseSpacing:
            return "Ambiguous pulse spacing";
        case Reason::kSpeedStep:
            return "Abrupt speed change";
        case Reason::kRevolutions:
            return "Need 16 complete revolutions";
        case Reason::kSpeedRange:
            return "Speed range too wide for angular filter";
        case Reason::kConfiguredSpeed:
            return "Speed outside the configured range";
        case Reason::kSignal:
            return "Unusable signal";
        case Reason::kWorkBuffer:
            return "Work buffer too small";
    }
    return "";
}

bool fault_orders(const Geometry &geometry, std::array<double, kComponents> &orders)
{
    const auto &[balls, ball, pitch, angle] = geometry;
    if (balls < 2 || balls > 64 || !(ball > 0.0) || !(ball < pitch) || !std::isfinite(pitch) ||
        !(angle >= 0.0 && angle < 90.0) || !(ball <= pitch * std::sin(kPi / balls))) {
        return false;
    }
    const double a = ball / pitch * std::cos(angle * kPi / 180.0);
    orders = {balls * (1 - a) / 2, balls * (1 + a) / 2, pitch * (1 - a * a) / (2 * ball),
              (1 - a) / 2};
    for (double &order : orders) {
        order = std::round(order * 1e6) / 1e6;
    }
    return true;
}

size_t geometry_warnings(const Geometry &geometry,
                         std::array<GeometryWarning, kMaxGeometryWarnings> &warnings)
{
    constexpr double kTolerance = 0.025;  // slip and geometry error, part of the order
    std::array<double, kComponents> orders{};
    if (!fault_orders(geometry, orders)) {
        return 0;
    }
    size_t count = 0;
    const auto check = [&](int8_t component, bool doubled) {
        const double order = orders[component] * (doubled ? 2.0 : 1.0);
        const double near = std::floor(order + 0.5);
        if (near >= 1.0 && std::fabs(order - near) <= kTolerance * order) {
            warnings[count++] = {GeometryWarning::kWhole, component, doubled, order, near};
        }
    };
    check(kBpfo, false);
    check(kBpfi, false);
    check(kBsf, false);
    check(kBsf, true);
    const double gap = orders[kBpfi] - orders[kBpfo];
    const double turns = std::floor(gap + 0.5);
    if (turns >= 1.0 && std::fabs(gap - turns) <= kTolerance * orders[kBpfo]) {
        warnings[count++] = {GeometryWarning::kRaces, kBpfi, false, orders[kBpfi],
                             std::round((orders[kBpfo] + turns) * 1e6) / 1e6};
    }
    return count;
}

void fill_table(std::span<float> table)
{
    constexpr size_t kQuarter = kMaxFft / 4;
    for (size_t i = 0; i <= kQuarter; ++i) {
        table[i] = std::sin(static_cast<float>(kPi / 2.0) * static_cast<float>(i) / kQuarter);
    }
}

void real_fft(std::span<float> data, size_t n, std::span<const float> table)
{
    // The even and odd points form n / 2 complex values.
    const size_t half = n / 2;
    for (size_t i = 0, j = 0; i < half; ++i) {
        if (j > i) {
            std::swap(data[2 * i], data[2 * j]);
            std::swap(data[2 * i + 1], data[2 * j + 1]);
        }
        // j counts up with its bits reversed.
        size_t bit = half / 2;
        for (; bit > 0 && (j & bit) != 0; bit /= 2) {
            j ^= bit;
        }
        j |= bit;
    }
    for (size_t length = 2; length <= half; length *= 2) {
        const size_t reach = length / 2;
        const size_t stride = kMaxFft / length;
        for (size_t start = 0; start < half; start += length) {
            float *a = data.data() + 2 * start;
            float *b = a + 2 * reach;
            for (size_t k = 0; k < reach; ++k, a += 2, b += 2) {
                const auto [c, s] = twiddle(table, k * stride);
                const float re = b[0] * c + b[1] * s;
                const float im = b[1] * c - b[0] * s;
                b[0] = a[0] - re;
                b[1] = a[1] - im;
                a[0] += re;
                a[1] += im;
            }
        }
    }
    // Separate the spectra of the even and odd points and join them.
    const float re0 = data[0];
    const float im0 = data[1];
    data[0] = re0 + im0;
    data[1] = 0.0f;
    data[n] = re0 - im0;
    data[n + 1] = 0.0f;
    for (size_t k = 1; k <= half / 2; ++k) {
        float *low = data.data() + 2 * k;
        float *high = data.data() + 2 * (half - k);
        const auto [c, s] = twiddle(table, k * (kMaxFft / n));
        const float even_re = 0.5f * (low[0] + high[0]);
        const float even_im = 0.5f * (low[1] - high[1]);
        const float odd_re = 0.5f * (low[1] + high[1]);
        const float odd_im = 0.5f * (high[0] - low[0]);
        const float re = odd_re * c + odd_im * s;
        const float im = odd_im * c - odd_re * s;
        low[0] = even_re + re;
        low[1] = even_im + im;
        high[0] = even_re - re;
        high[1] = im - even_im;
    }
}

Result diagnose(uint8_t signal_problems, std::span<const float> samples,
                std::span<const double> pulses, const Config &config, const Work &work)
{
    if (signal_problems == 0) {
        return analyse(samples, pulses, config, work);
    }
    Result result;
    result.reason = Reason::kSignal;
    result.signal_problems = signal_problems;
    std::array<double, kComponents> orders{};
    if (fault_orders(config.geometry, orders)) {
        for (size_t key = 0; key < kComponents; ++key) {
            result.components[key].order = orders[key];
        }
    }
    return result;
}

Result analyse(std::span<const float> samples, std::span<const double> pulses, const Config &config,
               const Work &work)
{
    Result result;
    const auto invalid = [&](Reason reason) {
        result.reason = reason;
        return result;
    };
    std::array<double, kComponents> orders{};
    if (!fault_orders(config.geometry, orders)) {
        return invalid(Reason::kGeometry);
    }
    for (size_t key = 0; key < kComponents; ++key) {
        result.components[key].order = orders[key];
    }
    if (!(500.0 <= config.band_low_hz && config.band_low_hz < config.band_high_hz &&
          config.band_high_hz <= 4'500.0)) {
        return invalid(Reason::kBand);
    }
    if (samples.size() < kMinSamples ||
        !std::all_of(samples.begin(), samples.end(), [](float v) { return std::isfinite(v); })) {
        return invalid(Reason::kAcceleration);
    }
    if (work.envelope.size() < samples.size() || work.fft.size() < Work::kFftFloats ||
        work.table.size() < Work::kTableFloats) {
        return invalid(Reason::kWorkBuffer);
    }

    PulseTrack track(pulses, config.pulses_per_rev);
    const double count = static_cast<double>(samples.size());
    if (const Reason reason = track.check(count / kRateHz); reason != Reason::kNone) {
        return invalid(reason);
    }
    const double start = track.turns_at(std::max(0.0, pulses.front()));
    const double covered = std::floor(track.turns_at((count - 1.0) / kRateHz) - start);
    if (covered < kMinRevolutions) {
        return invalid(Reason::kRevolutions);
    }
    if ((config.min_rpm > 0.0 && 60.0 * track.slowest() < config.min_rpm) ||
        (config.max_rpm > 0.0 && 60.0 * track.fastest() > config.max_rpm)) {
        return invalid(Reason::kConfiguredSpeed);
    }
    const double cutoff = std::min(kLowpassMaxHz, kLowpassOrders * track.slowest());
    const double highest =
        std::max(*std::max_element(orders.begin(), orders.end()), 2.0 * orders[kBsf]);
    const double upper = std::max(kMinOrders, std::ceil(highest * 1.1));
    if (upper * track.fastest() > cutoff * 0.9) {
        return invalid(Reason::kSpeedRange);
    }
    const uint32_t revolutions = static_cast<uint32_t>(covered);

    // Power of two with enough points per revolution to keep aliases out of the scored
    // orders. The step in orders stays 1 / revolutions.
    const double points = covered * (upper + kAliasMargin * cutoff / track.slowest());
    const size_t fft_size =
        points >= kMaxFft
            ? kMaxFft
            : std::max(kMinFft, std::bit_ceil(static_cast<size_t>(std::ceil(points))));
    const size_t bins = static_cast<size_t>(upper) * revolutions + 1;
    // One more line for the window, and room for the medians behind the amplitudes.
    if (bins + 3 * static_cast<size_t>(revolutions) + 2 > fft_size || bins + 1 > fft_size / 2) {
        return invalid(Reason::kWorkBuffer);
    }

    const std::span<float> envelope = work.envelope.first(samples.size());
    if (envelope.data() != samples.data()) {
        std::copy(samples.begin(), samples.end(), envelope.begin());
    }
    ZeroPhaseFilter::bandpass(config.band_low_hz, config.band_high_hz).run(envelope);
    magnitude(envelope);
    remove_mean(envelope);
    ZeroPhaseFilter::lowpass(cutoff).run(envelope);
    resample_angle(envelope, track, start, revolutions, work.fft.first(fft_size));
    real_fft(work.fft, fft_size, work.table);
    amplitudes(work.fft, fft_size, revolutions, bins);

    result.repaired = track.repaired();
    result.state = result.repaired > 0 ? State::kDegraded : State::kOk;
    result.speed_rpm = 60.0 * track.mean_speed();
    result.revolutions = revolutions;
    result.fft_size = static_cast<uint32_t>(fft_size);
    result.bins = static_cast<uint32_t>(bins);
    indicators(work.fft.first(bins), revolutions, orders, result.repaired > 0,
               work.fft.subspan(bins), result.components);
    for (ComponentResult &c : result.components) {
        c.hz = static_cast<float>(c.order * result.speed_rpm / 60.0);
    }
    return result;
}

}  // namespace bearing
