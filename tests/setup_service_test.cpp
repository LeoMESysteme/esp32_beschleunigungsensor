// Host test of the setup service with a simulated sensor, monitor and settings store.
//
//   setup_service_test <fixture>            compare the replies with the protocol examples
//   setup_service_test <fixture> --update   write the examples again after a wanted change
//   setup_service_test <fixture> --text     show the text form of the shell
#include "setup_service.hpp"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

#include "data_stream.hpp"
#include "device_identity.hpp"
#include "iis3dwb.hpp"
#include "node_store.hpp"
#include "presets.hpp"
#include "setup_changes.hpp"

// ---- Simulated node ---------------------------------------------------------------------

namespace {

struct Node {
    device::Identity identity{{"esp-0123456789ab"}, {"0a1b2c3d"}, "v0.1-test", "v6.0.2"};
    uint64_t uptime_us = 100'000'000;
    capture::Snapshot capture{};
    capture::State state = capture::State::idle;
    uint8_t range_g = 2;
    capture::SpiSettings spi{5'000'000, true};
    int sensor_clock_hz = 5'000'000;
    uint32_t spectrum_s = 1;
    processing::Config spectrum{};
    bool dsp = true;
    monitor::Settings settings = monitor::default_settings();
    monitor::Status status{};
    monitor::Event trigger{};
    bool has_window = false;
    processing::WindowStats window{};
    node_store::Info store{};
    bool unsaved = false;
    const char *mode = "raw";
    const char *output = "usb";
    uint32_t revision = 0;  // configRev, see use()
} node;

int mutations;  // calls that would start a capture, change the node or write flash

// A node after its first start: sensor found, no capture yet, nothing saved.
Node fresh()
{
    Node result;
    result.capture.sensor_id = 0x7B;
    result.capture.range_g = 2;
    result.store.boot = "none";
    return result;
}

// A node that monitors with the preset rail-carbody and has just seen an event. The range was
// changed to 4 g during the capture.
Node monitoring()
{
    Node result = fresh();
    const presets::Preset &preset = *presets::find("rail-carbody", 12);
    result.mode = "monitor";
    result.settings = preset.monitor;
    result.spectrum_s = preset.spectrum_interval_s;
    result.range_g = 4;
    result.spectrum = {2, 0};
    result.state = capture::State::recording;
    result.capture.has_session = true;
    result.capture.profile = capture::Profile::monitoring;
    result.capture.range_g = 8;
    result.capture.spi_dma = true;
    result.capture.frequency_trim = -1;
    result.capture.samples = 2'133'333;
    result.capture.ring_high_water_blocks = 18;
    result.capture.dropped_blocks = 3;
    result.store = {true, true,    true,    12,     3, 0, 60, 127, 2016, {"rail-carbody"},
                    7,    "slots", nullptr, nullptr};
    result.revision = 7;
    auto &status = result.status;
    status.phase = monitor::Phase::event;
    status.holding = true;
    status.restored = true;
    status.band_basis = 7200;
    status.learned_windows = 71;
    status.set_size = 7200;
    status.events = 1;
    status.active_id = 1;
    status.window_count = 80;
    status.window_done_us = 99'500'000;
    status.settings = result.settings;
    result.trigger = {monitor::event_start,
                      monitor::flag_fast_path,
                      2,
                      1,
                      1,
                      5.25f,
                      1.0f,
                      0.1f,
                      3.5f,
                      781'234,
                      98'700'000,
                      731'234,
                      0};
    result.has_window = true;
    result.window.done_us = 99'500'000;
    result.window.axis = {{{0.1f, -1, 1, 0.25f, 1.125f, 3.0f},
                           {0.2f, -1, 1, 0.5f, 1.5f, 3.5f},
                           {9.8f, 5, 15, 0.75f, 5.25f, 20.0f}}};
    return result;
}

// Another device with other firmware on the desk, whose sensor answers with an unknown ID.
Node unknown_sensor()
{
    Node result;
    result.identity = {{"esp-ba9876543210"}, {"ffffffff"}, "v0.2-test", "v6.0.2"};
    result.state = capture::State::unavailable;
    result.capture.sensor_id = 0x6B;
    result.capture.range_g = 2;
    result.store.boot = "none";
    return result;
}

// Nothing answers on SPI.
Node no_sensor()
{
    Node result = unknown_sensor();
    result.capture.sensor_id = 0;
    return result;
}

}  // namespace

namespace device {
const Identity &identity()
{
    return node.identity;
}
uint64_t uptime_us()
{
    return node.uptime_us;
}
}  // namespace device

namespace capture {
Snapshot snapshot()
{
    return node.capture;
}
State state()
{
    return node.state;
}
uint32_t queued_blocks()
{
    return 0;
}
SpiSettings spi_settings()
{
    return node.spi;
}
uint8_t requested_range()
{
    return node.range_g;
}
bool set_range(uint8_t)
{
    return ++mutations != 0;
}
bool set_spi(int, bool)
{
    return ++mutations != 0;
}
bool start(Profile)
{
    return ++mutations != 0;
}
void stop()
{
    ++mutations;
}
}  // namespace capture

namespace iis3dwb {
int clock_hz()
{
    return node.sensor_clock_hz;
}
}  // namespace iis3dwb

namespace processing {
bool latest(WindowStats &out)
{
    out = node.window;
    return node.has_window;
}
Config active_config()
{
    return node.spectrum;
}
uint32_t requested_spectrum_interval()
{
    return node.spectrum_s;
}
bool resampler_dsp()
{
    return node.dsp;
}
bool set_spectrum_interval(uint32_t)
{
    return ++mutations != 0;
}
void set_resampler_dsp(bool)
{
    ++mutations;
}
}  // namespace processing

namespace monitor {
Settings default_settings()
{
    return presets::find("machine", 7)->monitor;
}
Settings settings()
{
    return node.settings;
}
Status status()
{
    return node.status;
}
bool last_trigger(Event &out)
{
    out = node.trigger;
    return out.kind == event_start;
}
bool set_settings(const Settings &)
{
    return ++mutations != 0;
}
void request_baseline_reset()
{
    ++mutations;
}
void request_rhythm_accept()
{
    ++mutations;
}
void restore_band(const SavedBand &)
{
    ++mutations;
}
}  // namespace monitor

namespace data_stream {
const char *mode_name()
{
    return node.mode;
}
const char *output_name()
{
    return node.output;
}
const char *control(Command)
{
    ++mutations;
    return "ok";
}
}  // namespace data_stream

namespace node_store {
Info info()
{
    return node.store;
}
bool unsaved_changes()
{
    return node.unsaved;
}
void set_preset(const char *)
{
    ++mutations;
}
void request_save()
{
    ++mutations;
}
esp_err_t forget()
{
    ++mutations;
    return ESP_OK;
}
}  // namespace node_store

// ---- Tests --------------------------------------------------------------------------------

namespace {

setup::Service service;

// Makes `made` the simulated node, with its revision.
void use(const Node &made)
{
    node = made;
    setup::finish_restore(node.revision, {}, setup::requested());
}

std::string ask(const std::string &json)
{
    return std::string(service.request(json));
}

bool has(const std::string &text, const std::string &part)
{
    if (text.find(part) != std::string::npos) {
        return true;
    }
    std::cerr << "missing: " << part << "\nin: " << text << '\n';
    return false;
}

struct Example {
    const char *name;
    Node (*node)();
    const char *request;
};

const std::vector<Example> EXAMPLES{
    {"describe", fresh, R"({"op":"describe","requestId":"q1"})"},
    {"read-first-start", fresh, R"({"op":"read","requestId":"q2"})"},
    {"status-first-start", fresh, R"({"op":"status","requestId":"q3"})"},
    {"read-monitoring", monitoring,
     R"({"op":"read","requestId":"q4","deviceId":"esp-0123456789ab"})"},
    {"status-event", monitoring, R"({"op":"status","requestId":"q5"})"},
    {"describe-unknown-sensor", unknown_sensor, R"({"op":"describe","requestId":"q6"})"},
    {"read-unknown-sensor", unknown_sensor, R"({"op":"read","requestId":"q7"})"},
    {"status-no-sensor", no_sensor, R"({"op":"status","requestId":"q8"})"},
    {"wrong-device", fresh, R"({"op":"read","requestId":"q9","deviceId":"esp-ffffffffffff"})"},
    {"validate", fresh,
     R"({"op":"validate","requestId":"q12","deviceId":"esp-0123456789ab","baseRev":null,"changes":{"range_g":8,"monitor.pre_s":3}})"},
    {"validate-preset", fresh,
     R"({"op":"validate","requestId":"q13","preset":"rail-bogie","changes":{"monitor.k":5}})"},
    {"validate-no-change", monitoring,
     R"({"op":"validate","requestId":"q14","changes":{"range_g":4}})"},
    {"validate-out-of-range", fresh,
     R"({"op":"validate","requestId":"q15","changes":{"range_g":8,"monitor.pre_s":11}})"},
    {"validate-not-allowed", fresh,
     R"({"op":"validate","requestId":"q16","changes":{"range_g":3}})"},
    {"validate-wrong-type", fresh,
     R"({"op":"validate","requestId":"q17","changes":{"monitor.drop":1}})"},
    {"validate-unknown-field", fresh,
     R"({"op":"validate","requestId":"q18","changes":{"monitor.window_s":2}})"},
    {"validate-read-only", fresh,
     R"({"op":"validate","requestId":"q19","changes":{"sensor.rate_hz":1000}})"},
    {"validate-conflict", fresh,
     R"({"op":"validate","requestId":"q20","changes":{"data.mode":"gsvmulti","data.output":"tcp"}})"},
    {"validate-busy", monitoring,
     R"({"op":"validate","requestId":"q21","changes":{"sensor.spi_burst":"poll"}})"},
    {"validate-unknown-sensor", unknown_sensor,
     R"({"op":"validate","requestId":"q22","preset":"rail-carbody"})"},
    {"validate-unknown-preset", fresh, R"({"op":"validate","requestId":"q23","preset":"rail"})"},
    {"not-supported", fresh,
     R"({"op":"apply","requestId":"q10","deviceId":"esp-0123456789ab","baseRev":7,"changes":{"range_g":8}})"},
    {"unknown-operation", fresh, R"({"op":"format","requestId":"q11"})"},
    {"missing-request-id", fresh, R"({"op":"read"})"},
};

// The examples are the contract for programs. One example per line keeps the file readable and
// comparable byte by byte.
std::string fixture()
{
    std::string out = "{\"protocol\":1,\"examples\":[\n";
    for (const Example &example : EXAMPLES) {
        use(example.node());
        out += "{\"name\":\"" + std::string(example.name) + "\",\"request\":" + example.request +
               ",\"reply\":" + ask(example.request) + "}";
        out += &example == &EXAMPLES.back() ? "\n" : ",\n";
    }
    return out + "]}\n";
}

void two_builds_and_devices_are_told_apart()
{
    node = fresh();
    const std::string a = ask(R"({"op":"describe","requestId":"a"})");
    assert(has(a, R"("deviceId":"esp-0123456789ab")"));
    assert(has(a, R"("firmware":{"version":"v0.1-test")"));
    assert(has(a, R"("sensor":{"state":"ok","type":"IIS3DWB","id":123})"));
    node = unknown_sensor();
    const std::string b = ask(R"({"op":"describe","requestId":"b"})");
    assert(has(b, R"("deviceId":"esp-ba9876543210")"));
    assert(has(b, R"("firmware":{"version":"v0.2-test")"));

    // A build that supports fewer settings with other limits reports only those.
    node = fresh();
    static const setup::Field fields[] = {{"monitor.pre_s",
                                           setup::Kind::integer,
                                           "s",
                                           0.0,
                                           5.0,
                                           {},
                                           true,
                                           false,
                                           setup::Effect::next_window,
                                           [](const setup::Values &values) -> setup::Value {
                                               return static_cast<double>(values.monitor.pre_s);
                                           },
                                           [](setup::Values &values, const setup::Value &to) {
                                               values.monitor.pre_s =
                                                   static_cast<uint32_t>(to.number);
                                           }}};
    const std::string small(service.request(R"({"op":"describe","requestId":"c"})", {}, fields));
    assert(has(small, R"("max":5)"));
    assert(small.find("range_g") == std::string::npos);
    const std::string read(service.request(R"({"op":"read","requestId":"d"})", {}, fields));
    assert(has(read, R"("fields":{"monitor.pre_s":{"set":2,)"));
    assert(read.find("range_g") == std::string::npos);
    const auto validate = [&](const char *changes) {
        return std::string(service.request(
            R"({"op":"validate","requestId":"e","changes":)" + std::string(changes) + "}", {},
            fields));
    };
    assert(has(validate(R"({"monitor.pre_s":5})"), R"("ok":true)"));
    assert(has(validate(R"({"monitor.pre_s":6})"), R"("error":"outOfRange")"));
    assert(has(validate(R"({"range_g":8})"), R"("error":"unknownField")"));
}

void an_unknown_sensor_blocks_what_needs_it()
{
    node = unknown_sensor();
    std::string reply = ask(R"({"op":"describe","requestId":"a"})");
    assert(has(reply, R"("sensor":{"state":"unknown","type":null,"id":107})"));
    assert(has(reply, R"("measurement":{"available":false,"reason":"sensorUnknown"})"));
    assert(has(reply, R"("writable":false,"blocked":"sensorUnknown")"));
    reply = ask(R"({"op":"read","requestId":"b"})");
    assert(has(reply, R"("range_g":{"set":2,"active":null)"));
    assert(has(reply, R"("sensor.rate_hz":{"active":null)"));

    node = no_sensor();
    reply = ask(R"({"op":"status","requestId":"c"})");
    assert(has(reply, R"("sensor":{"state":"notDetected","type":null,"id":null})"));

    node = fresh();
    node.state = capture::State::initialising;
    node.capture.sensor_id = 0;
    reply = ask(R"({"op":"describe","requestId":"d"})");
    assert(has(reply, R"("sensor":{"state":"initialising","type":null,"id":null})"));

    // A known sensor whose FIFO could not be stopped: recognised, but no capture is possible.
    node = fresh();
    node.state = capture::State::unavailable;
    reply = ask(R"({"op":"describe","requestId":"e"})");
    assert(has(reply, R"("sensor":{"state":"failed","type":"IIS3DWB","id":123})"));
    assert(has(reply, R"("measurement":{"available":false,"reason":"sensorFailed"})"));
}

void pending_lists_only_settings_that_will_still_apply()
{
    node = fresh();
    assert(has(ask(R"({"op":"read","requestId":"a"})"), R"("pending":[])"));
    node.range_g = 8;
    assert(has(ask(R"({"op":"read","requestId":"b"})"), R"("pending":["range_g"])"));

    // The monitoring profile turns the spectrum off. That is not a pending change.
    node = monitoring();
    node.range_g = 8;
    const std::string reply = ask(R"({"op":"read","requestId":"c"})");
    assert(has(reply, R"("pending":[])"));
    assert(has(reply, R"("spectrum.interval_s":{"set":10,"active":0,"origin":"preset",)"
                      R"("suspended":"monitoringProfile"})"));
    node.settings.k = 5.0f;
    assert(has(ask(R"({"op":"read","requestId":"d"})"), R"("pending":["monitor.k"])"));
}

void the_preset_must_really_match()
{
    node = monitoring();
    assert(has(ask(R"({"op":"read","requestId":"a"})"),
               R"("preset":{"lastApplied":"rail-carbody","matches":null})"));
    node.range_g = 8;
    assert(has(ask(R"({"op":"read","requestId":"b"})"),
               R"("preset":{"lastApplied":"rail-carbody","matches":"rail-carbody"})"));
}

void missing_values_are_null()
{
    node = fresh();
    std::string reply = ask(R"({"op":"status","requestId":"a"})");
    assert(has(reply, R"("trigger":null)"));
    assert(has(reply, R"("window":null)"));
    assert(has(reply, R"("phase":null)"));
    assert(has(ask(R"({"op":"read","requestId":"b"})"), R"("activeRev":null)"));

    // A window without variance has no kurtosis, and JSON has no NaN.
    node = monitoring();
    node.window.axis[1].kurtosis = std::numeric_limits<float>::quiet_NaN();
    node.trigger.threshold = std::numeric_limits<float>::infinity();
    reply = ask(R"({"op":"status","requestId":"c"})");
    assert(has(reply, R"("kurtosis":[3,null,20])"));
    assert(has(reply, R"("threshold":null)"));
}

// configRev comes from setup_changes. activeRev follows it once every value is known and in use.
void revisions_are_reported()
{
    use(fresh());
    assert(has(ask(R"({"op":"read","requestId":"a"})"), R"("configRev":0,"activeRev":null)"));
    Node all_active = fresh();
    all_active.revision = 3;
    all_active.status.window_count = 1;
    all_active.status.settings = all_active.settings;
    all_active.capture.has_session = true;
    all_active.capture.spi_dma = true;
    all_active.spectrum = {1, 1};
    use(all_active);
    std::string reply = ask(R"({"op":"read","requestId":"b"})");
    assert(has(reply, R"("configRev":3,"activeRev":3)"));
    assert(has(reply, R"("pending":[])"));
    assert(has(ask(R"({"op":"validate","requestId":"c","changes":{"monitor.k":4}})"),
               R"("configRev":3,"changed":["monitor.k"])"));
    // A value that waits for the next capture.
    node.range_g = 8;
    assert(has(ask(R"({"op":"read","requestId":"d"})"), R"("configRev":3,"activeRev":null)"));

    use(monitoring());
    reply = ask(R"({"op":"read","requestId":"e"})");
    assert(has(reply, R"("configRev":7,"activeRev":null)"));
    assert(has(reply, R"("savedRev":7,"boot":"slots","problem":null,"bandProblem":null)"));
    node.store.problem = "writeFailed";
    node.store.band_problem = "otherRange";
    assert(has(ask(R"({"op":"read","requestId":"f"})"),
               R"("problem":"writeFailed","bandProblem":"otherRange")"));
}

void trigger_reasons_have_names()
{
    node = monitoring();
    const std::string request = R"({"op":"status","requestId":"a"})";
    assert(has(ask(request), R"("reason":"above")"));
    node.trigger.flags = monitor::flag_drop;
    assert(has(ask(request), R"("reason":"below")"));
    node.trigger.flags = monitor::flag_rhythm_missing;
    assert(has(ask(request), R"("reason":"rhythmMissing","axis":null,"feature":null)"));
    node.status.active_id = 0;
    assert(has(ask(request), R"("active":false)"));
}

// The shell shows what programs get: every value of the JSON reply appears in the text, in the
// same order.
void shell_and_panel_agree()
{
    for (Node (*make)() : {fresh, monitoring, unknown_sensor, no_sensor}) {
        for (const std::string operation : {"describe", "read", "status"}) {
            node = make();
            const std::string json = ask("{\"op\":\"" + operation + "\",\"requestId\":\"a\"}");
            const std::string text(service.text(operation));
            assert(!text.empty());
            size_t from = 0;
            size_t values = 0;
            const size_t body = json.find("\"bootId\"");
            for (size_t i = body; i < json.size();) {
                const bool key = json[i] == '"' && json[json.find('"', i + 1) + 1] == ':';
                std::string token;
                if (json[i] == '"') {
                    const size_t end = json.find('"', i + 1);
                    token = json.substr(i + 1, end - i - 1);
                    i = end + 1;
                } else if (std::strchr("{}[],:", json[i]) != nullptr) {
                    ++i;
                    continue;
                } else {
                    const size_t end = json.find_first_of(",]}", i);
                    token = json.substr(i, end - i);
                    i = end;
                    token = token == "true"    ? "yes"
                            : token == "false" ? "no"
                            : token == "null"  ? "-"
                                               : token;
                }
                const size_t found = text.find(token, from);
                if (found == std::string::npos) {
                    std::cerr << operation << ": text lacks " << token << "\n" << text;
                    assert(false);
                }
                from = found + token.size();
                values += key ? 0 : 1;
            }
            assert(values > 20);
        }
    }
    assert(service.text("apply").empty() && service.text("validate").empty());
    assert(service.text("").empty());
}

void the_shell_prompt_follows_the_reply()
{
    node = fresh();
    const std::string request = R"({"op":"describe","requestId":"a"})";
    const std::string plain = ask(request);
    assert(service.request(request, "\r\niis3dwb> ") == plain + "\r\niis3dwb> ");
    const std::string text(service.text("describe"));
    assert(text.ends_with("\r\n"));
    assert(service.text("describe", "iis3dwb> ") == text + "iis3dwb> ");

    // A reply that does not fit is refused, never cut off.
    const std::string end(setup::reply_bytes - plain.size() + 1, 'x');
    assert(has(std::string(service.request(request, end)), R"("error":"replyTooLong")"));
    assert(service.text("describe", std::string(setup::reply_bytes, 'x')).empty());
}

void bad_requests_are_refused()
{
    node = fresh();
    for (const char *bad :
         {"", "{", "{}", "read", "[]", R"({"op":"read","requestId":"a")",
          R"({"op":"read","requestId":"a"} x)", R"({"op":"read","requestId":""})",
          R"({"op":"read","requestId":7})", R"({"op":"read","requestId":"a b"})",
          R"({"op":"read","requestId":"a\"b"})", R"({"op":"read","op":"read","requestId":"a"})",
          R"({"op":"read","requestId":"123456789012345678901234567890123"})",
          R"({"op":"read","requestId":"a","x":[[[[[[[[[1]]]]]]]]]})",
          R"({"op":"read","requestId":"a","x":nul})", R"({"op":"read","requestId":"a",})",
          R"({"op":"read","requestId":"a","x":1e})", R"({"op":null,"requestId":"a"})"}) {
        assert(has(ask(bad), R"("ok":false,"error":"badRequest")"));
    }
    // Unknown members do not disturb, so the protocol can grow.
    assert(has(ask(" { \"op\" : \"read\" , \"requestId\" : \"a-1.b_2\", \"x\":[1,{\"y\":null}] } "),
               R"("requestId":"a-1.b_2","op":"read","ok":true)"));
}

void validate_reads_all_kinds_of_values()
{
    node = fresh();
    const auto validate = [](const std::string &members) {
        return ask(R"({"op":"validate","requestId":"a",)" + members + "}");
    };
    assert(has(validate(R"("changes":{"monitor.k":4.5e0 , "monitor.drop" : false})"),
               R"("changed":["monitor.k","monitor.drop"],"effect":"nextWindow","invalidates":[])"));
    assert(has(validate(R"("changes":{})"), R"("changed":[],"effect":null,"invalidates":[])"));
    assert(has(validate(R"("changes":{"monitor.mode":"fixed"})"), R"("invalidates":["baseline"])"));
    for (const char *value : {"null", "[1]", "{\"a\":1}", "\"3\"", "true"}) {
        const std::string reply = validate(R"("changes":{"monitor.k":)" + std::string(value) + "}");
        assert(has(reply, R"("error":"wrongType")"));
        assert(has(reply, R"("field":"monitor.k")"));
    }
    assert(has(validate(R"("changes":{"monitor.k":1e999})"), R"("error":"outOfRange")"));
    assert(
        has(validate(R"("changes":{"monitor.k":3,"monitor.k":4})"), R"("error":"duplicateField")"));
    for (const char *bad :
         {R"("x":1)", R"("baseRev":1)", R"("changes":[])", R"("changes":null)",
          R"("changes":{"a"})", R"("changes":{"a b":1})", R"("changes":{"a":1,})",
          R"("changes":{},"changes":{})", R"("changes":{},"baseRev":-1)",
          R"("changes":{},"baseRev":1.5)", R"("changes":{},"baseRev":"1")",
          R"("changes":{},"preset":7)",
          R"("changes":{"monitor.k":3.0000000000000000000000000000000000000000000001})"}) {
        assert(has(validate(bad), R"("error":"badRequest")"));
    }
    std::string many = R"("changes":{"x":1)";
    for (int i = 0; i < 40; ++i) {
        many += ",\"x" + std::to_string(i) + "\":1";
    }
    assert(has(validate(many + "}"), R"("error":"badRequest")"));

    // The rhythm has to be trained again when its threshold changes.
    node.settings.rhythm_threshold = 2.0f;
    assert(has(validate(R"("changes":{"monitor.rhythm_threshold":3})"),
               R"("invalidates":["rhythm"])"));
    assert(has(validate(R"("changes":{"monitor.learn_s":60})"),
               R"("invalidates":["baseline","rhythm"])"));
    // Nothing of an earlier request is left over.
    assert(has(validate(R"("changes":{})"), R"("changed":[])"));
}

void repeated_validation_has_no_side_effects()
{
    node = monitoring();
    const std::string request =
        R"({"op":"validate","requestId":"a","preset":"machine","changes":{"monitor.k":7}})";
    const std::string before = ask(R"({"op":"read","requestId":"b"})");
    const std::string first = ask(request);
    assert(has(first, R"("ok":true)"));
    for (int i = 0; i < 100; ++i) {
        assert(ask(request) == first);
    }
    assert(ask(R"({"op":"read","requestId":"b"})") == before);
    assert(mutations == 0);
}

void reading_changes_nothing()
{
    for (const char *operation : {"describe", "read", "status", "validate", "apply",
                                  "preview.start", "preview.stop", "format"}) {
        node = monitoring();
        ask("{\"op\":\"" + std::string(operation) +
            "\",\"requestId\":\"a\",\"baseRev\":1,\"changes\":{\"range_g\":16}}");
        service.text(operation);
    }
    assert(mutations == 0);
}

}  // namespace

int main(int argc, char **argv)
{
    two_builds_and_devices_are_told_apart();
    an_unknown_sensor_blocks_what_needs_it();
    pending_lists_only_settings_that_will_still_apply();
    the_preset_must_really_match();
    missing_values_are_null();
    revisions_are_reported();
    trigger_reasons_have_names();
    shell_and_panel_agree();
    the_shell_prompt_follows_the_reply();
    bad_requests_are_refused();
    validate_reads_all_kinds_of_values();
    repeated_validation_has_no_side_effects();
    reading_changes_nothing();

    if (argc < 2) {
        std::cerr << "usage: setup_service_test <fixture> [--update]\n";
        return 1;
    }
    if (argc > 2 && std::strcmp(argv[2], "--text") == 0) {
        node = monitoring();
        for (const char *operation : {"describe", "read", "status"}) {
            std::cout << "iis3dwb> setup " << operation << "\n" << service.text(operation);
        }
        return 0;
    }
    const std::string current = fixture();
    if (argc > 2 && std::strcmp(argv[2], "--update") == 0) {
        std::ofstream(argv[1], std::ios::binary) << current;
        return 0;
    }
    std::ifstream file(argv[1]);  // text mode: a checkout with CRLF is fine
    std::stringstream expected;
    expected << file.rdbuf();
    if (expected.str() != current) {
        std::cerr << "the replies differ from " << argv[1]
                  << "\nrun with --update after a wanted protocol change and review the diff\n";
        return 1;
    }
    return 0;
}
