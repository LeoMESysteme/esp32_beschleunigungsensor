// Host test of capture ownership, preview sessions and the command queue of the data task.
// A small simulated node carries out the decisions of the real acquisition::Arbiter as
// main/data_stream.cpp does: it starts and stops a simulated capture and counts the frames that
// reach the data port.
#include "acquisition.hpp"

#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <optional>
#include <string>
#include <thread>
#include <vector>

#include "command_queue.hpp"

namespace {

using acquisition::Decision;
using acquisition::Owner;
using acquisition::Phase;
using acquisition::Result;
using capture::Profile;

constexpr int64_t STEP_US = 100'000;
constexpr int64_t GRACE_US = 350'000;  // classic wait after the port opens, data_stream.cpp

// The capture with what the monitor keeps: samples, learned windows and an open event.
struct Capture {
    bool running = false;
    bool stopping = false;
    Profile profile = Profile::full;
    uint64_t samples = 0;
    uint32_t learned = 0;
    uint32_t open_event = 0;  // id of the open event, 0 for none
    int starts = 0;
    int stops = 0;
};

enum class Port { none, own, joined, closing };

struct Node {
    acquisition::Arbiter arbiter;
    acquisition::Conditions conditions;
    Capture capture;
    bool port_open = false;
    bool auto_started = false;  // the classic default starts once per connection
    int64_t opened_us = 0;
    Port stream = Port::none;
    bool stalled = false;  // the program on the port takes nothing
    int frames = 0;        // measuring frames that reached the port
    int start_frames = 0;  // versioned start frames: a stream that joined or a preview
    int final_frames = 0;
    int64_t now = 0;
    std::string last_token;  // of the last preview.start that was taken

    void carry_out(const Decision &decision, bool preview_stream = false)
    {
        if (decision.capture == Decision::Capture::stop && capture.running && !capture.stopping) {
            capture.stopping = true;
            ++capture.stops;
        }
        bool started = false;
        if (decision.capture == Decision::Capture::start) {
            started = !capture.running && conditions.sensor == nullptr;
            if (started) {
                capture = {true, false, decision.profile,   0,
                           0,    0,     capture.starts + 1, capture.stops};
            }
            arbiter.started(started);
        }
        switch (decision.stream) {
            case Decision::Stream::own:
                if (started) {
                    stream = Port::own;
                    start_frames += preview_stream ? 1 : 0;
                }
                break;
            case Decision::Stream::join:
                stream = Port::joined;
                ++start_frames;
                break;
            case Decision::Stream::end:
            case Decision::Stream::abandon:
                stream = Port::closing;
                break;
            case Decision::Stream::none:
                break;
        }
    }

    void open()
    {
        port_open = true;
        auto_started = false;
        opened_us = now;
        const Decision decision = arbiter.port_opened(now);
        carry_out(decision, arbiter.stream() == acquisition::Stream::setup);
    }

    void close()
    {
        port_open = false;
        stalled = false;
        carry_out(arbiter.port_closed());
        stream = Port::none;
    }

    // The token is random on the node; here it is "tk" and the request ID.
    Result preview_start(const char *id, std::optional<Profile> wish = std::nullopt,
                         acquisition::Reply *reply = nullptr)
    {
        Decision decision;
        const std::string token = std::string("tk") + id;
        const acquisition::Reply answer =
            arbiter.preview_start(id, wish, conditions, now, token, decision);
        assert(decision.capture == Decision::Capture::none);  // it only reserves
        assert(decision.stream == Decision::Stream::none);
        if (answer.result == Result::ok) {
            last_token = answer.token.data();
        }
        if (reply != nullptr) {
            *reply = answer;
        }
        return answer.result;
    }

    // The claim line on the data port.
    bool claim(const std::string &token)
    {
        bool taken = false;
        carry_out(arbiter.claim(token, now, taken), true);
        return taken;
    }

    // The setup page opens the data port and claims the preview at once.
    void open_preview()
    {
        open();
        assert(claim(last_token));
    }

    Result preview_stop(const char *id)
    {
        Decision decision;
        const Result result = arbiter.preview_stop(id, decision).result;
        carry_out(decision);
        return result;
    }

    Result autonomous(bool on)
    {
        Decision decision;
        const Result result = on ? arbiter.autonomous_start(conditions, decision).result
                                 : arbiter.autonomous_stop(decision).result;
        carry_out(decision);
        return result;
    }

    // Time passes as in the data task loop: the capture measures, the port takes frames, a
    // stopped capture ends with its final STATUS, and a released capture is reported.
    void run(int64_t duration_us)
    {
        for (const int64_t end = now + duration_us; now < end;) {
            now += STEP_US;
            if (capture.running && !capture.stopping) {
                capture.samples += 2667;
                if (now % 1'000'000 == 0) {
                    ++capture.learned;
                }
            }
            const bool live = stream == Port::own || stream == Port::joined;
            if (live && port_open && !stalled) {
                ++frames;
            }
            if (arbiter.stream() == acquisition::Stream::setup && live) {
                carry_out(arbiter.preview_output(stalled, live && !stalled, now));
            }
            if (capture.running && capture.stopping) {
                if (stream == Port::own || stream == Port::joined) {
                    ++final_frames;
                }
                stream = stream == Port::none ? Port::none : Port::closing;
                capture.running = capture.stopping = false;
                arbiter.finished();
            }
            if (stream == Port::closing) {
                stream = Port::none;
            }
            carry_out(arbiter.tick(now), true);
            if (port_open && !auto_started && arbiter.stream() == acquisition::Stream::classic &&
                !arbiter.live() && now - opened_us >= GRACE_US) {
                // Waits while an earlier capture still ends, as RawStream does.
                const Decision decision = arbiter.classic_session(conditions.mode_profile);
                auto_started = decision.capture != Decision::Capture::none ||
                               decision.stream != Decision::Stream::none;
                carry_out(decision);
            }
        }
    }

    uint32_t epoch() const
    {
        return arbiter.snapshot().epoch;
    }
};

// ---- Classic programs, exactly as before --------------------------------------------------

void a_classic_program_starts_and_ends_its_capture()
{
    Node node;
    node.open();
    node.run(300'000);
    assert(node.capture.starts == 0);  // the program may still choose a profile
    node.run(100'000);
    assert(node.capture.starts == 1 && node.capture.profile == Profile::full);
    assert(node.arbiter.snapshot().owner == Owner::classic && node.epoch() == 1);
    assert(node.start_frames == 0);  // no versioned start: the old stream
    node.run(1'000'000);
    assert(node.frames > 0);
    node.close();
    assert(node.capture.stops == 1);
    node.run(STEP_US);
    assert(!node.capture.running && node.arbiter.snapshot().owner == Owner::none);
    // A reconnect starts a new capture with a new epoch.
    node.open();
    node.run(1'000'000);
    assert(node.capture.starts == 2 && node.epoch() == 2);
    // STOP ends it, the port stays open and START begins the next one.
    node.carry_out(node.arbiter.classic_stop());
    node.run(STEP_US);
    assert(!node.capture.running && node.final_frames == 1);
    node.carry_out(node.arbiter.classic_session(Profile::monitoring));
    assert(node.capture.running && node.capture.profile == Profile::monitoring);
    assert(node.epoch() == 3 && node.start_frames == 0);
}

void a_classic_program_holds_the_port_against_a_preview()
{
    Node node;
    node.open();
    acquisition::Reply reply;
    assert(node.preview_start("p1", std::nullopt, &reply) == Result::busy);
    assert(reply.owner == Owner::classic && std::strcmp(reply.next, "wait") == 0);
    node.run(1'000'000);
    assert(node.preview_start("p1", std::nullopt, &reply) == Result::busy);
    assert(node.capture.starts == 1 && node.arbiter.snapshot().preview == Phase::none);
}

// ---- Preview from idle ----------------------------------------------------------------------

void without_a_preview_no_data_flows()
{
    Node node;
    // describe, read and status reach the arbiter not at all; time passes.
    node.run(5'000'000);
    assert(node.capture.starts == 0 && node.frames == 0 && node.epoch() == 0);
    const acquisition::Snapshot snapshot = node.arbiter.snapshot();
    assert(snapshot.owner == Owner::none && snapshot.preview == Phase::none);
}

void a_preview_starts_its_own_capture_when_it_is_claimed()
{
    Node node;
    node.conditions.mode_profile = Profile::monitoring;
    assert(node.preview_start("p1") == Result::ok);
    assert(node.arbiter.snapshot().preview == Phase::reserved);
    assert(node.capture.starts == 0);  // nothing measures before the port opens
    node.run(2'000'000);
    assert(node.frames == 0);
    node.open_preview();
    // At once on the claim, without the wait of a classic program.
    assert(node.capture.starts == 1 && node.capture.profile == Profile::monitoring);
    assert(node.stream == Port::own && node.start_frames == 1 && node.epoch() == 1);
    const acquisition::Snapshot snapshot = node.arbiter.snapshot();
    assert(snapshot.owner == Owner::preview && snapshot.preview == Phase::streaming);
    assert(!snapshot.preview_shared);
    node.run(1'000'000);
    assert(node.frames > 0);
    // A wish for another profile starts that one.
    Node full;
    assert(full.preview_start("p2", Profile::full) == Result::ok);
    full.open_preview();
    assert(full.capture.profile == Profile::full);
}

void a_double_start_repeats_and_another_one_is_busy()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    assert(node.preview_start("p1") == Result::ok);  // a lost reply, asked again
    assert(node.capture.starts == 1 && node.epoch() == 1);
    acquisition::Reply reply;
    assert(node.preview_start("p2", std::nullopt, &reply) == Result::busy);
    assert(reply.owner == Owner::preview && std::strcmp(reply.next, "wait") == 0);
    assert(node.capture.running && node.capture.stops == 0);
}

void only_the_owner_stops_a_preview()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    node.run(1'000'000);
    assert(node.preview_stop("other") == Result::not_owner);
    assert(node.capture.running && node.capture.stops == 0);
    assert(node.arbiter.snapshot().preview == Phase::streaming);
    assert(node.preview_stop("p1") == Result::ok);
    node.run(STEP_US);
    assert(!node.capture.running && node.final_frames == 1);
    assert(node.arbiter.snapshot().preview == Phase::none);
    // Stopping again is fine: the reply may have been lost.
    assert(node.preview_stop("p1") == Result::ok);
    // The port stays open for the setup: no classic capture starts on it.
    const int frames = node.frames;
    node.run(2'000'000);
    assert(node.capture.starts == 1 && node.frames == frames);
    // A new preview on the same port needs its own claim; the old token claims nothing.
    assert(node.preview_start("p3") == Result::ok);
    // Time alone does not claim it, although the port is still the one of the setup.
    node.run(1'000'000);
    assert(node.capture.starts == 1 && node.arbiter.snapshot().preview == Phase::reserved);
    assert(!node.claim("tkp1"));
    assert(node.claim(node.last_token));
    assert(node.capture.starts == 2 && node.epoch() == 2 && node.start_frames == 2);
}

void closing_the_old_port_keeps_a_new_reservation()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    assert(node.preview_stop("p1") == Result::ok);
    node.run(STEP_US);
    assert(node.preview_start("p2") == Result::ok);
    node.close();
    assert(node.arbiter.snapshot().preview == Phase::reserved);
    node.open_preview();
    assert(node.capture.starts == 2 && node.arbiter.snapshot().preview == Phase::streaming);
    // A claimed preview still ends with its port.
    node.close();
    assert(node.arbiter.snapshot().preview == Phase::none && node.capture.stops == 2);
}

// ---- The autonomous detection after a capture error ----------------------------------------

void the_detection_starts_again_after_an_error()
{
    constexpr int64_t second = 1'000'000;
    acquisition::Arbiter arbiter;
    acquisition::Conditions now;
    Decision decision;
    int64_t time = 0;
    bool tried = false;
    assert(arbiter.autonomous_start(now, decision).result == Result::ok);
    arbiter.started(true);
    // The wait doubles from 1 s to 60 s while the capture keeps failing.
    for (const int64_t wait : {1, 2, 4, 8, 16, 32, 60, 60}) {
        arbiter.finished("FIFO overrun");
        assert(arbiter.restarting() && arbiter.snapshot().owner == Owner::none);
        assert(arbiter.restart(now, time, tried).capture == Decision::Capture::none && !tried);
        time += wait * second - 1;
        assert(arbiter.restart(now, time, tried).capture == Decision::Capture::none && !tried);
        time += 1;
        decision = arbiter.restart(now, time, tried);
        assert(tried && decision.capture == Decision::Capture::start);
        assert(decision.profile == Profile::monitoring);
        arbiter.started(true);
        assert(!arbiter.restarting() && arbiter.snapshot().owner == Owner::autonomous);
    }
    const acquisition::Snapshot snapshot = arbiter.snapshot();
    assert(snapshot.errors == 8 && std::strcmp(snapshot.last_error, "FIFO overrun") == 0);
    // A capture that ran for a minute begins with the short wait again.
    arbiter.tick(time);
    time += acquisition::restart_max_us;
    arbiter.tick(time);
    arbiter.finished("SPI error");
    arbiter.restart(now, time, tried);
    arbiter.restart(now, time + second, tried);
    assert(tried && !arbiter.restarting());
    // A start the capture refuses is tried again.
    arbiter.started(false);
    assert(arbiter.restarting());
    // So is one the node does not allow at the moment.
    now.sensor = "sensorNotReady";
    arbiter.restart(now, time, tried);
    time += 60 * second;
    assert(arbiter.restart(now, time, tried).capture == Decision::Capture::none && tried);
    assert(arbiter.restarting());
    // An explicit stop ends it for good.
    assert(arbiter.autonomous_stop(decision).result == Result::ok && !arbiter.restarting());
}

void only_an_error_of_the_detection_starts_it_again()
{
    Decision decision;
    // Stopped on request.
    acquisition::Arbiter stopped;
    stopped.autonomous_start({}, decision);
    stopped.started(true);
    stopped.autonomous_stop(decision);
    stopped.finished("no sensor data");
    assert(!stopped.restarting() && stopped.snapshot().errors == 0);
    // The capture of a program.
    acquisition::Arbiter classic;
    classic.port_opened(0);
    classic.classic_session(Profile::full);
    classic.started(true);
    classic.finished("FIFO overrun");
    assert(!classic.restarting() && classic.snapshot().errors == 0);
    // A capture of a program delays the start until it has ended. The wait does not grow.
    for (const Profile profile : {Profile::full, Profile::monitoring}) {
        acquisition::Arbiter arbiter;
        arbiter.autonomous_start({}, decision);
        arbiter.started(true);
        arbiter.finished("FIFO overrun");
        arbiter.port_opened(0);
        arbiter.classic_session(profile);
        arbiter.started(true);
        bool tried = false;
        arbiter.restart({}, 0, tried);
        constexpr int64_t second = 1'000'000;
        for (int i = 1; i <= 200; ++i) {
            assert(arbiter.restart({}, i * second, tried).capture == Decision::Capture::none);
            assert(!tried && arbiter.restarting() && arbiter.snapshot().owner == Owner::classic);
        }
        arbiter.classic_stop();
        arbiter.finished();
        assert(arbiter.restart({}, 201 * second, tried).capture == Decision::Capture::start);
        assert(tried && arbiter.snapshot().owner == Owner::autonomous);
    }
}

void gsvmulti_mode_delays_the_start_without_a_longer_wait()
{
    constexpr int64_t second = 1'000'000;
    acquisition::Arbiter arbiter;
    Decision decision;
    bool tried = false;
    arbiter.autonomous_start({}, decision);
    arbiter.started(true);
    arbiter.finished("FIFO overrun");
    for (int i = 0; i < 100; ++i) {
        arbiter.restart({.gsvmulti = true}, i * second, tried);
        assert(!tried && arbiter.restarting());
    }
    assert(arbiter.restart({}, 101 * second, tried).capture == Decision::Capture::start && tried);
}

// ---- The claim ----------------------------------------------------------------------------

void a_connection_without_the_token_stays_a_classic_program()
{
    Node node;
    acquisition::Reply reply;
    assert(node.preview_start("p1", std::nullopt, &reply) == Result::ok);
    assert(std::string(reply.token.data()) == "tkp1");
    // Another program opens the port during the reservation: a classic program, as before.
    node.open();
    assert(!node.claim("tkp2") && !node.claim(""));  // a wrong or empty token changes nothing
    node.run(GRACE_US + STEP_US);
    assert(node.capture.starts == 1 && node.arbiter.snapshot().owner == Owner::classic);
    assert(node.start_frames == 0 && node.stream == Port::own);
    // Its STOP works; the reservation does not take its session, not even with the token.
    assert(!node.claim("tkp1"));
    node.carry_out(node.arbiter.classic_stop());
    node.run(STEP_US);
    assert(!node.capture.running && node.final_frames == 1);
    node.close();
    // The reservation still expires after 10 s from preview.start.
    node.run(acquisition::reservation_us);
    assert(node.arbiter.snapshot().preview == Phase::none);
    node.open();
    assert(!node.claim("tkp1"));
}

void a_claim_waits_for_the_capture_that_still_stops()
{
    // A program took the port during the reservation and leaves; its capture stops while the
    // setup page opens the port and claims at once.
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open();
    node.run(GRACE_US + STEP_US);
    assert(node.arbiter.snapshot().owner == Owner::classic);
    node.port_open = false;
    node.carry_out(node.arbiter.port_closed());
    assert(node.capture.stopping);
    node.open();
    assert(node.claim(node.last_token));
    assert(node.capture.starts == 1 && node.arbiter.snapshot().preview == Phase::reserved);
    node.run(2 * STEP_US);  // the capture ends and is released, then the preview begins
    assert(node.capture.starts == 2 && node.capture.running && node.epoch() == 2);
    assert(node.arbiter.snapshot().owner == Owner::preview);
    assert(node.arbiter.snapshot().preview == Phase::streaming);
}

void a_claim_does_not_take_a_capture_in_another_profile()
{
    // The detection took over a monitoring capture during a full-rate reservation.
    Node node;
    node.conditions.mode_profile = Profile::monitoring;
    assert(node.preview_start("p1", Profile::full) == Result::ok);
    node.open();
    node.run(GRACE_US + STEP_US);  // no claim: a classic monitoring program
    assert(node.autonomous(true) == Result::ok);
    node.close();
    node.open();
    assert(!node.claim(node.last_token));
    assert(node.arbiter.snapshot().owner == Owner::autonomous && node.capture.starts == 1);
}

void closing_the_port_ends_the_preview_and_its_capture()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    node.run(1'000'000);
    node.close();
    assert(node.capture.stops == 1);
    node.run(STEP_US);
    assert(!node.capture.running && node.arbiter.snapshot().preview == Phase::none);
    assert(node.arbiter.snapshot().owner == Owner::none);
    // Without a new reservation the port is classic again.
    node.open();
    node.run(GRACE_US + STEP_US);
    assert(node.capture.starts == 2 && node.arbiter.snapshot().owner == Owner::classic);
    assert(node.start_frames == 1);
}

void an_unused_reservation_expires()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.run(acquisition::reservation_us - STEP_US);
    assert(node.arbiter.snapshot().preview == Phase::reserved);
    node.run(2 * STEP_US);
    assert(node.arbiter.snapshot().preview == Phase::none && node.capture.starts == 0);
    // No lasting lock: another client can start a preview.
    assert(node.preview_start("p2") == Result::ok);
}

void a_stalled_preview_ends_and_is_counted()
{
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    node.run(1'000'000);
    node.stalled = true;
    node.arbiter.lost(3);
    node.run(acquisition::stall_us - STEP_US);
    assert(node.capture.running && node.arbiter.snapshot().preview == Phase::streaming);
    node.run(2 * STEP_US);
    const acquisition::Snapshot snapshot = node.arbiter.snapshot();
    assert(snapshot.preview == Phase::none && snapshot.previews_stalled == 1);
    assert(snapshot.preview_losses == 3);
    assert(!node.capture.running && node.capture.stops == 1);
}

void a_preview_is_refused_when_the_node_cannot_measure()
{
    const auto refused = [](acquisition::Conditions conditions, const char *reason) {
        Node node;
        node.conditions = conditions;
        acquisition::Reply reply;
        assert(node.preview_start("p1", std::nullopt, &reply) == Result::unavailable);
        assert(std::strcmp(reply.reason, reason) == 0);
        assert(node.arbiter.snapshot().preview == Phase::none);
    };
    refused({false, nullptr, false, false, Profile::full}, "restoring");
    refused({true, "sensorNotDetected", false, false, Profile::full}, "sensorNotDetected");
    refused({true, nullptr, true, false, Profile::full}, "gsvmulti");
    refused({true, nullptr, false, true, Profile::full}, "tcpOutput");
    // A sensor that fails at the start ends the preview.
    Node node;
    assert(node.preview_start("p1") == Result::ok);
    node.conditions.sensor = "sensorFailed";
    node.open_preview();
    assert(!node.capture.running && node.arbiter.snapshot().preview == Phase::none);
    assert(node.epoch() == 0);
}

// ---- During autonomous detection ----------------------------------------------------------

Node autonomous()
{
    Node node;
    node.conditions.mode_profile = Profile::monitoring;
    assert(node.autonomous(true) == Result::ok);
    assert(node.capture.running && node.capture.profile == Profile::monitoring);
    node.run(30'000'000);
    node.capture.open_event = 7;  // an event that is still open
    return node;
}

void the_autonomous_capture_runs_without_anyone_on_the_port()
{
    Node node;
    node.conditions.mode_profile = Profile::full;  // monitoring regardless of data.mode
    assert(node.autonomous(true) == Result::ok);
    assert(node.capture.profile == Profile::monitoring && node.epoch() == 1);
    assert(node.autonomous(true) == Result::ok && node.capture.starts == 1);
    node.run(10'000'000);
    assert(node.capture.running && node.frames == 0 && node.capture.learned == 10);
    assert(node.arbiter.snapshot().owner == Owner::autonomous);
    // Only an explicit stop ends it.
    assert(node.autonomous(false) == Result::ok);
    node.run(STEP_US);
    assert(!node.capture.running && node.arbiter.snapshot().owner == Owner::none);
    assert(node.autonomous(false) == Result::ok);
    // A new start is a new epoch, also in the same boot.
    assert(node.autonomous(true) == Result::ok && node.epoch() == 2);
}

void a_preview_joins_the_autonomous_capture_and_leaves_it_alone()
{
    Node node = autonomous();
    const uint64_t samples = node.capture.samples;
    const uint32_t learned = node.capture.learned;
    const uint32_t epoch = node.epoch();
    acquisition::Reply reply;
    assert(node.preview_start("p1", std::nullopt, &reply) == Result::ok);
    assert(node.arbiter.snapshot().preview_shared);
    node.open_preview();
    assert(node.stream == Port::joined && node.start_frames == 1);
    assert(node.arbiter.snapshot().preview_profile == Profile::monitoring);
    node.run(3'000'000);
    assert(node.frames > 0);
    assert(node.preview_start("p1") == Result::ok);  // repeated
    assert(node.preview_stop("p1") == Result::ok);
    node.run(3'000'000);
    // The same capture: no restart, the samples went on, learned windows and event stayed.
    assert(node.capture.starts == 1 && node.capture.stops == 0 && node.epoch() == epoch);
    assert(node.capture.samples > samples && node.capture.learned > learned);
    assert(node.capture.open_event == 7 && node.final_frames == 0);
    assert(node.arbiter.snapshot().owner == Owner::autonomous);
}

void an_incompatible_wish_names_the_owner_and_what_is_allowed()
{
    Node node = autonomous();
    acquisition::Reply reply;
    assert(node.preview_start("p1", Profile::full, &reply) == Result::busy);
    assert(reply.owner == Owner::autonomous && std::strcmp(reply.next, "preview.start") == 0);
    assert(reply.profile == Profile::monitoring);
    assert(node.preview_start("p1", Profile::monitoring) == Result::ok);
    // Another client meanwhile: busy, the preview keeps going.
    assert(node.preview_start("p2", std::nullopt, &reply) == Result::busy);
    assert(reply.owner == Owner::preview);
    assert(node.preview_stop("p2") == Result::not_owner);
    assert(node.arbiter.snapshot().preview == Phase::reserved);
}

void losing_or_stalling_a_preview_keeps_the_autonomous_capture()
{
    Node node = autonomous();
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    node.run(1'000'000);
    node.close();  // abort
    node.run(1'000'000);
    assert(node.capture.running && node.capture.stops == 0);
    assert(node.arbiter.snapshot().preview == Phase::none);
    // Reconnect: a new preview joins the same capture with a new start frame, same epoch.
    assert(node.preview_start("p2") == Result::ok);
    node.open_preview();
    assert(node.stream == Port::joined && node.start_frames == 2 && node.epoch() == 1);
    node.stalled = true;
    node.run(acquisition::stall_us + STEP_US);
    assert(node.arbiter.snapshot().previews_stalled == 1 && node.stream == Port::none);
    assert(node.capture.running && node.capture.stops == 0 && node.capture.open_event == 7);
    assert(node.capture.starts == 1);
}

void a_claim_does_not_turn_a_joined_program_into_the_preview()
{
    Node node = autonomous();
    assert(node.preview_start("p1") == Result::ok);
    node.open();
    node.run(GRACE_US + STEP_US);  // a classic program joins the autonomous capture
    assert(node.stream == Port::joined && node.arbiter.stream() == acquisition::Stream::classic);
    assert(!node.claim(node.last_token));
    assert(node.arbiter.stream() == acquisition::Stream::classic);
    assert(node.arbiter.snapshot().preview == Phase::reserved);
}

void a_classic_program_joins_the_autonomous_capture()
{
    Node node = autonomous();
    node.open();
    node.run(GRACE_US + STEP_US);
    // The program gets the running capture with a versioned start, and starts nothing.
    assert(node.stream == Port::joined && node.start_frames == 1 && node.capture.starts == 1);
    node.run(1'000'000);
    node.close();  // a network outage
    node.run(1'000'000);
    assert(node.capture.running && node.capture.stops == 0 && node.capture.open_event == 7);
    node.open();  // reconnect
    node.run(GRACE_US + STEP_US);
    assert(node.stream == Port::joined && node.start_frames == 2 && node.epoch() == 1);
    // STOP of a joined program ends only its stream: the data task sends a final STATUS.
    const Decision stop = node.arbiter.classic_stop();
    assert(stop.capture == Decision::Capture::none && stop.stream == Decision::Stream::end);
}

void stopping_the_autonomous_detection_hands_the_capture_to_the_preview()
{
    Node node = autonomous();
    assert(node.preview_start("p1") == Result::ok);
    node.open_preview();
    assert(node.autonomous(false) == Result::ok);
    // The preview goes on with the same capture, now its own.
    assert(node.capture.running && node.capture.stops == 0 && node.epoch() == 1);
    const acquisition::Snapshot snapshot = node.arbiter.snapshot();
    assert(snapshot.owner == Owner::preview && !snapshot.preview_shared);
    node.close();
    node.run(STEP_US);
    assert(!node.capture.running && node.capture.stops == 1);
}

void the_autonomous_detection_takes_over_a_monitoring_capture()
{
    Node node;
    node.conditions.mode_profile = Profile::monitoring;
    node.open();
    node.run(GRACE_US + STEP_US);
    assert(node.arbiter.snapshot().owner == Owner::classic);
    assert(node.autonomous(true) == Result::ok);
    assert(node.capture.starts == 1 && node.epoch() == 1);
    assert(node.arbiter.snapshot().owner == Owner::autonomous && !node.arbiter.stream_owns());
    node.close();
    node.run(1'000'000);
    assert(node.capture.running && node.capture.stops == 0);
    // A full-rate capture cannot be taken over: its raw ring needs a reader.
    Node full;
    full.open();
    full.run(GRACE_US + STEP_US);
    Decision decision;
    const acquisition::Reply reply = full.arbiter.autonomous_start(full.conditions, decision);
    assert(reply.result == Result::busy && reply.owner == Owner::classic);
    assert(decision.capture == Decision::Capture::none);
}

// ---- GSVmulti ------------------------------------------------------------------------------

void a_gsvmulti_capture_has_an_owner_and_an_epoch()
{
    Node node;
    node.conditions.gsvmulti = true;
    node.arbiter.gsvmulti_started();  // shell stream on
    acquisition::Snapshot snapshot = node.arbiter.snapshot();
    assert(snapshot.owner == Owner::gsvmulti && snapshot.running && snapshot.epoch == 1);
    assert(std::strcmp(acquisition::name(Owner::gsvmulti), "gsvmulti") == 0);
    // Nothing else takes or joins it.
    acquisition::Reply reply;
    assert(node.preview_start("p1", std::nullopt, &reply) == Result::unavailable);
    assert(node.autonomous(true) == Result::unavailable);
    node.conditions.gsvmulti = false;  // as if the mode changed under it
    Decision decision;
    reply = node.arbiter.autonomous_start(node.conditions, decision);
    assert(reply.result == Result::busy && reply.owner == Owner::gsvmulti);
    assert(decision.capture == Decision::Capture::none);
    // stream off: the capture ends and is released.
    node.arbiter.finished();
    snapshot = node.arbiter.snapshot();
    assert(snapshot.owner == Owner::none && !snapshot.running && snapshot.epoch == 1);
    assert(node.autonomous(true) == Result::ok && node.epoch() == 2);
}

// ---- Command queue --------------------------------------------------------------------------

struct Request {
    int value;
};
struct Answer {
    int value;
};

void the_queue_is_bounded_and_answers_by_ticket()
{
    CommandQueue<Request, Answer, 4> queue;
    std::vector<uint32_t> tickets(5);
    for (int i = 0; i < 4; ++i) {
        assert(queue.submit({i}, tickets[i]));
    }
    assert(!queue.submit({4}, tickets[4]));  // full: the caller says busy
    uint32_t ticket = 0;
    Request request{};
    assert(queue.next(ticket, request) && request.value == 0 && ticket == tickets[0]);
    assert(queue.next(ticket, request) && request.value == 1);
    Answer answer{};
    assert(!queue.collect(tickets[0], answer));  // not answered yet
    queue.answer(tickets[1], {11});
    queue.answer(tickets[0], {10});
    assert(queue.collect(tickets[1], answer) && answer.value == 11);
    assert(queue.collect(tickets[0], answer) && answer.value == 10);
    assert(!queue.collect(tickets[0], answer));  // collected once
    assert(queue.submit({5}, tickets[4]));
    // The oldest waiting request comes first, also after a slot was reused.
    assert(queue.next(ticket, request) && request.value == 2);
    assert(queue.next(ticket, request) && request.value == 3);
    assert(queue.next(ticket, request) && request.value == 5);
    assert(!queue.next(ticket, request));
}

void replies_never_mix_between_tasks()
{
    CommandQueue<Request, Answer, 4> queue;
    std::atomic<bool> done{false};
    std::thread server([&] {
        uint32_t ticket = 0;
        Request request{};
        while (!done) {
            while (queue.next(ticket, request)) {
                queue.answer(ticket, {request.value * 2});
            }
            std::this_thread::yield();
        }
    });
    std::vector<std::thread> callers;
    std::atomic<int> wrong{0};
    for (int caller = 0; caller < 6; ++caller) {
        callers.emplace_back([&, caller] {
            for (int i = 0; i < 300; ++i) {
                const int value = caller * 1000 + i;
                uint32_t ticket = 0;
                while (!queue.submit({value}, ticket)) {
                    std::this_thread::yield();
                }
                Answer answer{};
                while (!queue.collect(ticket, answer)) {
                    std::this_thread::yield();
                }
                wrong += answer.value != value * 2 ? 1 : 0;
            }
        });
    }
    for (std::thread &caller : callers) {
        caller.join();
    }
    done = true;
    server.join();
    assert(wrong == 0 && queue.used() == 0);
}

}  // namespace

int main()
{
    {
        acquisition::Arbiter arbiter;
        assert(arbiter.after_restore({.ready = false}, true).capture ==
               acquisition::Decision::Capture::none);
        assert(arbiter.boot_pending());
        const auto start = arbiter.after_restore({}, true);
        assert(start.capture == acquisition::Decision::Capture::start);
        assert(start.profile == capture::Profile::monitoring);
        assert(start.stream == acquisition::Decision::Stream::none);
        arbiter.started(true);
        assert(arbiter.snapshot().owner == acquisition::Owner::autonomous);
        assert(arbiter.snapshot().epoch == 1);
        acquisition::Decision stop;
        assert(arbiter.autonomous_stop(stop).result == acquisition::Result::ok);
        arbiter.finished();
        assert(!arbiter.boot_pending());
        assert(arbiter.after_restore({}, true).capture == acquisition::Decision::Capture::none);
        assert(arbiter.snapshot().owner == acquisition::Owner::none);
    }
    {
        acquisition::Arbiter arbiter;
        assert(arbiter.after_restore({}, false).capture == acquisition::Decision::Capture::none);
        assert(!arbiter.boot_pending());
        assert(arbiter.after_restore({}, true).capture == acquisition::Decision::Capture::none);
        assert(arbiter.snapshot().epoch == 0);
    }
    for (const acquisition::Conditions now :
         {acquisition::Conditions{.sensor = "sensorNotDetected"},
          acquisition::Conditions{.gsvmulti = true}}) {
        acquisition::Arbiter arbiter;
        acquisition::Reply reply;
        assert(arbiter.after_restore(now, true, &reply).capture ==
               acquisition::Decision::Capture::none);
        assert(reply.result == acquisition::Result::unavailable && reply.reason != nullptr);
        assert(!arbiter.boot_pending() && arbiter.snapshot().owner == acquisition::Owner::none);
    }
    {
        // A sensor that is still initialising delays an enabled start instead of dropping it.
        acquisition::Arbiter arbiter;
        const acquisition::Conditions initialising{.sensor = "sensorInitialising"};
        assert(arbiter.after_restore(initialising, true).capture ==
               acquisition::Decision::Capture::none);
        assert(arbiter.boot_pending());
        acquisition::Reply reply;
        reply.result = acquisition::Result::busy;
        assert(arbiter.after_restore({}, true, &reply).capture ==
               acquisition::Decision::Capture::start);
        assert(reply.result == acquisition::Result::ok && !arbiter.boot_pending());
    }
    {
        // Without the opt-in there is nothing to wait for.
        acquisition::Arbiter arbiter;
        assert(arbiter.after_restore({.sensor = "sensorInitialising"}, false).capture ==
               acquisition::Decision::Capture::none);
        assert(!arbiter.boot_pending());
    }
    closing_the_old_port_keeps_a_new_reservation();
    the_detection_starts_again_after_an_error();
    only_an_error_of_the_detection_starts_it_again();
    gsvmulti_mode_delays_the_start_without_a_longer_wait();
    a_classic_program_starts_and_ends_its_capture();
    a_classic_program_holds_the_port_against_a_preview();
    without_a_preview_no_data_flows();
    a_preview_starts_its_own_capture_when_it_is_claimed();
    a_double_start_repeats_and_another_one_is_busy();
    only_the_owner_stops_a_preview();
    closing_the_port_ends_the_preview_and_its_capture();
    an_unused_reservation_expires();
    a_connection_without_the_token_stays_a_classic_program();
    a_claim_waits_for_the_capture_that_still_stops();
    a_claim_does_not_turn_a_joined_program_into_the_preview();
    a_claim_does_not_take_a_capture_in_another_profile();
    a_stalled_preview_ends_and_is_counted();
    a_preview_is_refused_when_the_node_cannot_measure();
    the_autonomous_capture_runs_without_anyone_on_the_port();
    a_preview_joins_the_autonomous_capture_and_leaves_it_alone();
    an_incompatible_wish_names_the_owner_and_what_is_allowed();
    losing_or_stalling_a_preview_keeps_the_autonomous_capture();
    a_classic_program_joins_the_autonomous_capture();
    stopping_the_autonomous_detection_hands_the_capture_to_the_preview();
    the_autonomous_detection_takes_over_a_monitoring_capture();
    a_gsvmulti_capture_has_an_owner_and_an_epoch();
    the_queue_is_bounded_and_answers_by_ticket();
    replies_never_mix_between_tasks();
    std::puts("preview session tests passed");
    return 0;
}
