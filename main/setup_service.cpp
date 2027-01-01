#include "setup_service.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "data_stream.hpp"
#include "device_identity.hpp"
#include "iis3dwb.hpp"
#include "node_store.hpp"
#include "presets.hpp"
#include "settings_slots.hpp"
#include "setup_changes.hpp"

namespace setup {
namespace {

constexpr char SPECTRUM_INTERVAL[] = "spectrum.interval_s";
constexpr char SPI_BURST[] = "sensor.spi_burst";
constexpr char RESAMPLER[] = "processing.resampler";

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
    {"describe", true},         {"read", true},         {"status", true},
    {"validate", true},         {"apply", true},        {"connection.apply", true},
    {"preview.start", true},    {"preview.stop", true}, {"acquisition.start", true},
    {"acquisition.stop", true},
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

    // An object as an item of an array, JSON only. close() ends it.
    void open_item(bool first)
    {
        raw(first ? "{" : ",{");
        first_[++depth_] = true;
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
            if (!string(key) || !take(':') || !read_member(key, request)) {
                return false;
            }
        } while (take(','));
        return take('}') && text_.empty() && !request.operation.empty() && !request.id.empty();
    }

private:
    static constexpr int MAX_DEPTH = 4;
    static constexpr size_t MAX_IDENTIFIER = 32;

    bool read_member(std::string_view key, Request &request)
    {
        if (key == "changes") {
            return !request.has_changes && read_changes(request);
        }
        if (key == "baseRev") {
            return !request.has_base_revision && read_base_revision(request);
        }
        std::string_view *member = key == "op"          ? &request.operation
                                   : key == "requestId" ? &request.id
                                   : key == "deviceId"  ? &request.device
                                   : key == "preset"    ? &request.preset
                                   : key == "profile"   ? &request.profile
                                   : key == "previewId" ? &request.preview
                                                        : nullptr;
        if (member == nullptr) {
            return value(0);
        }
        return member->empty() && string(*member) && identifier(*member);
    }

    // A whole number or null. `apply` needs a number.
    bool read_base_revision(Request &request)
    {
        request.has_base_revision = true;
        Value revision;
        if (!scalar(revision)) {
            return false;
        }
        if (revision.type == Value::Type::none) {
            return true;
        }
        request.base_revision = revision.number;
        return revision.type == Value::Type::number && revision.number >= 0 &&
               revision.number == std::floor(revision.number);
    }

    bool read_changes(Request &request)
    {
        request.has_changes = true;
        if (!take('{')) {
            return false;
        }
        if (take('}')) {
            return true;
        }
        do {
            Change change;
            if (request.change_count == request.changes.size() || !string(change.key) ||
                !identifier(change.key) || !take(':') || !scalar(change.value)) {
                return false;
            }
            request.changes[request.change_count++] = change;
        } while (take(','));
        return take('}');
    }

    // Reads a value. null, arrays and objects give Type::none, which no setting accepts.
    bool scalar(Value &out)
    {
        if (text_.empty()) {
            return false;
        }
        const char first = text_.front();
        const std::string_view start = text_;
        std::string_view text;
        if (first == '"') {
            if (!string(text)) {
                return false;
            }
            out = text;
            return true;
        }
        if (!value(1)) {
            return false;
        }
        if (first == 't' || first == 'f') {
            out = first == 't';
        } else if (first == '-' || digit(first)) {
            char buffer[40];
            size_t length = start.size() - text_.size();
            while (start[length - 1] == ' ' || start[length - 1] == '\t' ||
                   start[length - 1] == '\r' || start[length - 1] == '\n') {
                --length;
            }
            if (length >= sizeof(buffer)) {
                return false;
            }
            start.copy(buffer, length);
            buffer[length] = '\0';
            out = std::strtod(buffer, nullptr);
        }
        return true;
    }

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

    // JSON white space. A shell line has no line ends, a frame may.
    void skip()
    {
        while (!text_.empty() && (text_.front() == ' ' || text_.front() == '\t' ||
                                  text_.front() == '\r' || text_.front() == '\n')) {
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

// ---- Replies ----------------------------------------------------------------------------

class Renderer {
public:
    Renderer(const Service &service, std::span<const Field> fields, Out &out)
        : state_(service.state_),
          fields_(fields),
          out_(out),
          sensor_(inspect_sensor(state_.capture.sensor_id, state_.capture_state))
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

    // After a request that would be accepted.
    void validated(const Values &candidate)
    {
        out_.put("configRev", double(state_.revision));
        out_.begin_array("changed");
        for (const Field &field : fields_) {
            if (!(field.get(candidate) == field.get(state_.set))) {
                out_.item(field.key);
            }
        }
        out_.end_array();
        const Effect effect = change_effect(state_.set, requested(), candidate);
        out_.put("effect", effect == Effect::fixed ? Value() : Value(name(effect)));

        const monitor::Settings &from = state_.set.monitor;
        const monitor::Settings &to = candidate.monitor;
        const bool learning =
            from.learn_s != to.learn_s || from.fixed != to.fixed || from.impact_z != to.impact_z;
        const bool rhythm = from.rhythm_threshold > 0 &&
                            (learning || from.rhythm_threshold != to.rhythm_threshold ||
                             from.enabled != to.enabled);
        out_.begin_array("invalidates");
        if (learning || state_.set.range_g != candidate.range_g) {
            out_.item("baseline");
        }
        if (rhythm) {
            out_.item("rhythm");
        }
        out_.end_array();
    }

    // After a request that is refused because of its settings: the first problem, then all.
    void refused(std::span<const Problem> problems, const Values &candidate)
    {
        put_problem(problems.front(), candidate);
        out_.begin_array("problems");
        for (size_t i = 0; i < problems.size(); ++i) {
            out_.open_item(i == 0);
            out_.put_identifier("field", problems[i].key);
            out_.put("error", name(problems[i].error));
            out_.put("reason", problems[i].reason);
            put_allowed(problems[i], candidate);
            out_.close();
        }
        out_.end_array();
    }

    // After an apply request that was taken.
    void applied(const ApplyResult &result)
    {
        out_.put("configRev", double(result.revision));
        out_.put("activeRev", active_revision() ? Value(double(state_.revision)) : Value());
        // After a restart the node knows the request only from flash: it reports what still
        // waits.
        const Effect effect = result.effect_known ? result.effect : waiting();
        out_.put("effect", effect == Effect::fixed ? Value() : Value(name(effect)));
    }

    // After staleRevision and notSaved.
    void revision(uint32_t revision, const char *reason)
    {
        out_.put("configRev", double(revision));
        if (reason != nullptr) {
            out_.put("reason", reason);
        }
    }

    // After preview.start and preview.stop that were taken. `token` claims the preview on the
    // data port; only the reply to preview.start has one, status never shows it.
    void previewed(const char *token)
    {
        preview(token);
        capture_owner();
    }

    // After every taken preview or acquisition request: who has the capture now.
    void capture_owner()
    {
        out_.open("acquisition");
        out_.put("owner", acquisition::name(state_.acquisition.owner));
        out_.put("epoch", double(state_.acquisition.epoch));
        out_.close();
    }

    // After a refused preview or acquisition request: who holds what it needs and what is allowed
    // now.
    void capture_refused(const acquisition::Reply &reply)
    {
        if (reply.result == acquisition::Result::unavailable) {
            out_.put("reason", reply.reason);
            return;
        }
        out_.put("owner", acquisition::name(reply.owner));
        out_.put("next", reply.next);
        if (reply.profile) {
            out_.put("profile", acquisition::name(*reply.profile));
        }
        if (reply.reason != nullptr) {
            out_.put("reason", reply.reason);  // queueFull
        }
    }

private:
    void put_problem(const Problem &problem, const Values &candidate)
    {
        out_.put_identifier("field", problem.key);
        out_.put("reason", problem.reason);
        put_allowed(problem, candidate);
    }

    void put_allowed(const Problem &problem, const Values &candidate)
    {
        const Field *field = problem.field;
        if (problem.error == Error::not_allowed && field == nullptr) {
            out_.open("allowed");
            out_.put("type", name(Kind::choice));
            out_.put("unit", Value());
            out_.begin_array("options");
            for (const presets::Preset &preset : presets::all()) {
                out_.item(preset.name);
            }
            out_.end_array();
            out_.close();
            return;
        }
        if (problem.error != Error::wrong_type && problem.error != Error::out_of_range &&
            problem.error != Error::not_allowed && problem.error != Error::conflict) {
            out_.put("allowed", Value());
            return;
        }
        out_.open("allowed");
        out_.put("type", name(field->kind));
        out_.put("unit", field->unit);
        if (field->kind == Kind::choice) {
            out_.begin_array("options");
            for (const Value &option : field->options) {
                if (allowed(problem, candidate, option)) {
                    out_.item(option);
                }
            }
            out_.end_array();
        } else if (field->kind != Kind::boolean) {
            out_.put("min", field->min);
            out_.put("max", field->max);
        }
        out_.close();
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
            // Every setting the preset sets, with its value.
            const Values values = with(preset, default_values());
            out_.open("values");
            for (const Field &field : fields_) {
                if (field.effect != Effect::fixed && set_by_preset(field)) {
                    out_.put(field.key, field.get(values));
                }
            }
            out_.close();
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
        // A capture start that could not set the sensor up leaves its values unknown.
        const bool sensor_set = field.effect != Effect::next_capture || configured();
        const bool known = is(field, SPECTRUM_INTERVAL) ? state_.spectrum_known
                           : is(field, SPI_BURST)       ? state_.capture.has_session && sensor_set
                           : is(field, RESAMPLER)       ? false  // not published
                           : is_monitor(field)          ? state_.monitor.window_count != 0
                                                        : sensor_set;
        return known && (!field.sensor || sensor_.recognised) ? field.get(state_.active) : Value();
    }

    bool configured() const
    {
        return !state_.capture.has_session || state_.capture.configured;
    }

    bool pending(const Field &field) const
    {
        if (field.effect == Effect::fixed || suspended(field)) {
            return false;
        }
        const Value current = active(field);
        return current.type != Value::Type::none && !(current == field.get(state_.set));
    }

    // configRev is in use when every value of it that the node can know is active. The resampler
    // in use is not published, and a suspended interval waits for a full-rate capture.
    bool active_revision() const
    {
        for (const Field &field : fields_) {
            if (field.effect == Effect::fixed || is(field, RESAMPLER) || suspended(field)) {
                continue;
            }
            const Value current = active(field);
            if (current.type == Value::Type::none || !(current == field.get(state_.set))) {
                return false;
            }
        }
        return true;
    }

    static bool set_by_preset(const Field &field)
    {
        return is(field, "range_g") || is(field, SPECTRUM_INTERVAL) || is_monitor(field);
    }

    static Values with(const presets::Preset &preset, Values values)
    {
        values.range_g = preset.range_g;
        values.spectrum_interval_s = preset.spectrum_interval_s;
        values.monitor = preset.monitor;
        return values;
    }

    // Found by comparison: with the preset applied last, then with the firmware defaults.
    const char *origin(const Field &field, const presets::Preset *preset) const
    {
        if (field.effect == Effect::fixed) {
            return "fixed";
        }
        const Values defaults = default_values();
        const Value value = field.get(state_.set);
        if (preset != nullptr && set_by_preset(field) &&
            value == field.get(with(*preset, defaults))) {
            return "preset";
        }
        return value == field.get(defaults) ? "default" : "custom";
    }

    // The latest boundary the set values still wait for, fixed when none.
    Effect waiting() const
    {
        Effect effect = state_.staged;
        for (const Field &field : fields_) {
            if (pending(field)) {
                effect = std::max(effect, field.effect);
            }
        }
        return effect;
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
        out_.put("configRev", double(state_.revision));
        out_.put("activeRev", active_revision() ? Value(double(state_.revision)) : Value());
        out_.open("stored");
        out_.put("settings", store.settings_saved);
        out_.put("unsavedChanges", node_store::unsaved_changes());
        out_.put("loadedAtBoot", store.restored);
        out_.put("writes", double(store.settings_writes));
        out_.put("band", store.band_saved);
        out_.put("bandWrites", double(store.band_writes));
        out_.put("errors", double(store.errors));
        out_.put("savedRev", store.settings_saved ? Value(double(store.saved_revision)) : Value());
        out_.put("boot", store.boot);
        out_.put("problem", store.problem);
        out_.put("bandProblem", store.band_problem);
        out_.put("legacyChanged", store.legacy_changed);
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
        const Effect waits = waiting();
        out_.open("activation");
        out_.put("waiting", waits == Effect::fixed ? Value() : Value(name(waits)));
        // The last capture start could not set the sensor up: its values are not in use.
        out_.put("problem", configured() ? Value() : Value("sensorSetup"));
        out_.close();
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
        out_.put("owner", acquisition::name(state_.acquisition.owner));
        out_.put("epoch", double(state_.acquisition.epoch));
        out_.put("samples", double(capture.samples));
        // Estimated from the sensor's frequency trim.
        out_.put("rateHz", sensor_.recognised ? Value(capture::nominal_rate_hz *
                                                      (1.0 + 0.0015 * capture.frequency_trim))
                                              : Value());
        // Since boot: the counters below belong to one capture and begin anew with a restart.
        out_.put("errorStops", double(state_.acquisition.errors));
        out_.put("lastError", state_.acquisition.last_error);
        out_.put("restarting", state_.acquisition.restarting);
        out_.close();
        preview();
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
        out_.put("preview", double(state_.acquisition.preview_losses));
        out_.put("previewStalls", double(state_.acquisition.previews_stalled));
        out_.close();
        learning();
        out_.put("events", double(state_.monitor.events));
        trigger();
        window();
    }

    // The preview of the setup, null without one.
    void preview(const char *token = "")
    {
        const acquisition::Snapshot &acquisition = state_.acquisition;
        if (acquisition.preview == acquisition::Phase::none) {
            out_.put("preview", Value());
            return;
        }
        out_.open("preview");
        out_.put("state", acquisition::name(acquisition.preview));
        out_.put("profile", acquisition::name(acquisition.preview_profile));
        out_.put("capture", acquisition.preview_shared ? "shared" : "own");
        if (*token != '\0') {
            out_.put("token", token);
        }
        out_.close();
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
                           : event.flags & monitor::flag_sustained  ? "sustained"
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
    const SetPoint point = set_point();
    state_.set = point.values;
    state_.revision = point.revision;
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
    state_.staged = waiting();
    state_.acquisition = data_stream::acquisition_state();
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
    request.clear();
    const bool read = Parser(json).parse(request);
    const bool empty = request.preset.empty() && !request.has_changes;
    const bool connecting = request.operation == "connection.apply";
    const bool applying = request.operation == "apply" || connecting;
    const bool changing = request.operation == "validate" || applying;
    const bool capturing = request.operation.starts_with("acquisition.");
    // apply names the node and the revision it was prepared for. The acquisition requests change
    // what a node does without a client, so they name it as well.
    // preview.stop names the preview it ends. A profile is full or monitoring.
    const bool incomplete =
        (applying && (request.device.empty() || request.base_revision < 0 ||
                      request.base_revision > UINT32_MAX)) ||
        (connecting && !request.preset.empty()) ||  // a preset holds no connection setting
        (capturing && request.device.empty()) ||
        (request.operation == "preview.stop" && request.preview.empty()) ||
        (!request.profile.empty() && request.profile != "full" && request.profile != "monitoring");
    if (!read || (changing && empty) || incomplete) {
        request.clear();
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

// The content of an apply request: baseRev, preset and changes, as they were read. A repeated
// request has the same checksum. Numbers count by value, so 8 and 8.0 are the same content.
uint32_t content_checksum(const Request &request)
{
    uint32_t crc = 0;
    const auto add = [&](std::string_view part) {
        crc = settings_slots::crc32({reinterpret_cast<const uint8_t *>(part.data()), part.size()},
                                    crc);
    };
    char number[40];
    std::snprintf(number, sizeof(number), "%.0f\n", request.base_revision);
    add(number);
    add(request.preset);
    add("\n");
    for (size_t i = 0; i < request.change_count; ++i) {
        const Change &change = request.changes[i];
        add(change.key);
        add("=");
        switch (change.value.type) {
            case Value::Type::none:
                add("null");
                break;
            case Value::Type::boolean:
                add(change.value.number != 0 ? "true" : "false");
                break;
            case Value::Type::number:
                std::snprintf(number, sizeof(number), "%.17g", change.value.number);
                add(number);
                break;
            case Value::Type::text:
                add("\"");
                add(change.value.text);
                add("\"");
                break;
        }
        add("\n");
    }
    return crc;
}

}  // namespace

// Checks the change against the collected state and lists every problem. The node stays as it
// is.
size_t Service::validate(std::span<const Field> fields)
{
    size_t count = 0;
    const presets::Preset *preset = nullptr;
    if (!request_.preset.empty()) {
        preset = presets::find(request_.preset.data(), request_.preset.size());
        if (preset == nullptr) {
            problems_[count++] = {Error::not_allowed, "preset"};
        }
    }
    return count + propose(state_.set, preset, {request_.changes.data(), request_.change_count},
                           conditions(state_.capture.sensor_id, state_.capture_state), candidate_,
                           std::span(problems_).subspan(count), fields);
}

// Hands an apply request to setup_changes and waits until its revision is saved. Returns the
// error of the reply, nullptr when it was taken.
const char *Service::apply()
{
    using Status = ApplyResult::Status;
    size_t count = 0;
    const presets::Preset *preset = nullptr;
    if (!request_.preset.empty()) {
        preset = presets::find(request_.preset.data(), request_.preset.size());
        if (preset == nullptr) {
            problems_[count++] = {Error::not_allowed, "preset"};
        }
    }
    const ApplyRequest request{request_.id,
                               content_checksum(request_),
                               static_cast<uint32_t>(request_.base_revision),
                               {preset, {request_.changes.data(), request_.change_count}}};
    if (count != 0) {
        // The rest of the request is checked as well, so the reply lists every problem.
        collect();
        count += propose(state_.set, nullptr, request.proposal.changes,
                         conditions(state_.capture.sensor_id, state_.capture_state), candidate_,
                         std::span(problems_).subspan(count));
        applied_ = {Status::refused, state_.revision, Effect::fixed, true, 0};
    } else {
        applied_ = request_.operation == "apply"
                       ? setup::apply(request, problems_, candidate_)
                       : setup::apply_connection(request, problems_, candidate_);
        count = applied_.problem_count;
    }
    problem_count_ = count;
    switch (applied_.status) {
        case Status::applied:
        case Status::repeated:
            save_problem_ = node_store::wait_saved(applied_.revision);
            return save_problem_ != nullptr ? "notSaved" : nullptr;
        case Status::stale:
            return "staleRevision";
        case Status::reused:
            return "requestIdReused";
        case Status::refused:
            break;
    }
    return name(problems_[0].error);
}

// preview.start and preview.stop run in the data stream task, which owns capture and data port.
const char *Service::preview()
{
    const bool start = request_.operation == "preview.start";
    std::optional<capture::Profile> wish;
    if (!request_.profile.empty()) {
        wish = request_.profile == "full" ? capture::Profile::full : capture::Profile::monitoring;
    }
    capture_reply_ =
        start ? data_stream::preview(data_stream::Command::preview_start, request_.id, wish)
              : data_stream::preview(data_stream::Command::preview_stop, request_.preview);
    return acquisition::name(capture_reply_.result);
}

// The autonomous capture, as "acquisition start" and "acquisition stop" of the shell.
const char *Service::autonomous()
{
    const bool start = request_.operation == "acquisition.start";
    capture_reply_ = data_stream::autonomous(start);
    if (!start && capture_reply_.result == acquisition::Result::ok) {
        data_stream::autonomous_ended();  // the reply names the owner after the stop
    }
    return acquisition::name(capture_reply_.result);
}

std::string_view Service::request(std::string_view json, std::string_view end,
                                  std::span<const Field> fields)
{
    const char *error = check(json, request_);
    problem_count_ = 0;
    save_problem_ = nullptr;
    const bool validating = error == nullptr && request_.operation == "validate";
    const bool applying = error == nullptr && (request_.operation == "apply" ||
                                               request_.operation == "connection.apply");
    const bool previewing = error == nullptr && request_.operation.starts_with("preview.");
    const bool capturing = error == nullptr && request_.operation.starts_with("acquisition.");
    if (applying) {
        error = apply();
    }
    if (previewing) {
        error = preview();
    }
    if (capturing) {
        error = autonomous();
    }
    if (error == nullptr || applying) {
        collect();  // after a request that changed something: the state it left
    }
    if (validating) {
        problem_count_ = validate(fields);
        error = problem_count_ != 0 ? name(problems_[0].error) : nullptr;
    }
    Out out(reply_, false);
    envelope(out, request_, error);
    Renderer renderer(*this, fields, out);
    if (problem_count_ != 0) {
        renderer.refused({problems_.data(), problem_count_}, candidate_);
    } else if (validating) {
        renderer.validated(candidate_);
    } else if (applying && error == nullptr) {
        renderer.applied(applied_);
    } else if (applying && applied_.status == ApplyResult::Status::stale) {
        renderer.revision(state_.revision, nullptr);
    } else if (applying && save_problem_ != nullptr) {
        renderer.revision(applied_.revision, save_problem_);
    } else if ((previewing || capturing) && error != nullptr) {
        renderer.capture_refused(capture_reply_);
    } else if (capturing) {
        renderer.capture_owner();
    } else if (previewing) {
        renderer.previewed(capture_reply_.token.data());
    } else if (error == nullptr) {
        renderer.operation(request_.operation);
    }
    out.close();
    out.append(end);
    if (!out.view().empty()) {
        return out.view();
    }
    Out failure(reply_, false);
    envelope(failure, request_, "replyTooLong");
    failure.close();
    failure.append(end);
    return failure.view();
}

std::string_view Service::refusal(const char *error, std::string_view end)
{
    request_.clear();
    Out out(reply_, false);
    envelope(out, request_, error);
    out.close();
    out.append(end);
    return out.view();
}

std::string_view Service::text(std::string_view operation, std::string_view end,
                               std::span<const Field> fields)
{
    // Only the reading operations have a text form.
    if (operation != "describe" && operation != "read" && operation != "status") {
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
