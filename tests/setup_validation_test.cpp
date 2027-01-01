// Host test of the rules for settings. Every path that changes a setting must accept and refuse
// the same values with the same error: shell commands, data port commands, presets, setup
// requests and the settings saved in flash.
#include "setup_validation.hpp"

#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

#include "data_stream.hpp"
#include "iis3dwb.hpp"
#include "node_store.hpp"
#include "processing.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"

using setup::Change;
using setup::Error;
using setup::Value;
using setup::Values;

// ---- Simulated node ---------------------------------------------------------------------

namespace {

struct Node {
    Values values = setup::default_values();
    uint8_t sensor_id = iis3dwb::who_am_i;
    capture::State state = capture::State::idle;
    std::string preset;
    int writes = 0;    // settings written
    int relearns = 0;  // windows learned so far are lost
    int saves = 0;     // revisions handed to node_store for saving
} node;

}  // namespace

namespace capture {
Snapshot snapshot()
{
    Snapshot result{};
    result.sensor_id = node.sensor_id;
    return result;
}
State state()
{
    return node.state;
}
SpiSettings spi_settings()
{
    return {node.values.spi_clock_hz, node.values.spi_dma};
}
uint8_t requested_range()
{
    return node.values.range_g;
}
bool set_range(uint8_t range_g)
{
    ++node.writes;
    node.values.range_g = range_g;
    return true;
}
bool set_spi(int clock_hz, bool dma)
{
    if (session_active(node.state)) {
        return false;
    }
    ++node.writes;
    node.values.spi_clock_hz = clock_hz;
    node.values.spi_dma = dma;
    return true;
}
}  // namespace capture

namespace processing {
uint32_t requested_spectrum_interval()
{
    return node.values.spectrum_interval_s;
}
bool set_spectrum_interval(uint32_t seconds)
{
    ++node.writes;
    node.values.spectrum_interval_s = seconds;
    return true;
}
bool resampler_dsp()
{
    return node.values.resampler_dsp;
}
void set_resampler_dsp(bool dsp)
{
    ++node.writes;
    node.values.resampler_dsp = dsp;
}
}  // namespace processing

namespace monitor {
Settings default_settings()
{
    return presets::find("machine", 7)->monitor;
}
Settings settings()
{
    return node.values.monitor;
}
bool set_settings(const Settings &value)
{
    assert(setup::valid(value));
    ++node.writes;
    node.relearns +=
        value.learn_s != node.values.monitor.learn_s || value.fixed != node.values.monitor.fixed;
    node.values.monitor = value;
    return true;
}
}  // namespace monitor

namespace data_stream {
const char *mode_name()
{
    return node.values.mode;
}
const char *output_name()
{
    return node.values.output;
}
const char *connect(std::string_view, std::string_view)
{
    return "capture";  // connection.apply is tested in setup_apply_test.cpp
}
// As the data stream task: refused during a capture.
const char *control(Command command)
{
    if (node.state == capture::State::recording) {
        return "busy capture active";
    }
    if (command == Command::usb || command == Command::tcp) {
        node.values.output = command == Command::tcp ? "tcp" : "usb";
    } else {
        node.values.mode = command == Command::monitor    ? "monitor"
                           : command == Command::gsvmulti ? "gsvmulti"
                                                          : "raw";
    }
    return "ok";
}
}  // namespace data_stream

namespace node_store {
void set_preset(const char *name)
{
    node.preset = name;
}
void request_save()
{
    ++node.saves;
}
}  // namespace node_store

// ---- The paths --------------------------------------------------------------------------

namespace {

bool same(const Values &a, const Values &b)
{
    for (const setup::Field &field : setup::all_fields()) {
        if (!(field.get(a) == field.get(b))) {
            std::cerr << field.key << " differs\n";
            return false;
        }
    }
    return true;
}

Value get(const char *key)
{
    return setup::find_field(key)->get(node.values);
}

using Parse = bool (*)(std::string_view, Change &);

// A shell command as shell_commands.cpp runs it. The text must parse.
Error shell(Parse parse, const std::string &arguments)
{
    Change wanted;
    if (!parse(arguments, wanted)) {
        std::cerr << "not parsed: " << arguments << '\n';
        assert(false);
    }
    return setup::change({nullptr, {&wanted, 1}}).error;
}

// A line on the data port as data_stream.cpp runs it.
Error data_port(const std::string &line)
{
    Change wanted;
    const auto parsed = setting_commands::data_port(line, wanted);
    assert(parsed == setting_commands::Data::change);
    return setup::change({nullptr, {&wanted, 1}}).error;
}

// A change inside a complete profile: every other transferable setting is valid.
Error profile(const char *key, const Value &value)
{
    std::vector<Change> changes;
    for (const setup::Field &field : setup::all_fields()) {
        if (field.transferable && std::string_view(field.key) != key) {
            changes.push_back({field.key, field.get(setup::default_values())});
        }
    }
    changes.insert(changes.begin() + static_cast<int>(changes.size() / 2), {key, value});
    return setup::change({nullptr, changes}).error;
}

// The settings as they come from flash.
bool flash(const char *key, const Value &value)
{
    Values values = node.values;
    setup::find_field(key)->set(values, value);
    return setup::restore(values);
}

struct Limit {
    const char *key;
    Parse parse;
    const char *command;    // arguments before the value
    double factor;          // value of the setting per unit of the command
    const char *data_port;  // nullptr when the data port cannot set it
    std::vector<double> good;
    std::vector<double> bad;
};

const std::vector<Limit> LIMITS{
    {"range_g", setting_commands::range, "", 1, nullptr, {2, 4, 8, 16}, {0, 1, 3, 17, 32, 258}},
    {"spectrum.interval_s", setting_commands::spectrum, "", 1, nullptr, {0, 3600}, {-1, 3601}},
    {"monitor.learn_s",
     setting_commands::trigger,
     "learn ",
     1,
     "LEARN ",
     {30, 604800},
     {29, 604801, 4294967326}},
    {"monitor.horizon_s",
     setting_commands::trigger,
     "horizon ",
     1,
     "HORIZON ",
     {60, 86400},
     {59, 86401, 4294967356}},
    {"monitor.quantile",
     setting_commands::trigger,
     "quantile ",
     0.01,
     nullptr,
     {0.9, 0.999},
     {0.8999, 0.9991}},
    {"monitor.k", setting_commands::trigger, "k ", 1, "K ", {0.5, 20}, {0.4999, 20.001}},
    // Rule B is off (0) or has a margin of 2 to 8.
    {"monitor.impact_z",
     setting_commands::trigger,
     "impact ",
     1,
     nullptr,
     {0, 2, 4, 8},
     {-0.001, 0.5, 1.999, 8.001}},
    {"monitor.floor_rms",
     setting_commands::trigger,
     "floor rms ",
     1,
     nullptr,
     {0, 1e6},
     {-0.001, 1e39}},
    {"monitor.floor_peak",
     setting_commands::trigger,
     "floor peak ",
     1,
     nullptr,
     {0, 1e6},
     {-0.001, 1e39}},
    {"monitor.floor_kurtosis",
     setting_commands::trigger,
     "floor kurt ",
     1,
     nullptr,
     {0, 1e6},
     {-0.001, 1e39}},
    {"monitor.pre_s", setting_commands::trigger, "pre ", 1, nullptr, {0, 10}, {-1, 11}},
    {"monitor.post_s", setting_commands::trigger, "post ", 1, nullptr, {1, 60}, {0, 61}},
    {"monitor.max_s", setting_commands::trigger, "max ", 1, nullptr, {1, 600}, {0, 601}},
    {"monitor.rhythm_threshold",
     setting_commands::trigger,
     "rhythm ",
     1,
     nullptr,
     {0, 100},
     {-0.001, 100.001}},
    {"sensor.spi_clock_hz",
     setting_commands::spi,
     "clock ",
     1e6,
     nullptr,
     {1e6, 1e7},
     {999999, 10000001}},
};

std::string text(double value)
{
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%.12g", value);
    return buffer;
}

// ---- Tests ------------------------------------------------------------------------------

void every_path_has_the_same_limits()
{
    for (const Limit &limit : LIMITS) {
        const setup::Field &field = *setup::find_field(limit.key);
        const auto run = [&](double value, bool good) {
            const Error expected = good                                ? Error::none
                                   : field.kind == setup::Kind::choice ? Error::not_allowed
                                                                       : Error::out_of_range;
            const auto check = [&](const char *path, auto &&change) {
                node = {};
                const Values before = node.values;
                const Error error = change();
                if (error != expected) {
                    std::cerr << limit.key << " = " << text(value) << " by " << path << '\n';
                    assert(false);
                }
                if (good) {
                    const double set = field.get(node.values).number;
                    assert(std::fabs(set - value) <= 1e-6 * std::fabs(value));
                } else {
                    assert(same(before, node.values) && node.writes == 0 && node.relearns == 0);
                }
            };
            check("shell",
                  [&] { return shell(limit.parse, limit.command + text(value / limit.factor)); });
            check("profile", [&] {
                return field.transferable
                           ? profile(limit.key, value)
                           : setup::change({nullptr, std::array{Change{limit.key, value}}}).error;
            });
            if (limit.data_port != nullptr) {
                check("data port", [&] { return data_port(limit.data_port + text(value)); });
            }
        };
        for (const double value : limit.good) {
            run(value, true);
        }
        for (const double value : limit.bad) {
            run(value, false);
        }
    }
    // The table covers every number and the range.
    size_t numbers = 0;
    for (const setup::Field &field : setup::all_fields()) {
        numbers += field.set != nullptr && field.kind != setup::Kind::boolean &&
                   (field.kind != setup::Kind::choice || std::string_view(field.key) == "range_g");
    }
    assert(numbers == LIMITS.size());
}

void one_bad_setting_stops_the_whole_package()
{
    node = {};
    const Values before = node.values;
    const std::array changes{Change{"range_g", 8.0}, Change{"monitor.learn_s", 7200.0},
                             Change{"monitor.pre_s", 11.0}, Change{"spectrum.interval_s", 10.0}};
    const setup::Problem problem = setup::change({presets::find("rail-bogie", 10), changes});
    assert(problem.error == Error::out_of_range && problem.key == "monitor.pre_s");
    assert(same(before, node.values));
    assert(node.writes == 0 && node.relearns == 0 && node.preset.empty());
}

void the_preset_comes_first_and_changes_on_top()
{
    node = {};
    const presets::Preset &preset = *presets::find("rail-carbody", 12);
    const std::array changes{Change{"monitor.pre_s", 3.0}};
    assert(!setup::change({&preset, changes}));
    assert(node.values.range_g == 8 && node.values.spectrum_interval_s == 10);
    assert(node.values.monitor.k == 4.0f && node.values.monitor.pre_s == 3);
    assert(node.preset == "rail-carbody");
}

void every_built_in_preset_is_valid()
{
    for (const presets::Preset &preset : presets::all()) {
        node = {};
        assert(setup::valid(preset.monitor));
        assert(!setup::change({&preset, {}}));
        assert(presets::matches(preset, node.values.range_g, node.values.spectrum_interval_s,
                                node.values.monitor));
    }
    Values defaults = setup::default_values();
    assert(setup::repair(defaults) && same(defaults, setup::default_values()));
}

void wrong_fields_and_types_are_refused()
{
    const double infinite = std::numeric_limits<double>::infinity();
    const double missing = std::numeric_limits<double>::quiet_NaN();
    const struct {
        std::vector<Change> changes;
        Error error;
        const char *key;
    } cases[] = {
        {{{"monitor.unknown", 1.0}}, Error::unknown_field, "monitor.unknown"},
        {{{"deviceId", "esp-1"}}, Error::unknown_field, "deviceId"},
        {{{"monitor.k", 3.0}, {"monitor.k", 3.0}}, Error::duplicate_field, "monitor.k"},
        {{{"sensor.rate_hz", 1000.0}}, Error::read_only, "sensor.rate_hz"},
        {{{"monitor.k", "3"}}, Error::wrong_type, "monitor.k"},
        {{{"monitor.k", true}}, Error::wrong_type, "monitor.k"},
        {{{"monitor.k", Value()}}, Error::wrong_type, "monitor.k"},
        {{{"monitor.drop", 1.0}}, Error::wrong_type, "monitor.drop"},
        {{{"monitor.pre_s", 2.5}}, Error::wrong_type, "monitor.pre_s"},
        {{{"range_g", "8"}}, Error::wrong_type, "range_g"},
        {{{"monitor.mode", "Fixed"}}, Error::not_allowed, "monitor.mode"},
        {{{"monitor.k", infinite}}, Error::out_of_range, "monitor.k"},
        {{{"monitor.floor_rms", infinite}}, Error::out_of_range, "monitor.floor_rms"},
        {{{"monitor.floor_rms", missing}}, Error::out_of_range, "monitor.floor_rms"},
        {{{"monitor.learn_s", missing}}, Error::out_of_range, "monitor.learn_s"},
        {{{"monitor.learn_s", 1e300}}, Error::out_of_range, "monitor.learn_s"},
    };
    for (const auto &test : cases) {
        node = {};
        const setup::Problem problem = setup::change({nullptr, test.changes});
        if (problem.error != test.error || problem.key != test.key) {
            std::cerr << test.key << ": " << (problem ? setup::name(problem.error) : "ok") << '\n';
            assert(false);
        }
        assert(node.writes == 0);
    }
    // The text commands refuse what they cannot read, before any check.
    Change ignored;
    for (const char *bad : {"", "k", "k x", "k 3 4", "learn 1w", "learn", "floor", "floor x 1",
                            "mode", "mode slow", "drop", "drop maybe", "on now", "wings 3"}) {
        assert(!setting_commands::trigger(bad, ignored));
    }
    assert(!setting_commands::range("", ignored) && !setting_commands::range("8g", ignored));
    assert(!setting_commands::spi("clock", ignored) && !setting_commands::spi("dma 1", ignored));
    assert(!setting_commands::resampler("fast", ignored));
    using setting_commands::Data;
    assert(setting_commands::data_port("START", ignored) == Data::other);
    assert(setting_commands::data_port("MODE", ignored) == Data::invalid);
    assert(setting_commands::data_port("MODE SLOW", ignored) == Data::invalid);
    assert(setting_commands::data_port("LEARN", ignored) == Data::invalid);
    assert(setting_commands::data_port("LEARN 1h", ignored) == Data::invalid);
    // The ERROR frame names the setting also when its value is no number.
    ignored = {};
    assert(setting_commands::data_port("K abc", ignored) == Data::invalid);
    assert(ignored.key == "monitor.k");
}

void commands_convert_units_and_names()
{
    node = {};
    assert(shell(setting_commands::trigger, "learn 1.5h") == Error::none);
    assert(get("monitor.learn_s").number == 5400);
    assert(shell(setting_commands::trigger, "learn 0.1h") == Error::none);
    assert(get("monitor.learn_s").number == 360);
    assert(shell(setting_commands::trigger, "horizon 1d") == Error::none);
    assert(get("monitor.horizon_s").number == 86400);
    assert(shell(setting_commands::trigger, "quantile 99.5") == Error::none);
    assert(node.values.monitor.quantile == 0.995f);
    assert(shell(setting_commands::trigger, "off") == Error::none);
    assert(!node.values.monitor.enabled);
    assert(shell(setting_commands::trigger, "drop off") == Error::none);
    assert(!node.values.monitor.drop);
    assert(shell(setting_commands::trigger, "mode  fixed") == Error::none);
    assert(node.values.monitor.fixed);
    assert(data_port("MODE CONTINUOUS") == Error::none);
    assert(!node.values.monitor.fixed);
    assert(shell(setting_commands::spi, "clock 2.5") == Error::none);
    assert(node.values.spi_clock_hz == 2'500'000);
    assert(shell(setting_commands::spi, "poll") == Error::none);
    assert(!node.values.spi_dma);
    assert(shell(setting_commands::resampler, "plain") == Error::none);
    assert(!node.values.resampler_dsp);
}

void gsvmulti_needs_usb()
{
    node = {};
    Values candidate{};
    const setup::Conditions ready{nullptr, false};
    const auto propose = [&](std::vector<Change> changes) {
        return setup::propose(node.values, nullptr, changes, ready, candidate);
    };
    assert(!propose({{"data.mode", "gsvmulti"}}));
    assert(!propose({{"data.output", "tcp"}}));
    assert(propose({{"data.mode", "gsvmulti"}, {"data.output", "tcp"}}).error == Error::conflict);
    node.values.output = "tcp";
    setup::Problem problem = propose({{"data.mode", "gsvmulti"}});
    assert(problem.error == Error::conflict && problem.key == "data.mode");
    assert(setup::allowed(problem, candidate, "raw"));
    assert(!setup::allowed(problem, candidate, "gsvmulti"));
    assert(!propose({{"data.mode", "gsvmulti"}, {"data.output", "usb"}}));
    node.values.output = "usb";
    node.values.mode = "gsvmulti";
    problem = propose({{"data.output", "tcp"}});
    assert(problem.error == Error::conflict && problem.key == "data.output");

    // The data stream task owns both settings, so this path must not pretend to set them.
    const std::array mode{Change{"data.mode", "raw"}};
    assert(setup::change({nullptr, mode}).error == Error::read_only);
}

void the_sensor_and_a_capture_block_some_settings()
{
    node = {};
    node.sensor_id = 0x6B;
    node.state = capture::State::unavailable;
    setup::Problem problem = setup::change({nullptr, std::array{Change{"range_g", 8.0}}});
    assert(problem.error == Error::blocked && std::string(problem.reason) == "sensorUnknown");
    // A preset would change the range as well. Nothing of it is applied.
    assert(setup::change({presets::find("rail-bogie", 10), {}}).error == Error::blocked);
    assert(node.writes == 0);
    assert(shell(setting_commands::trigger, "k 4") == Error::none);

    node = {};
    node.state = capture::State::recording;
    problem = setup::change({nullptr, std::array{Change{"sensor.spi_burst", "poll"}}});
    assert(problem.error == Error::busy && node.writes == 0);
    // During a capture the change waits as a whole until the capture task takes it.
    assert(shell(setting_commands::range, "8") == Error::none);
    assert(shell(setting_commands::trigger, "k 5") == Error::none);
    assert(node.writes == 0 && setup::set_point().values.range_g == 8);
    assert(setup::waiting() == setup::Effect::next_capture);
    setup::window_boundary();  // the range needs a capture: the window settings wait as well
    assert(node.writes == 0);
    {
        const auto start = setup::start_capture();
        assert(node.values.range_g == 8 && node.values.monitor.k == 5.0f && node.writes == 2);
    }
    assert(setup::waiting() == setup::Effect::fixed);
}

void a_change_to_the_same_value_writes_nothing()
{
    node = {};
    assert(shell(setting_commands::trigger, "k 3") == Error::none);
    assert(shell(setting_commands::range, "2") == Error::none);
    assert(node.writes == 0);
}

void proposing_changes_nothing()
{
    node = {};
    const Values before = node.values;
    Values candidate{};
    const std::array changes{Change{"range_g", 16.0}, Change{"monitor.learn_s", 60.0}};
    for (int i = 0; i < 100; ++i) {
        assert(!setup::propose(setup::requested(), presets::find("rail-bogie", 10), changes,
                               {nullptr, false}, candidate));
    }
    assert(candidate.range_g == 16 && candidate.monitor.learn_s == 60);
    assert(same(before, node.values) && node.writes == 0 && node.relearns == 0);
}

void saved_settings_follow_the_same_rules()
{
    for (const Limit &limit : LIMITS) {
        const setup::Field &field = *setup::find_field(limit.key);
        for (const double value : limit.good) {
            node = {};
            assert(flash(limit.key, value));
            assert(std::fabs(field.get(node.values).number - value) <= 1e-6 * std::fabs(value));
        }
    }
    // Damaged values fall back to the default, the others stay. No sensor is needed.
    node = {};
    node.state = capture::State::unavailable;
    node.sensor_id = 0;
    Values saved = setup::default_values();
    saved.range_g = 3;
    saved.spi_clock_hz = -5;
    saved.spectrum_interval_s = 4'000'000'000;
    saved.monitor.k = std::numeric_limits<float>::quiet_NaN();
    saved.monitor.floor[0] = std::numeric_limits<float>::infinity();
    saved.monitor.learn_s = 7200;
    saved.mode = "";
    assert(!setup::restore(saved));
    Values expected = setup::default_values();
    expected.monitor.learn_s = 7200;
    assert(same(expected, node.values) && same(expected, saved));

    saved = setup::default_values();
    saved.mode = "gsvmulti";
    saved.output = "tcp";
    assert(!setup::restore(saved));
    assert(std::string(saved.mode) == "gsvmulti" && std::string(saved.output) == "usb");
}

void profiles_leave_out_what_belongs_to_one_node()
{
    for (const setup::Field &field : setup::all_fields()) {
        const std::string_view key(field.key);
        const bool local = key.starts_with("data.") || key.starts_with("sensor.") ||
                           key == "processing.resampler" || key == "acquisition.autostart" ||
                           field.set == nullptr;
        assert(field.transferable == !local);
        assert((field.set == nullptr) == (field.effect == setup::Effect::fixed));
    }
}

void refusals_explain_themselves()
{
    node = {};
    const auto explain = [](const Change &change, double scale = 1, const char *unit = nullptr) {
        char text[160];
        const setup::Problem problem = setup::change({nullptr, {&change, 1}});
        const size_t size = setup::explain(problem, text, scale, unit);
        return std::string(text, size);
    };
    const auto expect = [](const std::string &text, const char *expected) {
        if (text != expected) {
            std::cerr << text << "\nexpected " << expected << '\n';
            assert(false);
        }
    };
    expect(explain({"monitor.pre_s", 11.0}),
           "error outOfRange monitor.pre_s, use a whole number 0 to 10 s");
    expect(explain({"monitor.quantile", 1.0}, 100, "%"),
           "error outOfRange monitor.quantile, use 90 to 99.9 %");
    expect(explain({"sensor.spi_clock_hz", 2e7}, 1e-6, "MHz"),
           "error outOfRange sensor.spi_clock_hz, use 1 to 10 MHz");
    expect(explain({"range_g", 3.0}), "error notAllowed range_g, use 2, 4, 8 or 16 g");
    expect(explain({"monitor.floor_rms", -1.0}),
           "error outOfRange monitor.floor_rms, use at least 0 m/s2");
    expect(explain({"monitor.drop", 1.0}), "error wrongType monitor.drop, use true or false");
    expect(explain({"x", 1.0}), "error unknownField x");
    node.state = capture::State::recording;
    expect(explain({"sensor.spi_burst", "poll"}), "busy sensor.spi_burst, stop the capture first");
    // A buffer that is too small is never overrun.
    char tiny[12];
    const Change bad{"monitor.pre_s", 11.0};
    assert(setup::explain(setup::change({nullptr, {&bad, 1}}), tiny) == sizeof(tiny) - 1);
    // ERROR frames of the data port stay within 64 bytes.
    for (const setup::Field &field : setup::all_fields()) {
        assert(std::string("error setting out of range: ").size() +
                   std::string(setup::name(Error::out_of_range)).size() + 1 +
                   std::string(field.key).size() <=
               64);
    }
}

std::string explained(const setup::Problem &problem)
{
    char text[160];
    return {text, setup::explain(problem, text)};
}

// Until node_store has restored the saved settings, nothing changes and nothing is saved.
void nothing_changes_before_the_restore()
{
    node = {};
    assert(!setup::ready() && setup::revision() == 0);
    setup::Problem problem = setup::change({nullptr, std::array{Change{"range_g", 8.0}}});
    assert(problem.error == Error::busy && problem.reason != nullptr);
    assert(explained(problem) ==
           "busy range_g, the node is restoring its saved settings, try again");
    problem = setup::change({presets::find("rail-bogie", 10), {}});
    assert(problem.error == Error::busy && problem.key == "preset");
    assert(explained(problem).starts_with("busy preset,"));
    assert(
        std::string(setup::change_connection(data_stream::Command::monitor)).starts_with("busy"));
    assert(node.writes == 0 && node.saves == 0 && std::string(node.values.mode) == "raw");

    // The saved revision 4 had a value that is refused now: the corrected values are the next
    // revision, saved once.
    Values saved = node.values;
    saved.monitor.k = std::numeric_limits<float>::quiet_NaN();
    Values running = saved;
    assert(!setup::restore(running));
    setup::finish_restore(4, "", saved);
    assert(setup::ready() && setup::revision() == 5 && node.saves == 1);
    // A clean restore is no new revision.
    setup::finish_restore(5, "", setup::requested());
    assert(setup::revision() == 5 && node.saves == 1);
    const setup::SetPoint point = setup::set_point();
    assert(point.revision == 5 && point.preset[0] == '\0' && same(point.values, node.values));
}

// Every change that alters a value is one revision and one save, whatever its path. Equal values
// and refused changes are none.
void every_change_is_one_revision()
{
    node = {};
    const uint32_t start = setup::revision();
    const auto changes = [&] { return setup::revision() - start; };
    assert(shell(setting_commands::trigger, "k 4") == Error::none);
    assert(changes() == 1 && node.saves == 1);
    assert(shell(setting_commands::trigger, "k 4") == Error::none);
    assert(changes() == 1 && node.saves == 1);
    assert(data_port("LEARN 60") == Error::none && changes() == 2 && node.saves == 2);
    assert(data_port("LEARN 60") == Error::none && changes() == 2 && node.saves == 2);

    // A package is one revision, a refused one none.
    const std::array package{Change{"monitor.k", 5.0}, Change{"monitor.pre_s", 3.0}};
    assert(!setup::change({nullptr, package}) && changes() == 3 && node.saves == 3);
    const std::array refused{Change{"monitor.k", 6.0}, Change{"monitor.pre_s", 11.0}};
    assert(setup::change({nullptr, refused}).error == Error::out_of_range);
    assert(changes() == 3 && node.saves == 3);

    // A preset is one revision. Applying it again with equal values is none.
    assert(!setup::change({presets::find("rail-bogie", 10), {}}) && changes() == 4);
    assert(node.preset == "rail-bogie");
    assert(!setup::change({presets::find("rail-bogie", 10), {}}) && changes() == 4);
    // The name of the preset applied last is saved as well: another name is a change.
    node = {};
    const uint32_t before = setup::revision();
    assert(!setup::change({presets::find("machine", 7), {}}));
    assert(setup::revision() == before + 1 && node.writes == 0 && node.preset == "machine");
    assert(std::string(setup::set_point().preset.data()) == "machine");

    // data.mode and data.output through the data stream task.
    assert(std::string(setup::change_connection(data_stream::Command::monitor)) == "ok");
    assert(setup::revision() == before + 2 && node.saves == 2);
    assert(std::string(setup::change_connection(data_stream::Command::monitor)) == "ok");
    assert(setup::revision() == before + 2 && node.saves == 2);
    node.state = capture::State::recording;
    assert(std::string(setup::change_connection(data_stream::Command::raw)).starts_with("busy"));
    assert(setup::revision() == before + 2 && node.saves == 2);
}

}  // namespace

int main()
{
    nothing_changes_before_the_restore();
    every_change_is_one_revision();
    every_path_has_the_same_limits();
    one_bad_setting_stops_the_whole_package();
    the_preset_comes_first_and_changes_on_top();
    every_built_in_preset_is_valid();
    wrong_fields_and_types_are_refused();
    commands_convert_units_and_names();
    gsvmulti_needs_usb();
    the_sensor_and_a_capture_block_some_settings();
    a_change_to_the_same_value_writes_nothing();
    proposing_changes_nothing();
    saved_settings_follow_the_same_rules();
    profiles_leave_out_what_belongs_to_one_node();
    refusals_explain_themselves();
    return 0;
}
