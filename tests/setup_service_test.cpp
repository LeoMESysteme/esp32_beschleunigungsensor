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

#include "simulated_node.hpp"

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
const char *save_problem;  // what wait_saved() reports
const char *wait_saved(uint32_t, uint32_t)
{
    return save_problem;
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
    const char *before = nullptr;  // a request that runs first, without its reply
};

// A full profile from a file: longer than a shell line, so it comes in a frame.
constexpr char PROFILE[] =
    R"({"op":"apply","requestId":"q30","deviceId":"esp-0123456789ab","baseRev":0,)"
    R"("preset":"rail-carbody","changes":{"range_g":8,"spectrum.interval_s":10,)"
    R"("monitor.enabled":true,"monitor.mode":"continuous","monitor.learn_s":3600,)"
    R"("monitor.horizon_s":3600,"monitor.quantile":0.99,"monitor.k":4,"monitor.floor_rms":0.2,)"
    R"("monitor.floor_peak":1,"monitor.floor_kurtosis":6,"monitor.drop":true,"monitor.pre_s":2,)"
    R"("monitor.post_s":3,"monitor.max_s":30,"monitor.rhythm_threshold":0}})";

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
    {"validate-problems", fresh,
     R"({"op":"validate","requestId":"q24","changes":{"range_g":3,"monitor.k":4,"monitor.pre_s":11}})"},
    {"apply", fresh,
     R"({"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"range_g":8,"monitor.pre_s":3}})"},
    {"apply-during-capture", monitoring,
     R"({"op":"apply","requestId":"q26","deviceId":"esp-0123456789ab","baseRev":7,"changes":{"monitor.k":5}})"},
    {"apply-repeated", fresh,
     R"({"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"range_g":8,"monitor.pre_s":3}})",
     R"({"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"range_g":8,"monitor.pre_s":3}})"},
    {"apply-request-id-reused", fresh,
     R"({"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":1,"changes":{"monitor.k":5}})",
     R"({"op":"apply","requestId":"q25","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"range_g":8,"monitor.pre_s":3}})"},
    {"apply-stale", monitoring,
     R"({"op":"apply","requestId":"q27","deviceId":"esp-0123456789ab","baseRev":6,"changes":{"monitor.k":4}})"},
    {"apply-refused", fresh,
     R"({"op":"apply","requestId":"q28","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"monitor.k":4,"monitor.post_s":0,"sensor.rate_hz":1000}})"},
    {"apply-wrong-device", fresh,
     R"({"op":"apply","requestId":"q29","deviceId":"esp-ffffffffffff","baseRev":0,"changes":{"monitor.k":4}})"},
    {"apply-profile", fresh, PROFILE},
    {"preview-start", fresh,
     R"({"op":"preview.start","requestId":"q10","deviceId":"esp-0123456789ab"})"},
    {"preview-start-shared", monitoring, R"({"op":"preview.start","requestId":"q31"})"},
    {"preview-busy", monitoring, R"({"op":"preview.start","requestId":"q32","profile":"full"})"},
    {"preview-unavailable", no_sensor, R"({"op":"preview.start","requestId":"q33"})"},
    {"preview-stop", fresh, R"({"op":"preview.stop","requestId":"q34","previewId":"q10"})",
     R"({"op":"preview.start","requestId":"q10"})"},
    {"preview-stop-not-owner", fresh, R"({"op":"preview.stop","requestId":"q35","previewId":"q9"})",
     R"({"op":"preview.start","requestId":"q10"})"},
    {"acquisition-start", fresh,
     R"({"op":"acquisition.start","requestId":"q36","deviceId":"esp-0123456789ab"})"},
    {"acquisition-start-unavailable", no_sensor,
     R"({"op":"acquisition.start","requestId":"q37","deviceId":"esp-ba9876543210"})"},
    {"acquisition-start-busy", fresh,
     R"({"op":"acquisition.start","requestId":"q38","deviceId":"esp-0123456789ab"})",
     R"({"op":"preview.start","requestId":"q10","profile":"full"})"},
    {"acquisition-stop", monitoring,
     R"({"op":"acquisition.stop","requestId":"q39","deviceId":"esp-0123456789ab"})"},
    {"connection-apply", fresh,
     R"({"op":"connection.apply","requestId":"q40","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"data.mode":"monitor","data.output":"tcp"}})"},
    {"connection-apply-busy", monitoring,
     R"({"op":"connection.apply","requestId":"q41","deviceId":"esp-0123456789ab","baseRev":7,"changes":{"data.output":"tcp"}})"},
    {"connection-apply-port-open", program_on_the_data_port,
     R"({"op":"connection.apply","requestId":"q42","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"data.mode":"monitor"}})"},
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
        if (example.before != nullptr) {
            ask(example.before);
        }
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
    all_active.capture.configured = true;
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
    assert(has(
        reply,
        R"("savedRev":7,"boot":"slots","problem":null,"bandProblem":null,"legacyChanged":false)"));
    node.store.problem = "writeFailed";
    node.store.band_problem = "otherRange";
    node.store.legacy_changed = true;
    assert(has(ask(R"({"op":"read","requestId":"f"})"),
               R"("problem":"writeFailed","bandProblem":"otherRange","legacyChanged":true)"));
}

void trigger_reasons_have_names()
{
    node = monitoring();
    const std::string request = R"({"op":"status","requestId":"a"})";
    assert(has(ask(request), R"("reason":"above")"));
    assert(has(ask(request), R"("errorStops":0,"lastError":null,"restarting":false)"));
    node.arbiter.finished("FIFO overrun");
    assert(has(ask(request), R"("errorStops":1,"lastError":"FIFO overrun","restarting":true)"));
    node.trigger.flags = monitor::flag_drop;
    assert(has(ask(request), R"("reason":"below")"));
    node.trigger.flags = monitor::flag_sustained;
    assert(has(ask(request), R"("reason":"sustained")"));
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
    // A request in a frame may have line ends between its tokens.
    assert(has(ask("{\r\n  \"op\": \"read\",\n  \"requestId\": \"a\"\r\n}\n"), R"("ok":true)"));
    assert(has(ask("{\"op\":\"validate\",\"requestId\":\"a\",\"changes\":{\"monitor.k\":4\n}}"),
               R"("changed":["monitor.k"])"));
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
    assert(has(validate(R"("changes":{"monitor.impact_z":0})"), R"("invalidates":["baseline"])"));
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
    for (const char *operation :
         {"describe", "read", "status", "validate", "apply", "preview.start", "preview.stop",
          "acquisition.start", "acquisition.stop", "connection.apply", "format"}) {
        node = monitoring();
        ask("{\"op\":\"" + std::string(operation) +
            "\",\"requestId\":\"a\",\"baseRev\":1,\"changes\":{\"range_g\":16}}");
        service.text(operation);
    }
    assert(mutations == 0);
}

// acquisition.start and acquisition.stop do what the shell commands do, and name the owner.
void the_autonomous_capture_starts_and_stops()
{
    const auto request = [](const char *operation) {
        return ask("{\"op\":\"acquisition." + std::string(operation) +
                   "\",\"requestId\":\"a\",\"deviceId\":\"esp-0123456789ab\"}");
    };
    use(fresh());
    // They change what the node does without a client, so they name the node.
    for (const char *operation : {"start", "stop"}) {
        assert(
            has(ask("{\"op\":\"acquisition." + std::string(operation) + "\",\"requestId\":\"a\"}"),
                R"("error":"badRequest")"));
        assert(has(ask("{\"op\":\"acquisition." + std::string(operation) +
                       "\",\"requestId\":\"a\",\"deviceId\":\"esp-ffffffffffff\"}"),
                   R"("error":"wrongDevice")"));
    }
    assert(node.arbiter.snapshot().epoch == 0);
    const std::string started = request("start");
    assert(has(started, R"("ok":true,"deviceId":"esp-0123456789ab","bootId":"0a1b2c3d",)"
                        R"("acquisition":{"owner":"autonomous","epoch":1}})"));
    // Repeated after a lost reply: the same capture goes on.
    assert(request("start") == started);
    // The reply comes after the end of the capture. Repeated, it stops nothing else.
    for (int i = 0; i < 2; ++i) {
        assert(has(request("stop"), R"("acquisition":{"owner":null,"epoch":1}})"));
    }

    // A program keeps the capture it joined, and a full-rate capture of a program is left alone.
    use(fresh());
    request("start");
    node.arbiter.port_opened(0);
    node.arbiter.classic_session(capture::Profile::monitoring);
    assert(has(request("stop"), R"("acquisition":{"owner":"classic","epoch":1}})"));
    assert(node.arbiter.snapshot().running);
    use(fresh());
    node.arbiter.port_opened(0);
    node.arbiter.classic_session(capture::Profile::full);
    node.arbiter.started(true);
    assert(has(request("start"), R"("error":"busy","deviceId":"esp-0123456789ab",)"
                                 R"("bootId":"0a1b2c3d","owner":"classic","next":"wait"})"));
    assert(has(request("stop"), R"("acquisition":{"owner":"classic","epoch":1}})"));
    assert(node.arbiter.snapshot().running);

    Node gsvmulti = fresh();
    gsvmulti.mode = "gsvmulti";
    use(gsvmulti);
    assert(has(request("start"), R"("error":"unavailable","deviceId":"esp-0123456789ab",)"
                                 R"("bootId":"0a1b2c3d","reason":"gsvmulti"})"));
    Node crowded = fresh();
    crowded.queue_full = true;
    use(crowded);
    assert(has(request("stop"), R"("owner":null,"next":"wait","reason":"queueFull"})"));
    assert(mutations == 0);
}

// preview.start and preview.stop go to the data task, which owns capture and data port.
void previews_name_owner_and_next_action()
{
    use(fresh());
    // preview.stop names the preview, a profile is full or monitoring.
    assert(has(ask(R"({"op":"preview.stop","requestId":"a"})"), R"("error":"badRequest")"));
    assert(has(ask(R"({"op":"preview.start","requestId":"a","profile":"fast"})"),
               R"("error":"badRequest")"));
    std::string reply = ask(R"({"op":"preview.start","requestId":"p1","profile":"monitoring"})");
    assert(has(reply, R"("ok":true)"));
    // The token claims the preview on the data port. Only this reply carries it.
    assert(has(reply, R"("preview":{"state":"reserved","profile":"monitoring","capture":"own",)"
                      R"("token":"5f3e9a01"})"));
    assert(has(reply, R"("acquisition":{"owner":null,"epoch":0})"));
    // The status shows it without the token; nothing measures before the data port opens.
    reply = ask(R"({"op":"status","requestId":"s"})");
    assert(has(reply, R"("state":"idle","profile":null,"owner":null,"epoch":0)"));
    assert(has(reply, R"("preview":{"state":"reserved","profile":"monitoring","capture":"own"})"));
    assert(reply.find("token") == std::string::npos);
    // The same request again gets the same token; another client, a foreign stop.
    assert(has(ask(R"({"op":"preview.start","requestId":"p1","profile":"monitoring"})"),
               R"("capture":"own","token":"5f3e9a01"})"));
    assert(has(ask(R"({"op":"preview.start","requestId":"p2"})"),
               R"("error":"busy","deviceId":"esp-0123456789ab","bootId":"0a1b2c3d",)"
               R"("owner":"preview","next":"wait"})"));
    assert(has(ask(R"({"op":"preview.stop","requestId":"x","previewId":"p2"})"),
               R"("error":"notOwner")"));
    assert(has(ask(R"({"op":"preview.stop","requestId":"y","previewId":"p1"})"),
               R"("ok":true,"deviceId":"esp-0123456789ab","bootId":"0a1b2c3d","preview":null)"));
    assert(has(ask(R"({"op":"preview.start","requestId":"p2"})"), R"("ok":true)"));
    // What the data port is set to decides first.
    Node gsvmulti = fresh();
    gsvmulti.mode = "gsvmulti";
    use(gsvmulti);
    assert(has(ask(R"({"op":"preview.start","requestId":"p"})"),
               R"("error":"unavailable","deviceId":"esp-0123456789ab","bootId":"0a1b2c3d",)"
               R"("reason":"gsvmulti"})"));
    Node tcp = fresh();
    tcp.output = "tcp";
    use(tcp);
    assert(has(ask(R"({"op":"preview.start","requestId":"p"})"), R"("reason":"tcpOutput")"));
    // The request queue of the data task is full: busy without an owner, and why.
    Node crowded = fresh();
    crowded.queue_full = true;
    use(crowded);
    assert(has(ask(R"({"op":"preview.start","requestId":"p"})"),
               R"("error":"busy","deviceId":"esp-0123456789ab","bootId":"0a1b2c3d",)"
               R"("owner":null,"next":"wait","reason":"queueFull"})"));
    assert(mutations == 0);
}

// Every problem of a request is listed. The first one is also in the members of one problem.
void every_problem_is_listed()
{
    use(fresh());
    std::string reply = ask(
        R"({"op":"validate","requestId":"a","preset":"rail","changes":{"x":1,"range_g":3,)"
        R"("monitor.k":4,"monitor.k":5,"monitor.drop":1,"sensor.rate_hz":1,"monitor.pre_s":99}})");
    assert(has(reply, R"("error":"notAllowed","deviceId")"));
    assert(has(reply, R"("field":"preset","reason":null,"allowed":{"type":"choice")"));
    assert(has(reply, R"("problems":[{"field":"preset","error":"notAllowed")"));
    for (const char *problem :
         {R"({"field":"x","error":"unknownField","reason":null,"allowed":null})",
          R"({"field":"range_g","error":"notAllowed")",
          R"({"field":"monitor.k","error":"duplicateField")",
          R"({"field":"monitor.drop","error":"wrongType")",
          R"({"field":"sensor.rate_hz","error":"readOnly")",
          R"({"field":"monitor.pre_s","error":"outOfRange")"}) {
        assert(has(reply, problem));
    }
    // A blocked sensor and a running capture are listed for every setting they stop.
    use(unknown_sensor());
    reply = ask(
        R"({"op":"validate","requestId":"b","changes":{"range_g":8,"sensor.spi_burst":"poll"}})");
    assert(
        has(reply, R"("problems":[{"field":"range_g","error":"blocked","reason":"sensorUnknown")"));
    assert(has(reply, R"({"field":"sensor.spi_burst","error":"blocked")"));
    use(monitoring());
    reply = ask(R"({"op":"validate","requestId":"c","changes":{"sensor.spi_burst":"poll",)"
                R"("sensor.spi_clock_hz":2000000,"data.output":"tcp","data.mode":"gsvmulti"}})");
    assert(has(reply, R"("problems":[{"field":"data.output","error":"conflict")"));
    assert(has(reply, R"({"field":"sensor.spi_clock_hz","error":"busy")"));
    assert(has(reply, R"({"field":"sensor.spi_burst","error":"busy")"));
    // The same first problem as before the list.
    for (const Example &example : EXAMPLES) {
        use(example.node());
        const std::string answer = ask(example.request);
        const size_t list = answer.find(R"(,"problems":[{)");
        if (list == std::string::npos) {
            continue;
        }
        const std::string first = answer.substr(answer.find(R"("field":)"));
        const std::string item = answer.substr(list + 14);
        const std::string error = answer.substr(answer.find(R"("error":)"));
        assert(item.starts_with(first.substr(0, first.find(R"(,"reason")"))));
        assert(item.find(error.substr(0, error.find(','))) != std::string::npos);
    }
}

void presets_show_their_values()
{
    use(fresh());
    const std::string reply = ask(R"({"op":"describe","requestId":"a"})");
    for (const presets::Preset &preset : presets::all()) {
        // Each preset applied to a node gives the values it describes.
        use(fresh());
        ask(std::string(
                R"({"op":"apply","requestId":"p","deviceId":"esp-0123456789ab","baseRev":0,"preset":")") +
            preset.name + R"("})");
        const std::string read = ask(R"({"op":"read","requestId":"r"})");
        const size_t at = reply.find('"' + std::string(preset.name) + R"(":{"summary")");
        assert(at != std::string::npos);
        const size_t values = reply.find(R"("values":{)", at) + 10;
        const std::string list = reply.substr(values, reply.find('}', values) - values);
        size_t count = 0;
        for (size_t from = 0; from < list.size(); ++count) {
            const size_t end =
                list.find(',', from) == std::string::npos ? list.size() : list.find(',', from);
            const std::string member = list.substr(from, end - from);  // "key":value
            const size_t colon = member.find(R"(":)");
            const std::string key = member.substr(0, colon + 1);
            const std::string value = member.substr(colon + 2);
            assert(has(read, key + R"(:{"set":)" + value + ","));
            from = end + 1;
        }
        assert(count == 17);  // range, spectrum and every monitor setting
    }
}

// The largest replies fit the reply buffer with room to spare.
void the_largest_replies_fit()
{
    size_t largest = 0;
    size_t text = 0;
    for (Node (*make)() : {fresh, monitoring, unknown_sensor, no_sensor}) {
        use(make());
        largest = std::max(largest, ask(R"({"op":"describe","requestId":"a"})").size());
        text = std::max(text, service.text("describe", "iis3dwb> ").size());
    }
    std::cout << "describe: " << largest << " bytes as JSON, " << text << " as text, of "
              << setup::reply_bytes << '\n';
    assert(largest + 1024 <= setup::reply_bytes && text + 1024 <= setup::reply_bytes);
}

// A change becomes active as a whole at the latest boundary it needs.
void changes_become_active_as_a_whole()
{
    const std::string id = R"("requestId":"a","deviceId":"esp-0123456789ab",)";
    const auto apply = [&](uint32_t base, const std::string &changes) {
        return ask(R"({"op":"apply",)" + id + R"("baseRev":)" + std::to_string(base) +
                   R"(,"changes":)" + changes + "}");
    };
    // During a capture: the range waits for the next capture, so the window settings wait too.
    use(monitoring());
    const monitor::Settings before = node.settings;
    std::string reply = ask(
        R"({"op":"apply","requestId":"b","deviceId":"esp-0123456789ab","baseRev":7,"changes":{"range_g":16,"monitor.k":5}})");
    assert(has(reply, R"("configRev":8,"activeRev":null,"effect":"nextCapture")"));
    assert(node.range_g == 4 && node.settings == before);
    reply = ask(R"({"op":"read","requestId":"c"})");
    assert(
        has(reply, R"("pending":["range_g","monitor.k"],"activation":{"waiting":"nextCapture")"));
    assert(has(reply, R"("range_g":{"set":16,"active":8)"));
    setup::window_boundary();
    assert(node.range_g == 4 && node.settings == before);
    {
        const auto start = setup::start_capture();
        assert(node.range_g == 16 && node.settings.k == 5.0f);
    }
    assert(setup::waiting() == setup::Effect::fixed);
    node.capture.range_g = 16;  // the new capture has set up the sensor

    // Window settings alone wait for the end of the next window.
    reply = ask(
        R"({"op":"apply","requestId":"d","deviceId":"esp-0123456789ab","baseRev":8,"changes":{"monitor.k":6,"monitor.pre_s":4}})");
    assert(has(reply, R"("effect":"nextWindow")"));
    assert(node.settings.k == 5.0f && setup::waiting() == setup::Effect::next_window);
    assert(has(ask(R"({"op":"read","requestId":"e"})"), R"("activation":{"waiting":"nextWindow")"));
    setup::window_boundary();
    assert(node.settings.k == 6.0f && node.settings.pre_s == 4);
    node.status.settings = node.settings;
    reply = ask(R"({"op":"read","requestId":"f"})");
    assert(has(reply, R"("pending":[],"activation":{"waiting":null,"problem":null})"));

    // Without a capture the next capture takes it, all at once.
    use(fresh());
    reply = apply(0, R"({"range_g":8,"monitor.k":4})");
    assert(has(reply, R"("configRev":1)") && node.range_g == 8 && node.settings.k == 4.0f);
    assert(setup::waiting() == setup::Effect::fixed);

    // A sensor that could not be set up at the capture start: its values are not reported as
    // active, and the node says why.
    use(monitoring());
    node.capture.configured = false;
    reply = ask(R"({"op":"read","requestId":"g"})");
    assert(has(reply, R"("activeRev":null)"));
    assert(has(reply, R"("problem":"sensorSetup"})"));
    assert(has(reply, R"("range_g":{"set":4,"active":null)"));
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
    previews_name_owner_and_next_action();
    the_autonomous_capture_starts_and_stops();
    every_problem_is_listed();
    presets_show_their_values();
    the_largest_replies_fit();
    changes_become_active_as_a_whole();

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
