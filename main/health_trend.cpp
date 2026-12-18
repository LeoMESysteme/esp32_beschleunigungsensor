#include "health_trend.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <limits>

namespace health_trend {
namespace {

static_assert(std::numeric_limits<float>::is_iec559 && sizeof(float) == 4);

constexpr uint32_t reference_magic = 0x46523244;   // D2RF
constexpr uint32_t checkpoint_magic = 0x50433244;  // D2CP
constexpr uint32_t format_version = 2;
constexpr size_t crc_bytes = sizeof(uint32_t);

bool valid_provenance(Provenance value)
{
    const auto range = value.full_scale_g;
    return (range == 2 || range == 4 || range == 8 || range == 16) &&
           value.sensor_definition != 0 && value.feature_definition != 0;
}

bool valid_parameters(const Parameters &p)
{
    // At most twice clip after debiasing. The shift and CUSUM cap keep additions in int32.
    return p.clip >= 2 && p.clip <= (1 << 15) && p.limit >= 2 && p.limit <= p.clip &&
           p.allowance >= 0 && p.allowance <= p.clip && p.cusum_h > 0 && p.cusum_h <= (1 << 28) &&
           p.ewma_shift <= 14 && p.minimum_windows != 0 &&
           std::all_of(p.scale_rel.begin(), p.scale_rel.end(),
                       [](float fraction) { return std::isfinite(fraction) && fraction >= 0; });
}

bool valid_quantile(float value)
{
    return value > 0.5f && value <= 1.0f;
}

bool valid_reference(const Reference &ref)
{
    if (!valid_provenance(ref.provenance) || !valid_parameters(ref.parameters) ||
        ref.revision == 0 || ref.learned_windows < min_learned ||
        ref.learned_windows > max_learned || !valid_quantile(ref.upper_quantile)) {
        return false;
    }
    const auto clip = ref.parameters.clip;
    return std::all_of(ref.channel.begin(), ref.channel.end(), [clip](const ChannelReference &c) {
        return std::isfinite(c.center) && std::isfinite(c.spread) && c.spread >= 0 &&
               std::isfinite(c.lo) && std::isfinite(c.hi) && c.lo <= c.center && c.center <= c.hi &&
               std::isfinite(c.scale) && c.scale > 0 && std::isfinite(1.0f / c.scale) &&
               c.bias >= -clip && c.bias <= clip;
    });
}

float quantile(std::span<const float> sorted, float q)
{
    const double position = static_cast<double>(sorted.size() - 1) * q;
    const auto lower = static_cast<size_t>(position);
    const double fraction = position - static_cast<double>(lower);
    if (fraction == 0.0)
        return sorted[lower];
    // Match events.quantile32: values are float32, interpolation is float64.
    const double below = sorted[lower];
    const double gap = static_cast<double>(sorted[lower + 1]) - below;
    const double offset = fraction * gap;
    return static_cast<float>(below + offset);
}

int32_t quantise(float value, float center, float inv, int32_t clip)
{
    const float deviation = value - center;
    const float normalised = deviation * inv;
    const float bound = static_cast<float>(clip);
    // Clamp before conversion, including float overflow from very large finite inputs.
    return static_cast<int32_t>(std::lrintf(std::clamp(normalised * q8, -bound, bound)));
}

void update_cusum(int32_t &sum, uint32_t &length, int32_t step, int32_t cap)
{
    sum = std::clamp(sum + step, int32_t{0}, cap);
    if (sum == 0) {
        length = 0;
    } else if (length < std::numeric_limits<uint32_t>::max()) {
        ++length;
    }
}

bool valid_cusum(int32_t sum, uint32_t length, int32_t cap, int32_t max_step)
{
    return sum >= 0 && sum <= cap && (sum == 0) == (length == 0) &&
           sum <= static_cast<int64_t>(length) * std::max(max_step, int32_t{0});
}

struct Writer {
    std::span<uint8_t> remaining;

    template <class T>
    void put(T value)
    {
        const auto word = std::bit_cast<uint32_t>(value);
        for (size_t i = 0; i < 4; ++i)
            remaining[i] = static_cast<uint8_t>(word >> (8 * i));
        remaining = remaining.subspan(4);
    }
};

struct Reader {
    std::span<const uint8_t> remaining;

    template <class T = uint32_t>
    T get()
    {
        uint32_t word = 0;
        for (size_t i = 0; i < 4; ++i)
            word |= static_cast<uint32_t>(remaining[i]) << (8 * i);
        remaining = remaining.subspan(4);
        return std::bit_cast<T>(word);
    }
};

// CRC-32/ISO-HDLC, as used by the settings store.
constexpr uint32_t crc32(std::span<const uint8_t> bytes)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (uint8_t byte : bytes) {
        crc ^= byte;
        for (int bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
    }
    return ~crc;
}

static_assert(crc32(std::array<uint8_t, 9>{'1', '2', '3', '4', '5', '6', '7', '8', '9'}) ==
              0xCBF43926u);

bool crc_matches(std::span<const uint8_t> bytes)
{
    Reader trailer{bytes.last(crc_bytes)};
    return crc32(bytes.first(bytes.size() - crc_bytes)) == trailer.get();
}

void write_reference(Writer &writer, const Reference &ref)
{
    writer.put(reference_magic);
    writer.put(format_version);
    writer.put(ref.revision);
    writer.put(ref.learned_windows);
    writer.put(ref.provenance.full_scale_g);
    writer.put(ref.provenance.sensor_definition);
    writer.put(ref.provenance.feature_definition);
    writer.put(ref.provenance.mount_version);
    writer.put(ref.upper_quantile);
    writer.put(ref.parameters.limit);
    writer.put(ref.parameters.clip);
    writer.put(ref.parameters.allowance);
    writer.put(ref.parameters.cusum_h);
    writer.put(static_cast<uint32_t>(ref.parameters.minimum_windows));
    writer.put(static_cast<uint32_t>(ref.parameters.ewma_shift));
    writer.put(static_cast<uint32_t>(ref.parameters.falls));
    for (float fraction : ref.parameters.scale_rel)
        writer.put(fraction);
    for (const auto &c : ref.channel) {
        writer.put(c.center);
        writer.put(c.spread);
        writer.put(c.lo);
        writer.put(c.hi);
        writer.put(c.scale);
        writer.put(c.bias);
    }
}

bool read_reference(Reader &reader, Reference &ref)
{
    if (reader.get() != reference_magic || reader.get() != format_version)
        return false;
    ref.revision = reader.get();
    ref.learned_windows = reader.get();
    ref.provenance = {reader.get(), reader.get(), reader.get(), reader.get()};
    ref.upper_quantile = reader.get<float>();
    auto &p = ref.parameters;
    p.limit = reader.get<int32_t>();
    p.clip = reader.get<int32_t>();
    p.allowance = reader.get<int32_t>();
    p.cusum_h = reader.get<int32_t>();
    const auto minimum = reader.get();
    const auto shift = reader.get();
    const auto falls = reader.get();
    if (minimum > std::numeric_limits<uint16_t>::max() || shift > 14 || falls > 1)
        return false;
    p.minimum_windows = static_cast<uint16_t>(minimum);
    p.ewma_shift = static_cast<uint8_t>(shift);
    p.falls = falls != 0;
    for (auto &fraction : p.scale_rel)
        fraction = reader.get<float>();
    for (auto &c : ref.channel) {
        c = {reader.get<float>(), reader.get<float>(), reader.get<float>(),
             reader.get<float>(), reader.get<float>(), reader.get<int32_t>()};
    }
    return true;
}

}  // namespace

bool usable(const Window &window)
{
    return window.quality == Quality::good &&
           std::all_of(window.values.begin(), window.values.end(),
                       [](float value) { return std::isfinite(value); });
}

bool fit_reference(std::span<const Window> windows, std::span<float> scratch, Provenance provenance,
                   uint32_t revision, const Parameters &parameters, Reference &out,
                   float upper_quantile)
{
    const auto count = static_cast<size_t>(std::count_if(windows.begin(), windows.end(), usable));
    if (count < min_learned || count > max_learned || scratch.size() < count || revision == 0 ||
        !valid_provenance(provenance) || !valid_parameters(parameters) ||
        !valid_quantile(upper_quantile)) {
        return false;
    }

    Reference fitted{revision, static_cast<uint32_t>(count), provenance, parameters, upper_quantile,
                     {}};
    auto values = scratch.first(count);
    for (size_t channel = 0; channel < channels; ++channel) {
        auto pos = values.begin();
        for (const auto &window : windows) {
            if (usable(window))
                *pos++ = window.values[channel];
        }
        std::sort(values.begin(), values.end());
        auto &c = fitted.channel[channel];
        c.center = quantile(values, 0.5f);
        c.lo = quantile(values, 1.0f - upper_quantile);
        c.hi = quantile(values, upper_quantile);
        for (auto &value : values)
            value = std::abs(value - c.center);
        std::sort(values.begin(), values.end());
        c.spread = 1.4826f * quantile(values, 0.5f);
        c.scale = std::max(c.spread, parameters.scale_rel[channel % features] * c.center);
        if (c.scale <= 0.0f)
            c.scale = 1e-9f;
        const float inv = 1.0f / c.scale;
        if (!std::isfinite(c.scale) || !std::isfinite(inv))
            return false;

        int64_t total = 0;
        for (const auto &window : windows) {
            if (usable(window))
                total += quantise(window.values[channel], c.center, inv, parameters.clip);
        }
        c.bias = static_cast<int32_t>(total / static_cast<int64_t>(count));
    }
    out = fitted;
    return true;
}

Detector::Detector(Provenance current) : current_(current) {}

void Detector::set_provenance(Provenance current)
{
    if (current_ != current) {
        current_ = current;
        discard();
    }
}

bool Detector::approve(const Reference &candidate)
{
    if (candidate.provenance != current_ || !valid_reference(candidate))
        return false;
    reference_ = candidate;
    for (size_t c = 0; c < channels; ++c)
        inv_[c] = 1.0f / reference_.channel[c].scale;
    reset_trend();
    return true;
}

void Detector::discard()
{
    reference_ = {};
    reset_trend();
}

void Detector::reset_trend()
{
    state_ = {};
}

const Reference *Detector::reference() const
{
    return reference_.revision ? &reference_ : nullptr;
}

std::array<Trend, channels> Detector::trend() const
{
    std::array<Trend, channels> result{};
    for (size_t channel = 0; channel < channels; ++channel)
        result[channel] = state_[channel].trend;
    return result;
}

Notices Detector::step(const Window &window, uint32_t number)
{
    Notices notices;
    if (!reference() || window.quality != Quality::good)
        return notices;

    const auto &p = reference_.parameters;
    for (size_t channel = 0; channel < channels; ++channel) {
        const float value = window.values[channel];
        if (!std::isfinite(value))
            continue;
        const auto &ref = reference_.channel[channel];
        auto &state = state_[channel];
        auto &trend = state.trend;
        const int32_t u = quantise(value, ref.center, inv_[channel], p.clip) - ref.bias;
        trend.accumulator += u - (trend.accumulator >> p.ewma_shift);
        const int32_t e = trend.accumulator >> p.ewma_shift;
        update_cusum(trend.up, trend.up_windows, u - p.allowance, 2 * p.cusum_h);
        update_cusum(trend.down, trend.down_windows, -u - p.allowance, 2 * p.cusum_h);

        const auto emit = [&](Edge edge) {
            const int32_t direction = static_cast<int32_t>(state.active);
            const float size = static_cast<float>(direction * state.magnitude) / q8;
            const float change = ref.center != 0.0f ? (size * ref.scale) / ref.center
                                                    : std::numeric_limits<float>::quiet_NaN();
            notices.items[notices.count++] = {
                number, state.start_window, change, static_cast<uint8_t>(channel), state.active,
                edge,   state.causes};
        };

        if (state.active != Direction::none) {
            const auto cusum = state.active == Direction::rise ? trend.up : trend.down;
            if (cusum == 0 && e * static_cast<int32_t>(state.active) < p.limit / 2) {
                emit(Edge::end);
                state.active = Direction::none;
                state.start_window = 0;
                state.magnitude = 0;
                state.causes = 0;
            }
            continue;
        }

        // Match Stage C's rise-first priority if both directions qualify in a single window.
        Direction direction = Direction::none;
        uint8_t causes = (e >= p.limit ? by_ewma : 0) | (trend.up >= p.cusum_h ? by_cusum : 0);
        if (causes != 0) {
            direction = Direction::rise;
        } else if (p.falls) {
            causes = (e <= -p.limit ? by_ewma : 0) | (trend.down >= p.cusum_h ? by_cusum : 0);
            if (causes != 0)
                direction = Direction::fall;
        }
        if (direction == Direction::none) {
            state.consecutive = 0;
            continue;
        }

        const int32_t sign = static_cast<int32_t>(direction);
        state.consecutive = state.consecutive * sign > 0 ? state.consecutive + sign : sign;
        if (std::abs(state.consecutive) < p.minimum_windows)
            continue;

        int32_t magnitude = std::abs(e);
        if (causes & by_cusum) {
            const auto cusum =
                static_cast<uint32_t>(direction == Direction::rise ? trend.up : trend.down);
            const auto length =
                direction == Direction::rise ? trend.up_windows : trend.down_windows;
            magnitude = std::max(magnitude, p.allowance + static_cast<int32_t>(cusum / length));
        }
        state.consecutive = 0;
        state.active = direction;
        state.start_window = number;
        state.magnitude = magnitude;
        state.causes = causes;
        emit(Edge::start);
    }
    return notices;
}

bool Detector::save_reference(ReferenceBytes &out) const
{
    if (!reference())
        return false;
    Writer writer{out};
    write_reference(writer, reference_);
    writer.put(crc32(std::span{out}.first(out.size() - crc_bytes)));
    return true;
}

bool Detector::load_reference(std::span<const uint8_t> bytes)
{
    if (bytes.size() != ReferenceBytes{}.size() || !crc_matches(bytes))
        return false;
    Reference ref{};
    Reader reader{bytes};
    return read_reference(reader, ref) && approve(ref);
}

bool Detector::save_checkpoint(CheckpointBytes &out, CheckpointPosition position) const
{
    if (!reference())
        return false;

    Writer writer{out};
    writer.put(checkpoint_magic);
    writer.put(format_version);
    writer.put(reference_.revision);
    writer.put(static_cast<uint32_t>(position.capture_epoch));
    writer.put(static_cast<uint32_t>(position.capture_epoch >> 32));
    writer.put(position.window);
    for (const auto &state : state_) {
        writer.put(state.trend.accumulator);
        writer.put(state.trend.up);
        writer.put(state.trend.down);
        writer.put(state.trend.up_windows);
        writer.put(state.trend.down_windows);
        writer.put(state.consecutive);
        writer.put(state.start_window);
        writer.put(state.magnitude);
        writer.put(static_cast<int32_t>(state.active));
        writer.put(static_cast<uint32_t>(state.causes));
    }
    writer.put(crc32(std::span{out}.first(out.size() - crc_bytes)));
    return true;
}

bool Detector::valid_state(const ChannelState &state, const ChannelReference &ref,
                           const Parameters &p)
{
    const auto &trend = state.trend;
    const int32_t weight = 1 << p.ewma_shift;
    const int32_t lower = (-p.clip - ref.bias) * weight;
    const int32_t upper = (p.clip - ref.bias) * weight;
    const int32_t minimum = p.minimum_windows;
    const int32_t cap = 2 * p.cusum_h;
    if (trend.accumulator < lower || trend.accumulator > upper ||
        !valid_cusum(trend.up, trend.up_windows, cap, p.clip - ref.bias - p.allowance) ||
        !valid_cusum(trend.down, trend.down_windows, cap, p.clip + ref.bias - p.allowance) ||
        state.consecutive <= -minimum || state.consecutive >= minimum ||
        (!p.falls && (state.consecutive < 0 || state.active == Direction::fall))) {
        return false;
    }
    if (state.active == Direction::none)
        return state.start_window == 0 && state.magnitude == 0 && state.causes == 0;
    return state.consecutive == 0 && state.magnitude >= 0 && state.magnitude <= 2 * p.clip &&
           state.causes != 0;
}

bool Detector::load_checkpoint(std::span<const uint8_t> bytes, uint64_t capture_epoch,
                               uint32_t &last_window)
{
    reset_trend();
    if (!reference() || bytes.size() != CheckpointBytes{}.size() || !crc_matches(bytes))
        return false;
    Reader reader{bytes};
    if (reader.get() != checkpoint_magic || reader.get() != format_version ||
        reader.get() != reference_.revision) {
        return false;
    }

    const uint64_t epoch_low = reader.get();
    const uint64_t saved_epoch = epoch_low | (static_cast<uint64_t>(reader.get()) << 32);
    if (saved_epoch != capture_epoch)
        return false;
    const auto saved_window = reader.get();

    std::array<ChannelState, channels> restored{};
    for (size_t c = 0; c < channels; ++c) {
        auto &state = restored[c];
        state.trend = {reader.get<int32_t>(), reader.get<int32_t>(), reader.get<int32_t>(),
                       reader.get(), reader.get()};
        state.consecutive = reader.get<int32_t>();
        state.start_window = reader.get();
        state.magnitude = reader.get<int32_t>();
        const auto direction = reader.get<int32_t>();
        const auto causes = reader.get();
        if (direction < -1 || direction > 1 || causes > (by_ewma | by_cusum))
            return false;
        state.active = static_cast<Direction>(direction);
        state.causes = static_cast<uint8_t>(causes);
        if (state.start_window > saved_window ||
            !valid_state(state, reference_.channel[c], reference_.parameters)) {
            return false;
        }
    }

    state_ = restored;
    last_window = saved_window;
    return true;
}

}  // namespace health_trend
