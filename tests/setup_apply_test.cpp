// Host test of `apply` with a simulated node and simulated flash. The settings go through the
// real setup service, setup_changes, the slot records and the boot code of the firmware:
// parallel requests on the same revision, a lost reply, a restart between saving and replying, a
// request for another node and a refused package.
#include <barrier>
#include <cassert>
#include <iostream>
#include <map>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <vector>

#include "settings_slots.hpp"
#include "setup_changes.hpp"
#include "setup_service.hpp"
#include "simulated_node.hpp"
#include "stored_settings.hpp"

// ---- Simulated flash and store task -------------------------------------------------------

namespace {

using settings_slots::Key;

struct Flash final : settings_slots::Backend {
    std::map<Key, std::vector<uint8_t>> data;
    bool failing = false;  // every write fails, as with a full partition
    int writes = 0;

    settings_slots::Read read(Key key, std::span<uint8_t> out, size_t &size) override
    {
        const auto found = data.find(key);
        if (found == data.end()) {
            return settings_slots::Read::missing;
        }
        std::copy(found->second.begin(), found->second.end(), out.begin());
        size = found->second.size();
        return settings_slots::Read::found;
    }

    bool write(Key key, std::span<const uint8_t> bytes) override
    {
        if (failing) {
            return false;
        }
        ++writes;
        data[key] = {bytes.begin(), bytes.end()};
        return true;
    }
} flash;

std::mutex store_lock;  // the store task: one save at a time
settings_slots::Store slots(flash);
node_store::Info stored{};

}  // namespace

namespace node_store {
Info info()
{
    const std::lock_guard guard(store_lock);
    return stored;
}
bool unsaved_changes()
{
    const std::lock_guard guard(store_lock);
    return !stored.settings_saved || stored.saved_revision != setup::revision();
}
void set_preset(const char *) {}
void request_save()
{
    ++mutations;
}
// As the store task: saves the set point that is current now, then reports on `revision`.
const char *wait_saved(uint32_t revision, uint32_t)
{
    const std::lock_guard guard(store_lock);
    if (!(stored.settings_saved && stored.saved_revision >= revision)) {
        const setup::SetPoint point = setup::set_point();
        static settings_slots::Record record;
        stored_settings::record({point.values, point.preset}, point.revision, point.request.data(),
                                point.request_crc, record);
        const settings_slots::Saved result = slots.save(record);
        if (result != settings_slots::Saved::written &&
            result != settings_slots::Saved::unchanged) {
            return settings_slots::name(result);
        }
        stored.settings_saved = true;
        stored.saved_revision = point.revision;
        stored.settings_writes += result == settings_slots::Saved::written;
    }
    return nullptr;
}
}  // namespace node_store

namespace {

// A restart: the hardware starts with its defaults, then node_store restores what flash holds.
void restart()
{
    node = fresh();
    const std::lock_guard guard(store_lock);
    const stored_settings::Boot boot = stored_settings::boot(slots, std::nullopt);
    setup::Values values = setup::requested();
    if (boot.source == stored_settings::Source::slots) {
        values = boot.settings.values;
        setup::restore(values);
        node.mode = values.mode;  // as node_store does through the data stream
        node.output = values.output;
    }
    stored = {};
    stored.settings_saved = boot.source == stored_settings::Source::slots;
    stored.saved_revision = boot.revision;
    stored.boot = stored_settings::name(boot.source);
    setup::finish_restore(boot.revision, boot.settings.preset.data(), values,
                          boot.record.request_id.data(), boot.record.request_crc);
}

// A node with nothing in flash.
void new_node()
{
    flash = {};
    restart();
}

setup::Service service;

std::string ask(setup::Service &on, const std::string &json)
{
    return std::string(on.request(json));
}

std::string ask(const std::string &json)
{
    return ask(service, json);
}

std::string apply(const std::string &id, uint32_t base, const std::string &changes,
                  const char *device = "esp-0123456789ab")
{
    return ask(R"({"op":"apply","requestId":")" + id + R"(","deviceId":")" + device +
               R"(","baseRev":)" + std::to_string(base) + R"(,"changes":)" + changes + "}");
}

bool has(const std::string &text, const std::string &part)
{
    if (text.find(part) != std::string::npos) {
        return true;
    }
    std::cerr << "missing: " << part << "\nin: " << text << '\n';
    return false;
}

uint32_t saved_revision()
{
    stored_settings::Boot boot;
    {
        Flash copy = flash;
        settings_slots::Store store(copy);
        boot = stored_settings::boot(store, std::nullopt);
    }
    return boot.revision;
}

// ---- Tests --------------------------------------------------------------------------------

void an_apply_is_one_saved_revision()
{
    new_node();
    assert(setup::revision() == 0 && flash.writes == 0);
    const std::string reply = apply("q1", 0, R"({"range_g":8,"monitor.k":4})");
    assert(has(reply, R"("ok":true)"));
    assert(has(reply, R"("configRev":1,"activeRev":null,"effect":"nextCapture")"));
    assert(node.range_g == 8 && node.settings.k == 4.0f);
    assert(flash.writes == 2 && saved_revision() == 1);  // the slot and its selection

    // Equal values: the same answer kind, no revision, nothing written.
    assert(
        has(apply("q2", 1, R"({"range_g":8})"), R"("configRev":1,"activeRev":null,"effect":null)"));
    assert(setup::revision() == 1 && flash.writes == 2);
}

// A range that waits for the next capture holds back every later change, so also a window setting
// becomes active only then. Back to the range in use, nothing holds it any more.
void a_waiting_range_holds_back_a_window_setting()
{
    new_node();
    node.state = capture::State::recording;
    const auto validate = [](uint32_t base, const std::string &changes) {
        return ask(R"({"op":"validate","requestId":"v","baseRev":)" + std::to_string(base) +
                   R"(,"changes":)" + changes + "}");
    };
    const std::string k5 = R"({"monitor.k":5})", k6 = R"({"monitor.k":6,"range_g":2})";
    assert(has(validate(0, k5), R"("effect":"nextWindow")"));
    assert(has(apply("w1", 0, R"({"range_g":8})"), R"("effect":"nextCapture")"));
    assert(has(validate(1, k5), R"("effect":"nextCapture")"));
    assert(has(apply("w2", 1, k5), R"("configRev":2,"activeRev":null,"effect":"nextCapture")"));
    setup::window_boundary();
    assert(node.settings.k != 5.0f && setup::waiting() == setup::Effect::next_capture);
    assert(has(validate(2, k6), R"("effect":"nextWindow")"));
    assert(has(apply("w3", 2, k6), R"("effect":"nextWindow")"));
    setup::window_boundary();
    assert(node.settings.k == 6.0f && setup::waiting() == setup::Effect::fixed);
}

// The reply got lost: the same request gets the same answer and changes nothing more.
void a_lost_reply_gets_the_same_answer()
{
    new_node();
    const std::string request =
        R"({"op":"apply","requestId":"q7","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"monitor.k":4,"range_g":16}})";
    const std::string first = ask(request);
    const int writes = flash.writes;
    const int changed = mutations;
    for (int i = 0; i < 5; ++i) {
        assert(ask(request) == first);
    }
    // The same content, written another way, is the same request.
    assert(
        ask(R"({ "baseRev" : 0.0, "changes" : {"monitor.k":4.00,"range_g":16},"deviceId":"esp-0123456789ab", "op":"apply","requestId":"q7"})") ==
        first);
    assert(flash.writes == writes && mutations == changed && setup::revision() == 1);

    // Also after another change: the request still has its revision.
    assert(!setup::change({nullptr, std::array{setup::Change{"monitor.pre_s", 4.0}}}));
    assert(setup::revision() == 2);
    assert(has(ask(request),
               R"("ok":true,"deviceId":"esp-0123456789ab","bootId":"0a1b2c3d","configRev":1,)"));

    // Other content under the same id is a conflict, and changes nothing.
    assert(has(apply("q7", 2, R"({"monitor.k":5})"), R"("ok":false,"error":"requestIdReused")"));
    assert(setup::revision() == 2 && node.settings.k == 4.0f);
}

// Saved, then the node restarts before the reply leaves: the repetition finds the request in
// flash and gets the same revision.
void a_restart_between_saving_and_replying()
{
    new_node();
    const std::string request =
        R"({"op":"apply","requestId":"q9","deviceId":"esp-0123456789ab","baseRev":0,"preset":"rail-bogie","changes":{"monitor.k":5}})";
    const std::string lost = ask(request);
    assert(has(lost, R"("configRev":1,"activeRev":null,"effect":"nextCapture")"));
    const int writes = flash.writes;
    restart();
    assert(setup::revision() == 1 && node.range_g == 16 && node.settings.k == 5.0f);
    const std::string again = ask(request);
    assert(again == lost);  // the range still waits for a capture: the same effect
    assert(flash.writes == writes);
    // Other content under the same id is still a conflict after the restart.
    assert(has(apply("q9", 1, R"({"monitor.k":6})"), R"("error":"requestIdReused")"));

    // A later revision from another path replaces the request in flash.
    assert(!setup::change({nullptr, std::array{setup::Change{"monitor.pre_s", 4.0}}}));
    assert(node_store::wait_saved(2, 0) == nullptr);
    restart();
    assert(has(ask(request), R"("ok":false,"error":"staleRevision")"));
    assert(has(ask(request), R"("configRev":2})"));
}

// Two programs prepared their change on the same revision. Exactly one of them wins, the other
// one is told to read again. Each round runs both requests at the same time.
void parallel_changes_on_one_revision()
{
    for (int round = 0; round < 200; ++round) {
        new_node();
        assert(!setup::change({nullptr, std::array{setup::Change{"monitor.pre_s", 3.0}}}));
        const uint32_t base = setup::revision();
        setup::Service other;
        std::string replies[2];
        std::barrier start(2);
        const auto run = [&](int which) {
            setup::Service &on = which == 0 ? service : other;
            start.arrive_and_wait();
            replies[which] =
                ask(on, R"({"op":"apply","requestId":"p)" + std::to_string(which) +
                            R"(","deviceId":"esp-0123456789ab","baseRev":)" + std::to_string(base) +
                            R"(,"changes":{"monitor.k":)" + std::to_string(4 + which) + "}}");
        };
        std::thread a(run, 0);
        std::thread b(run, 1);
        a.join();
        b.join();
        const bool first = replies[0].find(R"("ok":true)") != std::string::npos;
        const bool second = replies[1].find(R"("ok":true)") != std::string::npos;
        assert(first != second);
        assert(has(replies[first ? 1 : 0], R"("error":"staleRevision")"));
        assert(setup::revision() == base + 1 && saved_revision() == base + 1);
        assert(node.settings.k == (first ? 4.0f : 5.0f));
    }

    // The same request sent twice at once: one applies it, the other gets the same answer.
    for (int round = 0; round < 50; ++round) {
        new_node();
        setup::Service other;
        std::string replies[2];
        std::barrier start(2);
        const auto run = [&](int which) {
            start.arrive_and_wait();
            replies[which] = ask(
                which == 0 ? service : other,
                R"({"op":"apply","requestId":"same","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"monitor.k":7}})");
        };
        std::thread a(run, 0);
        std::thread b(run, 1);
        a.join();
        b.join();
        assert(replies[0] == replies[1] && has(replies[0], R"("configRev":1)"));
        assert(setup::revision() == 1);
    }
}

// Requests for another node, incomplete requests and refused packages change nothing at all.
void refused_requests_have_no_side_effect()
{
    new_node();
    assert(!setup::change({nullptr, std::array{setup::Change{"monitor.pre_s", 3.0}}}));
    node_store::wait_saved(1, 0);
    const Node before = node;
    const int writes = flash.writes;
    const int changed = mutations;
    const auto unchanged = [&] {
        return flash.writes == writes && mutations == changed && setup::revision() == 1 &&
               node.settings == before.settings && node.range_g == before.range_g;
    };
    assert(
        has(apply("w1", 1, R"({"monitor.k":4})", "esp-ffffffffffff"), R"("error":"wrongDevice")"));
    for (
        const char *incomplete :
        {R"({"op":"apply","requestId":"w2","baseRev":1,"changes":{"monitor.k":4}})",
         R"({"op":"apply","requestId":"w3","deviceId":"esp-0123456789ab","changes":{"monitor.k":4}})",
         R"({"op":"apply","requestId":"w4","deviceId":"esp-0123456789ab","baseRev":null,"changes":{"monitor.k":4}})",
         R"({"op":"apply","requestId":"w5","deviceId":"esp-0123456789ab","baseRev":1.5,"changes":{"monitor.k":4}})",
         R"({"op":"apply","requestId":"w6","deviceId":"esp-0123456789ab","baseRev":4294967296,"changes":{"monitor.k":4}})",
         R"({"op":"apply","requestId":"w7","deviceId":"esp-0123456789ab","baseRev":1})"}) {
        assert(has(ask(incomplete), R"("error":"badRequest")"));
    }
    assert(unchanged());

    // One bad value refuses the whole package, and every problem is listed.
    std::string reply = apply("w8", 1, R"({"monitor.k":4,"monitor.pre_s":11,"range_g":3})");
    assert(has(reply, R"("error":"outOfRange")"));
    assert(has(reply, R"("problems":[{"field":"monitor.pre_s","error":"outOfRange")"));
    assert(has(reply, R"({"field":"range_g","error":"notAllowed")"));
    reply = apply("w9", 1, R"({"monitor.k":4,"data.mode":"monitor"})");
    assert(has(
        reply,
        R"("error":"readOnly","deviceId":"esp-0123456789ab","bootId":"0a1b2c3d","field":"data.mode")"));
    reply = ask(
        R"({"op":"apply","requestId":"w10","deviceId":"esp-0123456789ab","baseRev":1,"preset":"rail","changes":{"monitor.k":0}})");
    assert(has(reply, R"("problems":[{"field":"preset","error":"notAllowed")"));
    assert(has(reply, R"({"field":"monitor.k","error":"outOfRange")"));
    assert(has(apply("w11", 0, R"({"monitor.k":4})"), R"("error":"staleRevision")"));
    assert(unchanged());

    // A refused request is not remembered: its id can carry a corrected package.
    assert(has(apply("w8", 1, R"({"monitor.k":4})"), R"("ok":true)"));
    assert(setup::revision() == 2 && node.settings.k == 4.0f);
}

// connection.apply: both values or none, as one saved revision, and nothing but these two.
void mode_and_output_change_together()
{
    new_node();
    const auto connect = [](const std::string &id, uint32_t base, const std::string &changes) {
        return ask("{\"op\":\"connection.apply\",\"requestId\":\"" + id +
                   "\",\"deviceId\":\"esp-0123456789ab\",\"baseRev\":" + std::to_string(base) +
                   ",\"changes\":" + changes + "}");
    };
    const auto connected = [](std::string_view mode, std::string_view output) {
        return mode == node.mode && output == node.output;
    };
    const std::string both = R"({"data.mode":"monitor","data.output":"tcp"})";
    const std::string first = connect("c1", 0, both);
    assert(has(first, R"("configRev":1,"activeRev":null,"effect":"now"})"));
    assert(connected("monitor", "tcp") && setup::revision() == 1);
    // Repeated after a lost reply, and the same values again: no further revision.
    const int writes = flash.writes;
    assert(connect("c1", 0, both) == first);
    assert(has(connect("c1", 1, R"({"data.mode":"raw"})"), R"("error":"requestIdReused")"));
    assert(has(connect("c2", 1, both), R"("configRev":1,"activeRev":null,"effect":null})"));
    assert(flash.writes == writes && setup::revision() == 1);

    // Each of the two steps alone would be a conflict in one of the orders.
    assert(
        has(connect("c3", 1, R"({"data.mode":"gsvmulti","data.output":"usb"})"), R"("ok":true)"));
    assert(connected("gsvmulti", "usb"));
    assert(has(connect("c4", 2, both), R"("ok":true)"));
    assert(connected("monitor", "tcp") && setup::revision() == 3);
    restart();
    assert(connected("monitor", "tcp"));
    assert(setup::revision() == 3);

    // Refused: nothing changes.
    new_node();
    const int changed = mutations;
    const auto refused = [&](const std::string &changes, const char *error) {
        return has(connect("r1", 0, changes), error) && connected("raw", "usb") &&
               mutations == changed && setup::revision() == 0;
    };
    assert(refused(R"({"data.mode":"gsvmulti","data.output":"tcp"})", R"("error":"conflict")"));
    assert(refused(R"({"data.mode":"monitor","monitor.k":4})", R"("error":"readOnly")"));
    assert(refused(R"({"data.mode":"fast","data.output":"tcp"})", R"("error":"notAllowed")"));
    assert(has(connect("r1", 9, both), R"("error":"staleRevision")"));
    assert(has(
        ask(R"({"op":"connection.apply","requestId":"r1","baseRev":0,"changes":{"data.mode":"monitor"}})"),
        R"("error":"badRequest")"));
    assert(has(ask(R"({"op":"connection.apply","requestId":"r1","deviceId":"esp-0123456789ab",)"
                   R"("baseRev":0,"preset":"machine","changes":{"data.mode":"monitor"}})"),
               R"("error":"badRequest")"));
    node.data_port_open = true;
    assert(refused(both, R"("field":"data.mode","reason":"dataPortOpen")"));
    assert(refused(R"({"data.output":"tcp"})", R"("field":"data.output","reason":"dataPortOpen")"));
    node.data_port_open = false;
    node.queue_full = true;
    assert(refused(both, R"("reason":"queueFull")"));
    node.queue_full = false;
    ask(R"({"op":"preview.start","requestId":"p1"})");
    assert(refused(both, R"("reason":"capture")"));
}

// A range that waited for the next capture keeps waiting, with the new connection beside it.
void a_waiting_change_keeps_the_new_connection()
{
    new_node();
    node.state = capture::State::recording;
    assert(has(apply("s1", 0, R"({"range_g":8})"), R"("effect":"nextCapture")"));
    node.state = capture::State::idle;
    assert(has(
        ask(R"({"op":"connection.apply","requestId":"s2","deviceId":"esp-0123456789ab","baseRev":1,"changes":{"data.mode":"monitor"}})"),
        R"("configRev":2,"activeRev":null,"effect":"now"})"));
    assert(setup::set_point().values.mode == std::string_view("monitor"));
    assert(setup::set_point().values.range_g == 8 && node.range_g == 2);
}

// A change that is active but not in flash says so, with its revision.
void a_failed_save_is_reported()
{
    new_node();
    flash.failing = true;
    const std::string request =
        R"({"op":"apply","requestId":"f1","deviceId":"esp-0123456789ab","baseRev":0,"changes":{"monitor.k":4}})";
    const std::string reply = ask(request);
    assert(has(reply, R"("ok":false,"error":"notSaved")"));
    assert(has(reply, R"("configRev":1,"reason":"writeFailed"})"));
    assert(ask(request) == reply && setup::revision() == 1);
    flash.failing = false;
    restart();
    assert(setup::revision() == 0 && node.settings.k != 4.0f);
}

void autonomous_boot_is_opt_in_and_takes_effect_only_after_restore()
{
    new_node();
    assert(!setup::boot_autonomous());
    assert(has(ask(R"({"op":"describe","requestId":"boot-describe"})"), R"("settingsFormat":5)"));
    assert(has(ask(R"({"op":"read","requestId":"boot-read"})"),
               R"("acquisition.autostart":{"set":false)"));
    assert(has(apply("boot-bad", 0, R"({"acquisition.autostart":1})"), "wrongType"));

    // Saving the preference while monitoring takes effect immediately in read, without
    // touching the running capture or changing this boot's decision.
    node.state = capture::State::recording;
    assert(has(apply("boot-on", 0, R"({"acquisition.autostart":true})"), R"("configRev":1)"));
    assert(has(ask(R"({"op":"read","requestId":"boot-after"})"),
               R"("acquisition.autostart":{"set":true)"));
    assert(!setup::boot_autonomous() && setup::waiting() == setup::Effect::fixed);
    restart();
    assert(setup::boot_autonomous() && setup::revision() == 1);

    assert(has(apply("boot-off", 1, R"({"acquisition.autostart":false})"), R"("configRev":2)"));
    assert(setup::boot_autonomous());
    restart();
    assert(!setup::boot_autonomous() && setup::revision() == 2);
}

// A result names the newest revision that its capture uses completely, never one that waits.
void results_name_the_revision_in_use()
{
    using setup::Change;
    using setup::Effect;
    const auto change = [](std::initializer_list<Change> changes) {
        assert(!setup::change({nullptr, {changes.begin(), changes.size()}}));
    };
    const auto in_use = [](uint32_t newest, uint32_t active) {
        return setup::revision() == newest && setup::active_revision() == active;
    };
    new_node();
    change({{"range_g", 8.0}});
    assert(in_use(1, 0));  // no capture has used it yet
    node.state = capture::State::starting;
    setup::start_capture();
    node.state = capture::State::recording;
    assert(in_use(1, 1));

    // Window settings wait for the next window.
    change({{"monitor.k", 4.0}});
    assert(setup::waiting() == Effect::next_window && in_use(2, 1));
    setup::window_boundary();
    assert(node.settings.k == 4.0f && in_use(2, 2));

    // One part for the next window, one for the next capture: all of it waits, over any number
    // of windows and a further change.
    change({{"monitor.k", 5.0}, {"range_g", 4.0}});
    setup::window_boundary();
    assert(setup::waiting() == Effect::next_capture && in_use(3, 2));
    change({{"monitor.pre_s", 4.0}});
    setup::window_boundary();
    assert(node.settings.k == 4.0f && in_use(4, 2));
    // The startup setting applies at once, but the revision it belongs to is not complete.
    change({{"acquisition.autostart", true}});
    assert(in_use(5, 2));
    node.state = capture::State::idle;
    assert(in_use(5, 2));
    node.state = capture::State::starting;
    setup::start_capture();
    node.state = capture::State::recording;
    assert(node.range_g == 4 && node.settings.k == 5.0f && in_use(5, 5));

    // Changes that wait for nothing: the startup setting alone, and back to the values in use.
    change({{"acquisition.autostart", false}});
    assert(in_use(6, 6));
    change({{"range_g", 16.0}});
    assert(in_use(7, 6));
    change({{"range_g", 4.0}});
    assert(setup::waiting() == Effect::fixed && in_use(8, 8));

    // Without a capture a change is taken by the next one, and a restart starts at 0.
    node.state = capture::State::idle;
    change({{"range_g", 2.0}});
    assert(in_use(9, 8));
    assert(node_store::wait_saved(9, 0) == nullptr);
    restart();
    assert(in_use(9, 0));
}

}  // namespace

int main()
{
    results_name_the_revision_in_use();
    an_apply_is_one_saved_revision();
    a_waiting_range_holds_back_a_window_setting();
    a_lost_reply_gets_the_same_answer();
    a_restart_between_saving_and_replying();
    parallel_changes_on_one_revision();
    refused_requests_have_no_side_effect();
    mode_and_output_change_together();
    a_waiting_change_keeps_the_new_connection();
    a_failed_save_is_reported();
    autonomous_boot_is_opt_in_and_takes_effect_only_after_restore();
    std::cout << "apply tests passed\n";
    return 0;
}
