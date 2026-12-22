#include "setup_validation.hpp"

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <limits>

#include "iis3dwb.hpp"
#include "processing.hpp"

namespace setup {
namespace {

constexpr auto RANGES = [] {
    std::array<Value, iis3dwb::ranges_g.size()> values{};
    for (size_t i = 0; i < values.size(); ++i) {
        values[i] = static_cast<double>(iis3dwb::ranges_g[i]);
    }
    return values;
}();
constexpr Value LEARN_MODES[] = {"continuous", "fixed"};
constexpr Value DATA_MODES[] = {"raw", "monitor", "gsvmulti"};
constexpr Value OUTPUTS[] = {"usb", "tcp"};
constexpr Value BURSTS[] = {"poll", "dma"};
constexpr Value RESAMPLERS[] = {"plain", "dsp"};

namespace limits = monitor::limits;

// The setters take checked values, so these conversions cannot overflow.
uint32_t whole(const Value &value)
{
    return static_cast<uint32_t>(value.number);
}

float real(const Value &value)
{
    return static_cast<float>(value.number);
}

// Not transferable: how the host is connected (data.*) and settings that belong to this
// board's wiring or to measurements of the firmware itself (sensor.spi_*, processing.resampler).
// Columns: key, kind, unit, min, max, options, transferable, sensor, effect, get, set.
// clang-format off
constexpr Field FIELDS[] = {
    {"range_g", Kind::choice, "g", {}, {}, RANGES, true, true, Effect::next_capture,
     [](const Values &v) -> Value { return double(v.range_g); },
     [](Values &v, const Value &to) { v.range_g = static_cast<uint8_t>(to.number); }},
    {"spectrum.interval_s", Kind::integer, "s", 0.0, double(processing::max_spectrum_interval_s),
     {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.spectrum_interval_s); },
     [](Values &v, const Value &to) { v.spectrum_interval_s = whole(to); }},
    {"monitor.enabled", Kind::boolean, nullptr, {}, {}, {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.enabled; },
     [](Values &v, const Value &to) { v.monitor.enabled = to.number != 0; }},
    {"monitor.mode", Kind::choice, nullptr, {}, {}, LEARN_MODES, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.fixed ? "fixed" : "continuous"; },
     [](Values &v, const Value &to) { v.monitor.fixed = to.text == "fixed"; }},
    {"monitor.learn_s", Kind::integer, "s", double(limits::learn_min_s),
     double(limits::learn_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.learn_s); },
     [](Values &v, const Value &to) { v.monitor.learn_s = whole(to); }},
    {"monitor.horizon_s", Kind::integer, "s", double(limits::horizon_min_s),
     double(limits::horizon_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.horizon_s); },
     [](Values &v, const Value &to) { v.monitor.horizon_s = whole(to); }},
    {"monitor.quantile", Kind::number, nullptr, double(limits::quantile_min),
     double(limits::quantile_max), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.quantile); },
     [](Values &v, const Value &to) { v.monitor.quantile = real(to); }},
    {"monitor.k", Kind::number, "spreads", double(limits::k_min), double(limits::k_max), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.k); },
     [](Values &v, const Value &to) { v.monitor.k = real(to); }},
    {"monitor.impact_z", Kind::number, "sigma", 0.0, double(limits::impact_z_max), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.impact_z); },
     [](Values &v, const Value &to) { v.monitor.impact_z = real(to); }},
    {"monitor.floor_rms", Kind::number, "m/s2", double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[0]); },
     [](Values &v, const Value &to) { v.monitor.floor[0] = real(to); }},
    {"monitor.floor_peak", Kind::number, "m/s2", double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[1]); },
     [](Values &v, const Value &to) { v.monitor.floor[1] = real(to); }},
    {"monitor.floor_kurtosis", Kind::number, nullptr, double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[2]); },
     [](Values &v, const Value &to) { v.monitor.floor[2] = real(to); }},
    {"monitor.drop", Kind::boolean, nullptr, {}, {}, {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.drop; },
     [](Values &v, const Value &to) { v.monitor.drop = to.number != 0; }},
    {"monitor.pre_s", Kind::integer, "s", 0.0, double(limits::pre_max_s), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.pre_s); },
     [](Values &v, const Value &to) { v.monitor.pre_s = whole(to); }},
    {"monitor.post_s", Kind::integer, "s", double(limits::post_min_s),
     double(limits::post_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.post_s); },
     [](Values &v, const Value &to) { v.monitor.post_s = whole(to); }},
    {"monitor.max_s", Kind::integer, "s", double(limits::event_min_s),
     double(limits::event_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.max_s); },
     [](Values &v, const Value &to) { v.monitor.max_s = whole(to); }},
    {"monitor.rhythm_threshold", Kind::number, "m/s2", 0.0, double(limits::rhythm_max), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.rhythm_threshold); },
     [](Values &v, const Value &to) { v.monitor.rhythm_threshold = real(to); }},
    {"acquisition.autostart", Kind::boolean, nullptr, {}, {}, {}, false, false, Effect::now,
     [](const Values &v) -> Value { return v.autonomous_on_boot; },
     [](Values &v, const Value &to) { v.autonomous_on_boot = to.number != 0; }},
    {"data.mode", Kind::choice, nullptr, {}, {}, DATA_MODES, false, false, Effect::now,
     [](const Values &v) -> Value { return v.mode; },
     [](Values &v, const Value &to) { v.mode = to.text.data(); }},
    {"data.output", Kind::choice, nullptr, {}, {}, OUTPUTS, false, false, Effect::now,
     [](const Values &v) -> Value { return v.output; },
     [](Values &v, const Value &to) { v.output = to.text.data(); }},
    {"sensor.spi_clock_hz", Kind::integer, "Hz", double(iis3dwb::min_clock_hz),
     double(iis3dwb::max_clock_hz), {}, false, true, Effect::next_capture,
     [](const Values &v) -> Value { return double(v.spi_clock_hz); },
     [](Values &v, const Value &to) { v.spi_clock_hz = static_cast<int>(to.number); }},
    {"sensor.spi_burst", Kind::choice, nullptr, {}, {}, BURSTS, false, true, Effect::next_capture,
     [](const Values &v) -> Value { return v.spi_dma ? "dma" : "poll"; },
     [](Values &v, const Value &to) { v.spi_dma = to.text == "dma"; }},
    {"processing.resampler", Kind::choice, nullptr, {}, {}, RESAMPLERS, false, false,
     Effect::next_capture,
     [](const Values &v) -> Value { return v.resampler_dsp ? "dsp" : "plain"; },
     [](Values &v, const Value &to) { v.resampler_dsp = to.text == "dsp"; }},
    {"sensor.rate_hz", Kind::integer, "Hz", {}, {}, {}, false, true, Effect::fixed,
     [](const Values &) -> Value { return double(capture::nominal_rate_hz); }, nullptr},
    {"processing.rate_hz", Kind::integer, "Hz", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::output_rate_hz); }, nullptr},
    {"processing.window_samples", Kind::integer, "samples", {}, {}, {}, false, false,
     Effect::fixed,
     [](const Values &) -> Value { return double(processing::window_samples); }, nullptr},
    {"spectrum.fft_size", Kind::integer, "samples", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::fft_size); }, nullptr},
    {"spectrum.fft_hop", Kind::integer, "samples", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::fft_hop); }, nullptr},
};
// clang-format on

// These settings may only change while no capture runs.
bool needs_idle(const Field &field)
{
    const std::string_view key(field.key);
    return key.starts_with("sensor.spi_") || key.starts_with("data.");
}

Error check_number(const Field &field, double &number)
{
    const bool has_max = field.max.type != Value::Type::none;
    if (!std::isfinite(number)) {
        return Error::out_of_range;
    }
    if (field.kind == Kind::integer) {
        if (number != std::floor(number)) {
            return Error::wrong_type;
        }
    } else {
        // The setting has float32 precision. Compare what it would hold.
        const double magnitude = std::fabs(number);
        if (magnitude > static_cast<double>(std::numeric_limits<float>::max())) {
            return Error::out_of_range;
        }
        number = static_cast<double>(static_cast<float>(number));
    }
    number += 0.0;  // no negative zero
    return number < field.min.number || (has_max && number > field.max.number) ? Error::out_of_range
                                                                               : Error::none;
}

// Writes text with snprintf and never past the end.
class Text {
public:
    explicit Text(std::span<char> out) : out_(out) {}

    [[gnu::format(printf, 2, 3)]] void add(const char *format, ...)
    {
        va_list arguments;
        va_start(arguments, format);
        const int length =
            std::vsnprintf(out_.data() + size_, out_.size() - size_, format, arguments);
        va_end(arguments);
        size_ = std::min(size_ + static_cast<size_t>(std::max(length, 0)), out_.size() - 1);
    }

    size_t size() const
    {
        return size_;
    }

private:
    std::span<char> out_;
    size_t size_ = 0;
};

}  // namespace

Values default_values()
{
    return {iis3dwb::default_range_g,
            processing::default_spectrum_interval_s,
            monitor::default_settings(),
            iis3dwb::default_clock_hz,
            true,
            true,
            "raw",
            "usb"};
}

bool Value::operator==(const Value &other) const
{
    return type == other.type && (type == Type::text ? text == other.text : number == other.number);
}

std::span<const Field> all_fields()
{
    return FIELDS;
}

const Field *find_field(std::string_view key, std::span<const Field> fields)
{
    for (const Field &field : fields) {
        if (key == field.key) {
            return &field;
        }
    }
    return nullptr;
}

const char *name(Error error)
{
    switch (error) {
        case Error::none:
            return nullptr;
        case Error::unknown_field:
            return "unknownField";
        case Error::duplicate_field:
            return "duplicateField";
        case Error::read_only:
            return "readOnly";
        case Error::wrong_type:
            return "wrongType";
        case Error::out_of_range:
            return "outOfRange";
        case Error::not_allowed:
            return "notAllowed";
        case Error::conflict:
            return "conflict";
        case Error::blocked:
            return "blocked";
        case Error::busy:
            return "busy";
    }
    return nullptr;
}

Error check(const Field &field, Value &value)
{
    if (field.set == nullptr) {
        return Error::read_only;
    }
    if (field.kind == Kind::boolean) {
        return value.type == Value::Type::boolean ? Error::none : Error::wrong_type;
    }
    if (field.kind == Kind::choice) {
        if (value.type != field.options.front().type) {
            return Error::wrong_type;
        }
        for (const Value &option : field.options) {
            if (option == value) {
                value = option;
                return Error::none;
            }
        }
        return Error::not_allowed;
    }
    if (value.type != Value::Type::number) {
        return Error::wrong_type;
    }
    const Error error = check_number(field, value.number);
    // Rule B is off (0) or has a margin of 2 to 8.
    if (error == Error::none && std::string_view(field.key) == "monitor.impact_z" &&
        value.number > 0 && value.number < double(limits::impact_z_min)) {
        return Error::out_of_range;
    }
    return error;
}

bool valid(const monitor::Settings &settings)
{
    Values values{};
    values.monitor = settings;
    return std::ranges::all_of(FIELDS, [&](const Field &field) {
        Value value = field.get(values);
        return !std::string_view(field.key).starts_with("monitor.") ||
               check(field, value) == Error::none;
    });
}

bool connection_allowed(std::string_view mode, std::string_view output)
{
    return mode != "gsvmulti" || output == "usb";
}

Sensor inspect_sensor(uint8_t id, capture::State state)
{
    // An open or shorted MISO line reads as all zeros or all ones.
    const bool answers = id != 0x00 && id != 0xFF;
    const bool recognised = id == iis3dwb::who_am_i;
    if (state == capture::State::initialising) {
        return {"initialising", "sensorInitialising", recognised, answers};
    }
    if (!answers) {
        return {"notDetected", "sensorNotDetected", false, false};
    }
    if (!recognised) {
        return {"unknown", "sensorUnknown", false, true};
    }
    if (state == capture::State::unavailable) {
        return {"failed", "sensorFailed", true, true};
    }
    return {"ok", nullptr, true, true};
}

Conditions conditions(uint8_t sensor_id, capture::State state)
{
    return {inspect_sensor(sensor_id, state).problem, capture::session_active(state)};
}

size_t propose(const Values &current, const presets::Preset *preset,
               std::span<const Change> changes, const Conditions &conditions, Values &candidate,
               std::span<Problem> problems, std::span<const Field> fields)
{
    size_t count = 0;
    // Records a problem. True when the list is full and the check ends.
    const auto add = [&](const Problem &problem) {
        if (count < problems.size()) {
            problems[count++] = problem;
        }
        return count == problems.size();
    };
    candidate = current;
    if (preset != nullptr) {
        candidate.range_g = preset->range_g;
        candidate.spectrum_interval_s = preset->spectrum_interval_s;
        candidate.monitor = preset->monitor;
        for (const Field &field : fields) {
            Value value = field.get(candidate);
            const Error error = field.set != nullptr ? check(field, value) : Error::none;
            if (error != Error::none && add({error, field.key, &field, nullptr})) {
                return count;
            }
        }
    }
    // A refused change is left out, so the next ones are checked on their own.
    for (size_t i = 0; i < changes.size(); ++i) {
        const Field *field = find_field(changes[i].key, fields);
        if (field == nullptr) {
            if (add({Error::unknown_field, changes[i].key, nullptr, nullptr})) {
                return count;
            }
            continue;
        }
        bool duplicate = false;
        for (size_t j = 0; j < i; ++j) {
            duplicate = duplicate || changes[j].key == changes[i].key;
        }
        if (duplicate) {
            if (add({Error::duplicate_field, changes[i].key, field, nullptr})) {
                return count;
            }
            continue;
        }
        Value value = changes[i].value;
        const Error error = check(*field, value);
        if (error != Error::none) {
            if (add({error, changes[i].key, field, nullptr})) {
                return count;
            }
            continue;
        }
        field->set(candidate, value);
    }
    if (!connection_allowed(candidate.mode, candidate.output)) {
        // Name the setting the request changed, so the answer helps.
        const bool output = std::string_view(candidate.output) != current.output;
        const Field *field = find_field(output ? "data.output" : "data.mode");
        if (add({Error::conflict, field->key, field, nullptr})) {
            return count;
        }
    }
    for (const Field &field : fields) {
        if (field.get(current) == field.get(candidate)) {
            continue;
        }
        if (field.sensor && conditions.sensor_problem != nullptr) {
            if (add({Error::blocked, field.key, &field, conditions.sensor_problem})) {
                return count;
            }
        } else if (needs_idle(field) && conditions.capturing &&
                   add({Error::busy, field.key, &field, nullptr})) {
            return count;
        }
    }
    return count;
}

Problem propose(const Values &current, const presets::Preset *preset,
                std::span<const Change> changes, const Conditions &conditions, Values &candidate,
                std::span<const Field> fields)
{
    Problem first;
    propose(current, preset, changes, conditions, candidate, {&first, 1}, fields);
    return first;
}

bool repair(Values &values)
{
    const Values defaults = default_values();
    bool complete = true;
    for (const Field &field : FIELDS) {
        Value value = field.get(values);
        if (field.set != nullptr && check(field, value) != Error::none) {
            field.set(values, field.get(defaults));
            complete = false;
        }
    }
    if (!connection_allowed(values.mode, values.output)) {
        values.output = defaults.output;
        complete = false;
    }
    return complete;
}

bool allowed(const Problem &problem, const Values &candidate, const Value &option)
{
    if (problem.error != Error::conflict) {
        return true;
    }
    Values other = candidate;
    problem.field->set(other, option);
    return connection_allowed(other.mode, other.output);
}

size_t explain(const Problem &problem, std::span<char> out, double scale, const char *unit)
{
    Text text(out);
    const Field *field = problem.field;
    if (problem.error == Error::busy) {
        // Without a reason the setting waits for the end of the capture.
        text.add("busy %.*s, %s", static_cast<int>(problem.key.size()), problem.key.data(),
                 problem.reason != nullptr ? "the node is restoring its saved settings, try again"
                                           : "stop the capture first");
        return text.size();
    }
    text.add("error %s %.*s", name(problem.error), static_cast<int>(problem.key.size()),
             problem.key.data());
    if (problem.error == Error::blocked) {
        text.add(", %s", problem.reason);
    } else if (problem.error == Error::conflict) {
        text.add(", GSVmulti needs USB");
    } else if (problem.error == Error::not_allowed || problem.error == Error::out_of_range ||
               problem.error == Error::wrong_type) {
        unit = unit != nullptr ? unit : field->unit;
        text.add(", use");
        if (field->kind == Kind::boolean) {
            text.add(" true or false");
        } else if (field->kind == Kind::choice) {
            for (size_t i = 0; i < field->options.size(); ++i) {
                const Value &option = field->options[i];
                text.add("%s", i == 0 ? " " : i + 1 == field->options.size() ? " or " : ", ");
                if (option.type == Value::Type::text) {
                    text.add("%.*s", static_cast<int>(option.text.size()), option.text.data());
                } else {
                    text.add("%g", option.number);
                }
            }
        } else if (std::string_view(field->key) == "monitor.impact_z") {
            text.add(" 0 (off) or %.7g to %.7g", double(limits::impact_z_min) * scale,
                     field->max.number * scale);
        } else if (field->max.type == Value::Type::none) {
            text.add(" at least %.7g", field->min.number * scale);
        } else {
            text.add("%s %.7g to %.7g",
                     field->kind == Kind::integer && scale == 1 ? " a whole number" : "",
                     field->min.number * scale, field->max.number * scale);
        }
        if (unit != nullptr) {
            text.add(" %s", unit);
        }
    }
    return text.size();
}

}  // namespace setup
