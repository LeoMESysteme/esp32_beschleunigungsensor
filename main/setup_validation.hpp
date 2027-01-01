#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

#include "monitor.hpp"
#include "presets.hpp"
#include "xyz_capture.hpp"

// The settings of the node and the rules for changing them. The same table describes a setting
// to programs and checks every change, whether it comes from the shell, the data port, a preset,
// a setup request or flash. Nothing here reads or changes the running node: setup_changes.hpp
// does that.
namespace setup {

// Every setting the node reports, with the values it would have from one source.
struct Values {
    uint8_t range_g;
    uint32_t spectrum_interval_s;
    monitor::Settings monitor;
    int spi_clock_hz;
    bool spi_dma;
    bool resampler_dsp;
    const char *mode;
    const char *output;
    bool autonomous_on_boot = false;
};

Values default_values();

struct Value {
    enum class Type : uint8_t { none, boolean, number, text };
    Type type = Type::none;
    double number = 0;
    std::string_view text;

    constexpr Value() = default;
    constexpr Value(bool value) : type(Type::boolean), number(value ? 1 : 0) {}
    constexpr Value(double value) : type(Type::number), number(value) {}
    constexpr Value(const char *value)
        : type(value ? Type::text : Type::none), text(value ? value : std::string_view{})
    {}
    constexpr Value(std::string_view value) : type(Type::text), text(value) {}
    bool operator==(const Value &other) const;
};

enum class Kind : uint8_t { boolean, integer, number, choice };
// When a changed value applies at the earliest, in this order.
enum class Effect : uint8_t { fixed, now, next_window, next_capture };

struct Field {
    const char *key;
    Kind kind;
    const char *unit;  // nullptr for none
    Value min;         // none: no limit
    Value max;
    std::span<const Value> options;
    bool transferable;  // may be copied to another node with a profile
    bool sensor;        // needs a recognised sensor
    Effect effect;      // fixed: the firmware does not let anyone change it
    Value (*get)(const Values &);
    void (*set)(Values &, const Value &);  // takes a checked value, nullptr for fixed
};

std::span<const Field> all_fields();
const Field *find_field(std::string_view key, std::span<const Field> fields = all_fields());

enum class Error : uint8_t {
    none,
    unknown_field,
    duplicate_field,
    read_only,
    wrong_type,
    out_of_range,
    not_allowed,  // not one of the options
    conflict,     // the value does not fit another setting
    blocked,      // the sensor is missing or not usable
    busy,         // not during a capture
};
const char *name(Error error);  // as in the setup protocol

struct Problem {
    Error error = Error::none;
    std::string_view key;          // as requested, also when no such field exists
    const Field *field = nullptr;  // nullptr for an unknown field
    const char *reason = nullptr;  // blocked: the sensor problem, busy: "restoring" at boot or
                                   // what data_stream::connect() reports

    explicit operator bool() const
    {
        return error != Error::none;
    }
};

struct Change {
    std::string_view key;
    Value value;
};

// Checks one value against its field. A valid number is rounded to the precision of the setting,
// a valid option refers to the text in the table.
Error check(const Field &field, Value &value);
// True when every monitor setting is inside its limits.
bool valid(const monitor::Settings &settings);
// GSVmulti text exists only on USB.
bool connection_allowed(std::string_view mode, std::string_view output);

struct Sensor {
    const char *state;
    const char *problem;  // why it cannot measure, nullptr while it can
    bool recognised;
    bool answers;
};
Sensor inspect_sensor(uint8_t id, capture::State state);

// What the node allows at the moment.
struct Conditions {
    const char *sensor_problem;  // nullptr when the sensor can measure
    bool capturing;
};
Conditions conditions(uint8_t sensor_id, capture::State state);

// Builds the complete candidate: the current values, then the preset, then the changes. With a
// problem the candidate must not be used. Returns the first problem.
Problem propose(const Values &current, const presets::Preset *preset,
                std::span<const Change> changes, const Conditions &conditions, Values &candidate,
                std::span<const Field> fields = all_fields());
// The same check, but it goes on after a problem and lists up to problems.size() of them in the
// order of the check. The first one is the problem the function above returns. Returns the count.
size_t propose(const Values &current, const presets::Preset *preset,
               std::span<const Change> changes, const Conditions &conditions, Values &candidate,
               std::span<Problem> problems, std::span<const Field> fields = all_fields());
// After a conflict: whether this option of the problem's field would resolve it.
bool allowed(const Problem &problem, const Values &candidate, const Value &option);
// Replaces every invalid value by its default. False when there was one.
bool repair(Values &values);

// One line for a person, such as
// "error outOfRange monitor.pre_s, use a whole number 0 to 10 s". `scale` and
// `unit` convert the limits for a command that takes another unit than the field.
size_t explain(const Problem &problem, std::span<char> out, double scale = 1,
               const char *unit = nullptr);

}  // namespace setup
