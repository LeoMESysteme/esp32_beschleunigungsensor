#include "setup_service.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>

#include "data_stream.hpp"
#include "device_identity.hpp"
#include "iis3dwb.hpp"
#include "node_store.hpp"
#include "presets.hpp"

namespace setup {
namespace {

// ---- Fields -----------------------------------------------------------------------------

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

constexpr char SPECTRUM_INTERVAL[] = "spectrum.interval_s";
constexpr char SPI_BURST[] = "sensor.spi_burst";
constexpr char RESAMPLER[] = "processing.resampler";

namespace limits = monitor::limits;

// Not transferable: how the host is connected (data.*) and settings that belong to this
// board's wiring or to measurements of the firmware itself (sensor.spi_*, processing.resampler).
// Columns: key, kind, unit, min, max, options, transferable, sensor, effect, value.
// clang-format off
constexpr Field FIELDS[] = {
    {"range_g", Kind::choice, "g", {}, {}, RANGES, true, true, Effect::next_capture,
     [](const Values &v) -> Value { return double(v.range_g); }},
    {SPECTRUM_INTERVAL, Kind::integer, "s", 0.0, double(processing::max_spectrum_interval_s), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.spectrum_interval_s); }},
    {"monitor.enabled", Kind::boolean, nullptr, {}, {}, {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.enabled; }},
    {"monitor.mode", Kind::choice, nullptr, {}, {}, LEARN_MODES, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.fixed ? "fixed" : "continuous"; }},
    {"monitor.learn_s", Kind::integer, "s", double(limits::learn_min_s),
     double(limits::learn_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.learn_s); }},
    {"monitor.horizon_s", Kind::integer, "s", double(limits::horizon_min_s),
     double(limits::horizon_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.horizon_s); }},
    {"monitor.quantile", Kind::number, nullptr, double(limits::quantile_min),
     double(limits::quantile_max), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.quantile); }},
    {"monitor.k", Kind::number, "spreads", double(limits::k_min), double(limits::k_max), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.k); }},
    {"monitor.floor_rms", Kind::number, "m/s2", double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[0]); }},
    {"monitor.floor_peak", Kind::number, "m/s2", double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[1]); }},
    {"monitor.floor_kurtosis", Kind::number, nullptr, double(limits::floor_min), {}, {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.floor[2]); }},
    {"monitor.drop", Kind::boolean, nullptr, {}, {}, {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return v.monitor.drop; }},
    {"monitor.pre_s", Kind::integer, "s", 0.0, double(limits::pre_max_s), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.pre_s); }},
    {"monitor.post_s", Kind::integer, "s", double(limits::post_min_s),
     double(limits::post_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.post_s); }},
    {"monitor.max_s", Kind::integer, "s", double(limits::event_min_s),
     double(limits::event_max_s), {}, true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.max_s); }},
    {"monitor.rhythm_threshold", Kind::number, "m/s2", 0.0, double(limits::rhythm_max), {},
     true, false, Effect::next_window,
     [](const Values &v) -> Value { return double(v.monitor.rhythm_threshold); }},
    {"data.mode", Kind::choice, nullptr, {}, {}, DATA_MODES, false, false, Effect::now,
     [](const Values &v) -> Value { return v.mode; }},
    {"data.output", Kind::choice, nullptr, {}, {}, OUTPUTS, false, false, Effect::now,
     [](const Values &v) -> Value { return v.output; }},
    {"sensor.spi_clock_hz", Kind::integer, "Hz", double(iis3dwb::min_clock_hz),
     double(iis3dwb::max_clock_hz), {}, false, true, Effect::next_capture,
     [](const Values &v) -> Value { return double(v.spi_clock_hz); }},
    {SPI_BURST, Kind::choice, nullptr, {}, {}, BURSTS, false, true, Effect::next_capture,
     [](const Values &v) -> Value { return v.spi_dma ? "dma" : "poll"; }},
    {RESAMPLER, Kind::choice, nullptr, {}, {}, RESAMPLERS, false, false, Effect::next_capture,
     [](const Values &v) -> Value { return v.resampler_dsp ? "dsp" : "plain"; }},
    {"sensor.rate_hz", Kind::integer, "Hz", {}, {}, {}, false, true, Effect::fixed,
     [](const Values &) -> Value { return double(capture::nominal_rate_hz); }},
    {"processing.rate_hz", Kind::integer, "Hz", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::output_rate_hz); }},
    {"processing.window_samples", Kind::integer, "samples", {}, {}, {}, false, false,
     Effect::fixed, [](const Values &) -> Value { return double(processing::window_samples); }},
    {"spectrum.fft_size", Kind::integer, "samples", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::fft_size); }},
    {"spectrum.fft_hop", Kind::integer, "samples", {}, {}, {}, false, false, Effect::fixed,
     [](const Values &) -> Value { return double(processing::fft_hop); }},
};
// clang-format on

bool is(const Field &field, std::string_view key)
{
    return key == field.key;
}

bool is_monitor(const Field &field)
{
    return std::string_view(field.key).starts_with("monitor.");
}

const char *name(Kind kind)
{
    switch (kind) {
        case Kind::boolean:
            return "boolean";
        case Kind::integer:
            return "integer";
        case Kind::number:
            return "number";
        case Kind::choice:
            return "choice";
    }
    return nullptr;
}

const char *name(Effect effect)
{
    switch (effect) {
        case Effect::fixed:
            return "fixed";
        case Effect::now:
            return "now";
        case Effect::next_window:
            return "nextWindow";
        case Effect::next_capture:
            return "nextCapture";
    }
    return nullptr;
}

const char *name(capture::State state)
{
    switch (state) {
        case capture::State::initialising:
            return "initialising";
        case capture::State::unavailable:
            return "unavailable";
        case capture::State::idle:
            return "idle";
        case capture::State::starting:
            return "starting";
        case capture::State::recording:
            return "recording";
        case capture::State::finished:
            return "finished";
    }
    return nullptr;
}

const char *name(monitor::Phase phase)
{
    switch (phase) {
        case monitor::Phase::off:
            return "off";
        case monitor::Phase::learning:
            return "learning";
        case monitor::Phase::armed:
            return "armed";
        case monitor::Phase::event:
            return "event";
    }
    return nullptr;
}

// ---- Operations -------------------------------------------------------------------------

struct Operation {
    const char *name;
    bool supported;
};

constexpr Operation OPERATIONS[] = {
    {"describe", true}, {"read", true},           {"status", true},        {"validate", false},
    {"apply", false},   {"preview.start", false}, {"preview.stop", false},
};

const Operation *find_operation(std::string_view name)
{
    for (const Operation &operation : OPERATIONS) {
        if (name == operation.name) {
            return &operation;
        }
    }
    return nullptr;
}

// ---- Output -----------------------------------------------------------------------------

// Writes nested members either as one line of JSON or as indented text. In the text, arrays and
// everything below the second level share one line.
class Out {
public:
    Out(std::span<char> buffer, bool text) : buffer_(buffer), text_(text) {}

    void open(const char *key)
    {
        if (!text_) {
            begin(key);
            raw("{");
        } else if (depth_ == 1) {
            raw("  ");
            raw(key);
            raw("\r\n");
        } else if (depth_ > 1) {
            begin(key);
        }
        first_[++depth_] = true;
    }

    void close()
    {
        --depth_;
        if (!text_) {
            raw("}");
        } else if (depth_ == 2) {
            raw("\r\n");
        }
    }

    void put(const char *key, const Value &value)
    {
        begin(key);
        write(value);
        end();
    }

    void put(const char *key, std::span<const Value> values)
    {
        begin_array(key);
        for (const Value &value : values) {
            item(value);
        }
        end_array();
    }

    // Checked identifiers of the request.
    void put_identifier(const char *key, std::string_view value)
    {
        begin(key);
        raw("\"");
        raw(value);
        raw("\"");
    }

    void begin_array(const char *key)
    {
        begin(key);
        raw(text_ ? "" : "[");
        first_item_ = true;
    }

    void item(const Value &value)
    {
        raw(first_item_ ? "" : text_ ? " " : ",");
        first_item_ = false;
        write(value);
    }

    void end_array()
    {
        raw(text_ ? "" : "]");
        end();
    }

    void append(std::string_view end)
    {
        raw(end);
    }

    // The finished reply, or an empty view when it did not fit.
    std::string_view view() const
    {
        return overflow_ ? std::string_view{} : std::string_view(buffer_.data(), size_);
    }

private:
    void begin(const char *key)
    {
        if (!text_) {
            raw(first_[depth_] ? "" : ",");
            if (key != nullptr) {
                raw("\"");
                raw(key);
                raw("\":");
            }
        } else if (depth_ <= 2) {
            char padded[48];
            std::snprintf(padded, sizeof(padded), "%*s%-*s ", depth_ * 2, "", depth_ == 1 ? 14 : 26,
                          key);
            raw(padded);
        } else {
            raw(first_[depth_] ? "" : ", ");
            raw(key);
            raw(" ");
        }
        first_[depth_] = false;
    }

    void end()
    {
        if (text_ && depth_ <= 2) {
            raw("\r\n");
        }
    }

    void write(const Value &value)
    {
        switch (value.type) {
            case Value::Type::none:
                raw(text_ ? "-" : "null");
                break;
            case Value::Type::boolean:
                raw(value.number != 0 ? (text_ ? "yes" : "true") : (text_ ? "no" : "false"));
                break;
            case Value::Type::number:
                write_number(value.number);
                break;
            case Value::Type::text:
                raw(text_ ? "" : "\"");
                write_text(value.text);
                raw(text_ ? "" : "\"");
                break;
        }
    }

    void write_number(double value)
    {
        if (!std::isfinite(value)) {
            raw(text_ ? "-" : "null");
            return;
        }
        // Seven digits hide the float32 rounding of values such as 0.99.
        const bool whole = value == std::floor(value) && std::fabs(value) < 1e15;
        char number[32];
        std::snprintf(number, sizeof(number), whole ? "%.0f" : "%.7g", value);
        raw(number);
    }

    void write_text(std::string_view text)
    {
        for (const char &ch : text) {
            if (static_cast<unsigned char>(ch) < 0x20) {
                raw(" ");
                continue;
            }
            if (!text_ && (ch == '"' || ch == '\\')) {
                raw("\\");
            }
            raw(std::string_view(&ch, 1));
        }
    }

    void raw(std::string_view text)
    {
        if (text.size() > buffer_.size() - size_) {
            overflow_ = true;
            return;
        }
        text.copy(buffer_.data() + size_, text.size());
        size_ += text.size();
    }

    std::span<char> buffer_;
    size_t size_ = 0;
    int depth_ = 0;
    std::array<bool, 8> first_{true};
    bool first_item_ = true;
    bool text_;
    bool overflow_ = false;
};

// ---- Requests ---------------------------------------------------------------------------

struct Request {
    std::string_view operation;
    std::string_view id;
    std::string_view device;
};

// Reads the members the service needs and checks the syntax of everything else.
class Parser {
public:
    explicit Parser(std::string_view text) : text_(text) {}

    bool parse(Request &request)
    {
        skip();
        if (!take('{')) {
            return false;
        }
        do {
            std::string_view key;
            if (!string(key) || !take(':')) {
                return false;
            }
            std::string_view *member = key == "op"          ? &request.operation
                                       : key == "requestId" ? &request.id
                                       : key == "deviceId"  ? &request.device
                                                            : nullptr;
            if (member == nullptr) {
                if (!value(0)) {
                    return false;
                }
            } else if (!member->empty() || !string(*member) || !identifier(*member)) {
                return false;
            }
        } while (take(','));
        return take('}') && text_.empty() && !request.operation.empty() && !request.id.empty();
    }

private:
    static constexpr int MAX_DEPTH = 4;
    static constexpr size_t MAX_IDENTIFIER = 32;

    static bool digit(char ch)
    {
        return ch >= '0' && ch <= '9';
    }

    // Identifiers go back into the reply, so they must not need escaping.
    static bool identifier(std::string_view text)
    {
        return !text.empty() && text.size() <= MAX_IDENTIFIER &&
               std::ranges::all_of(text, [](char ch) {
                   return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || digit(ch) ||
                          ch == '-' || ch == '_' || ch == '.';
               });
    }

    void skip()
    {
        while (!text_.empty() && (text_.front() == ' ' || text_.front() == '\t')) {
            text_.remove_prefix(1);
        }
    }

    bool take(char ch)
    {
        if (text_.empty() || text_.front() != ch) {
            return false;
        }
        text_.remove_prefix(1);
        skip();
        return true;
    }

    bool word(std::string_view expected)
    {
        if (!text_.starts_with(expected)) {
            return false;
        }
        text_.remove_prefix(expected.size());
        skip();
        return true;
    }

    // `out` keeps the escapes.
    bool string(std::string_view &out)
    {
        if (text_.empty() || text_.front() != '"') {
            return false;
        }
        for (size_t i = 1; i < text_.size(); ++i) {
            if (text_[i] == '\\') {
                ++i;
            } else if (text_[i] == '"') {
                out = text_.substr(1, i - 1);
                text_.remove_prefix(i + 1);
                skip();
                return true;
            }
        }
        return false;
    }

    bool digits()
    {
        size_t count = 0;
        while (count < text_.size() && digit(text_[count])) {
            ++count;
        }
        text_.remove_prefix(count);
        return count != 0;
    }

    bool optional(char ch)
    {
        if (!text_.starts_with(ch)) {
            return false;
        }
        text_.remove_prefix(1);
        return true;
    }

    bool number()
    {
        optional('-');
        if (!digits() || (optional('.') && !digits())) {
            return false;
        }
        if (optional('e') || optional('E')) {
            if (!optional('+')) {
                optional('-');
            }
            if (!digits()) {
                return false;
            }
        }
        skip();
        return true;
    }

    bool value(int depth)
    {
        if (text_.empty() || depth > MAX_DEPTH) {
            return false;
        }
        std::string_view ignored;
        switch (text_.front()) {
            case '"':
                return string(ignored);
            case 't':
                return word("true");
            case 'f':
                return word("false");
            case 'n':
                return word("null");
            case '{':
            case '[': {
                const bool object = text_.front() == '{';
                const char close = object ? '}' : ']';
                take(text_.front());
                if (take(close)) {
                    return true;
                }
                do {
                    if ((object && (!string(ignored) || !take(':'))) || !value(depth + 1)) {
                        return false;
                    }
                } while (take(','));
                return take(close);
            }
            default:
                return number();
        }
    }

    std::string_view text_;
};

}  // namespace

bool Value::operator==(const Value &other) const
{
    if (type != other.type) {
        return false;
    }
    return type == Type::text ? std::strcmp(text, other.text) == 0 : number == other.number;
}

std::span<const Field> all_fields()
{
    return FIELDS;
}

// ---- Replies ----------------------------------------------------------------------------

class Renderer {
public:
    Renderer(const Service &service, std::span<const Field> fields, Out &out)
        : state_(service.state_), fields_(fields), out_(out), sensor_(check_sensor())
    {}

    void operation(std::string_view name)
    {
        if (name == "describe") {
            describe();
        } else if (name == "read") {
            read();
        } else {
            status();
        }
    }

private:
    struct Sensor {
        const char *state;
        const char *problem;  // why it cannot measure, nullptr while it can
        bool recognised;
        bool answers;
    };

    Sensor check_sensor() const
    {
        const uint8_t id = state_.capture.sensor_id;
        // An open or shorted MISO line reads as all zeros or all ones.
        const bool answers = id != 0x00 && id != 0xFF;
        const bool recognised = id == iis3dwb::who_am_i;
        if (state_.capture_state == capture::State::initialising) {
            return {"initialising", "sensorInitialising", recognised, answers};
        }
        if (!answers) {
            return {"notDetected", "sensorNotDetected", false, false};
        }
        if (!recognised) {
            return {"unknown", "sensorUnknown", false, true};
        }
        if (state_.capture_state == capture::State::unavailable) {
            return {"failed", "sensorFailed", true, true};
        }
        return {"ok", nullptr, true, true};
    }

    void sensor()
    {
        out_.open("sensor");
        out_.put("state", sensor_.state);
        out_.put("type", sensor_.recognised ? Value("IIS3DWB") : Value());
        out_.put("id", sensor_.answers ? Value(double(state_.capture.sensor_id)) : Value());
        out_.close();
    }

    void describe()
    {
        const device::Identity &identity = device::identity();
        out_.open("firmware");
        out_.put("version", identity.firmware);
        out_.put("idf", identity.idf);
        out_.put("settingsFormat", double(node_store::settings_format));
        out_.close();
        sensor();
        out_.open("measurement");
        out_.put("available", sensor_.problem == nullptr);
        out_.put("reason", sensor_.problem);
        out_.close();
        out_.open("operations");
        for (const Operation &operation : OPERATIONS) {
            out_.put(operation.name, operation.supported);
        }
        out_.close();
        out_.open("fields");
        for (const Field &field : fields_) {
            describe(field);
        }
        out_.close();
        out_.open("presets");
        for (const presets::Preset &preset : presets::all()) {
            out_.open(preset.name);
            out_.put("summary", preset.summary);
            out_.put("warning", preset.warning);
            out_.close();
        }
        out_.close();
    }

    void describe(const Field &field)
    {
        const bool changeable = field.effect != Effect::fixed;
        const bool blocked = changeable && field.sensor && sensor_.problem != nullptr;
        out_.open(field.key);
        out_.put("type", name(field.kind));
        out_.put("unit", field.unit);
        if (changeable && field.kind == Kind::choice) {
            out_.put("options", field.options);
        } else if (changeable && field.kind != Kind::boolean) {
            out_.put("min", field.min);
            out_.put("max", field.max);
        }
        out_.put("writable", changeable && !blocked);
        if (blocked) {
            out_.put("blocked", sensor_.problem);
        }
        out_.put("transferable", field.transferable);
        out_.put("effect", name(field.effect));
        out_.close();
    }

    // The monitoring profile computes no spectra, whatever the interval says.
    bool suspended(const Field &field) const
    {
        return is(field, SPECTRUM_INTERVAL) && state_.capture.has_session &&
               state_.capture.profile == capture::Profile::monitoring;
    }

    // The value in use, none when the node cannot know it.
    Value active(const Field &field) const
    {
        const bool known = is(field, SPECTRUM_INTERVAL) ? state_.spectrum_known
                           : is(field, SPI_BURST)       ? state_.capture.has_session
                           : is(field, RESAMPLER)       ? false  // not published
                           : is_monitor(field)          ? state_.monitor.window_count != 0
                                                        : true;
        return known && (!field.sensor || sensor_.recognised) ? field.get(state_.active) : Value();
    }

    bool pending(const Field &field) const
    {
        if (field.effect == Effect::fixed || suspended(field)) {
            return false;
        }
        const Value current = active(field);
        return current.type != Value::Type::none && !(current == field.get(state_.set));
    }

    // Found by comparison: with the preset applied last, then with the firmware defaults.
    const char *origin(const Field &field, const presets::Preset *preset) const
    {
        if (field.effect == Effect::fixed) {
            return "fixed";
        }
        Values values{iis3dwb::default_range_g,
                      processing::default_spectrum_interval_s,
                      monitor::default_settings(),
                      iis3dwb::default_clock_hz,
                      true,
                      true,
                      "raw",
                      "usb"};
        const Value value = field.get(state_.set);
        const bool is_default = value == field.get(values);
        if (preset != nullptr &&
            (is(field, "range_g") || is(field, SPECTRUM_INTERVAL) || is_monitor(field))) {
            values.range_g = preset->range_g;
            values.spectrum_interval_s = preset->spectrum_interval_s;
            values.monitor = preset->monitor;
            if (value == field.get(values)) {
                return "preset";
            }
        }
        return is_default ? "default" : "custom";
    }

    void read()
    {
        const node_store::Info store = node_store::info();
        const presets::Preset *applied =
            presets::find(store.preset.data(), std::strlen(store.preset.data()));
        const presets::Preset *matching = nullptr;
        for (const presets::Preset &preset : presets::all()) {
            if (presets::matches(preset, state_.set.range_g, state_.set.spectrum_interval_s,
                                 state_.set.monitor)) {
                matching = &preset;
            }
        }
        // The settings have no revision yet. The members announce that instead of a made-up one.
        out_.put("configRev", Value());
        out_.put("activeRev", Value());
        out_.open("stored");
        out_.put("settings", store.settings_saved);
        out_.put("unsavedChanges", node_store::unsaved_changes());
        out_.put("loadedAtBoot", store.restored);
        out_.put("writes", double(store.settings_writes));
        out_.put("band", store.band_saved);
        out_.put("bandWrites", double(store.band_writes));
        out_.put("errors", double(store.errors));
        out_.close();
        out_.open("preset");
        out_.put("lastApplied", store.preset[0] != '\0' ? Value(store.preset.data()) : Value());
        out_.put("matches", matching != nullptr ? Value(matching->name) : Value());
        out_.close();
        out_.begin_array("pending");
        for (const Field &field : fields_) {
            if (pending(field)) {
                out_.item(field.key);
            }
        }
        out_.end_array();
        out_.open("fields");
        for (const Field &field : fields_) {
            out_.open(field.key);
            if (field.effect != Effect::fixed) {
                out_.put("set", field.get(state_.set));
            }
            out_.put("active", active(field));
            out_.put("origin", origin(field, applied));
            if (suspended(field)) {
                out_.put("suspended", "monitoringProfile");
            }
            out_.close();
        }
        out_.close();
    }

    void status()
    {
        const capture::Snapshot &capture = state_.capture;
        out_.put("uptimeUs", double(device::uptime_us()));
        sensor();
        out_.open("acquisition");
        out_.put("state", name(state_.capture_state));
        out_.put("profile", !capture.has_session                              ? Value()
                            : capture.profile == capture::Profile::monitoring ? Value("monitoring")
                                                                              : Value("full"));
        out_.put("samples", double(capture.samples));
        // Estimated from the sensor's frequency trim.
        out_.put("rateHz", sensor_.recognised ? Value(capture::nominal_rate_hz *
                                                      (1.0 + 0.0015 * capture.frequency_trim))
                                              : Value());
        out_.close();
        // The node has no preview of its own yet: an open data port is the only consumer.
        out_.put("preview", Value());
        out_.open("data");
        out_.put("mode", state_.set.mode);
        out_.put("output", state_.set.output);
        out_.close();
        out_.open("errors");
        out_.put("fifoOverruns", double(capture.fifo_overruns));
        out_.put("spi", double(capture.spi_errors));
        out_.put("tag", double(capture.tag_errors));
        out_.close();
        out_.open("losses");
        out_.put("blocks", double(capture.dropped_blocks));
        out_.put("windows", state_.has_window ? Value(double(state_.window.dropped)) : Value());
        out_.put("eventFrames", double(state_.monitor.dropped_frames));
        out_.close();
        learning();
        out_.put("events", double(state_.monitor.events));
        trigger();
        window();
    }

    void learning()
    {
        const monitor::Status &monitor = state_.monitor;
        const monitor::Settings &settings = state_.set.monitor;
        const bool seen = monitor.window_count != 0;
        out_.open("learning");
        out_.put("phase", seen ? Value(name(monitor.phase)) : Value());
        out_.put("learnedWindows", double(monitor.learned_windows));
        out_.put("learnWindows", double(std::max(settings.learn_s, monitor::min_learned)));
        out_.put("bandSource", monitor.set_size == 0 ? Value()
                               : monitor.restored    ? Value("restored")
                                                     : Value("learned"));
        out_.put("bandWindows", double(monitor.band_basis));
        out_.put("thresholdsHeld", monitor.holding);
        out_.put("rhythm", settings.rhythm_threshold == 0 || !settings.enabled ? "off"
                           : monitor.rhythm.accepted                           ? "armed"
                           : monitor.rhythm.acceptance_rejected                ? "rejected"
                                                                               : "training");
        out_.put("measuredAtUs", seen ? Value(double(monitor.window_done_us)) : Value());
        out_.close();
    }

    void trigger()
    {
        if (!state_.has_trigger) {
            out_.put("trigger", Value());
            return;
        }
        static constexpr const char *FEATURES[] = {"rms", "peak", "kurtosis"};
        static constexpr const char *AXES[] = {"x", "y", "z"};
        const monitor::Event &event = state_.trigger;
        const uint8_t rhythm = event.flags & monitor::flag_rhythm_mask;
        // Rhythm alarms belong to the impact sequence, not to a feature of one axis.
        const bool channel = rhythm == 0 && event.feature < 3 && event.axis < 3;
        out_.open("trigger");
        out_.put("id", double(event.id));
        out_.put("reason", rhythm & monitor::flag_rhythm_missing    ? "rhythmMissing"
                           : rhythm & monitor::flag_rhythm_extra    ? "rhythmExtra"
                           : rhythm & monitor::flag_rhythm_strength ? "rhythmStrength"
                           : event.flags & monitor::flag_drop       ? "below"
                                                                    : "above");
        out_.put("axis", channel ? Value(AXES[event.axis]) : Value());
        out_.put("feature", channel ? Value(FEATURES[event.feature]) : Value());
        out_.put("value", double(event.value));
        out_.put("threshold", channel ? Value(double(event.threshold)) : Value());
        out_.put("active", state_.monitor.active_id == event.id);
        out_.put("measuredAtUs", double(event.timestamp_us));
        out_.close();
    }

    void window()
    {
        if (!state_.has_window) {
            out_.put("window", Value());
            return;
        }
        const auto put = [&](const char *key, float processing::AxisStats::*member) {
            out_.begin_array(key);
            for (const processing::AxisStats &axis : state_.window.axis) {
                out_.item(double(axis.*member));
            }
            out_.end_array();
        };
        out_.open("window");
        out_.put("measuredAtUs", double(state_.window.done_us));
        put("rms", &processing::AxisStats::rms);
        put("peak", &processing::AxisStats::peak);
        put("kurtosis", &processing::AxisStats::kurtosis);
        out_.close();
    }

    const Service::State &state_;
    std::span<const Field> fields_;
    Out &out_;
    Sensor sensor_;
};

void Service::collect()
{
    state_.capture = capture::snapshot();
    state_.capture_state = capture::state();
    const capture::SpiSettings spi = capture::spi_settings();
    state_.set = {capture::requested_range(),
                  processing::requested_spectrum_interval(),
                  monitor::settings(),
                  spi.clock_hz,
                  spi.dma,
                  processing::resampler_dsp(),
                  data_stream::mode_name(),
                  data_stream::output_name()};
    state_.monitor = monitor::status();
    state_.has_trigger = monitor::last_trigger(state_.trigger);
    state_.has_window = processing::latest(state_.window);
    const processing::Config config = processing::active_config();
    state_.spectrum_known = config.number != 0;
    state_.active = state_.set;
    state_.active.range_g = state_.capture.range_g;
    state_.active.spectrum_interval_s = config.spectrum_interval_s;
    state_.active.monitor = state_.monitor.settings;
    state_.active.spi_clock_hz = iis3dwb::clock_hz();
    state_.active.spi_dma = state_.capture.spi_dma;
}

namespace {

// The first members of every JSON reply. An error ends the reply.
void envelope(Out &out, const Request &request, const char *error)
{
    out.open(nullptr);
    out.put("protocol", double(protocol_version));
    if (request.id.empty()) {
        out.put("requestId", Value());
        out.put("op", Value());
    } else {
        out.put_identifier("requestId", request.id);
        out.put_identifier("op", request.operation);
    }
    out.put("ok", error == nullptr);
    if (error != nullptr) {
        out.put("error", error);
    }
    out.put("deviceId", device::identity().id.data());
    out.put("bootId", device::identity().boot_id.data());
}

const char *check(std::string_view json, Request &request)
{
    if (!Parser(json).parse(request)) {
        request = {};
        return "badRequest";
    }
    if (!request.device.empty() && request.device != device::identity().id.data()) {
        return "wrongDevice";
    }
    const Operation *operation = find_operation(request.operation);
    return operation == nullptr   ? "unknownOperation"
           : operation->supported ? nullptr
                                  : "notSupported";
}

}  // namespace

std::string_view Service::request(std::string_view json, std::string_view end,
                                  std::span<const Field> fields)
{
    Request request;
    const char *error = check(json, request);
    Out out(reply_, false);
    envelope(out, request, error);
    if (error == nullptr) {
        collect();
        Renderer(*this, fields, out).operation(request.operation);
    }
    out.close();
    out.append(end);
    if (!out.view().empty()) {
        return out.view();
    }
    Out failure(reply_, false);
    envelope(failure, request, "replyTooLong");
    failure.close();
    failure.append(end);
    return failure.view();
}

std::string_view Service::text(std::string_view operation, std::string_view end,
                               std::span<const Field> fields)
{
    const Operation *found = find_operation(operation);
    if (found == nullptr || !found->supported) {
        return {};
    }
    Out out(reply_, true);
    out.open(nullptr);
    out.put("deviceId", device::identity().id.data());
    out.put("bootId", device::identity().boot_id.data());
    collect();
    Renderer(*this, fields, out).operation(operation);
    out.close();
    out.append(end);
    return out.view();
}

}  // namespace setup
