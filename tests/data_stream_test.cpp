// Host test of the data task: the real data_stream::run() (main/data_stream.cpp) with the real
// stream, arbiter and command queue, and a simulated capture. It covers what the task itself
// decides: the restore at boot, the saved autonomous start, the restart after a capture error and
// the requests of other tasks.
#include "data_stream.hpp"

#include <atomic>
#include <cassert>
#include <functional>
#include <limits>
#include <string_view>
#include <thread>
#include <vector>

#include "acquisition.hpp"
#include "freertos/task.h"
#include "scenarios.hpp"
#include "setting_commands.hpp"
#include "setup_changes.hpp"
#include "setup_validation.hpp"
#include "simulated_capture.hpp"
#include "tcp_port.hpp"

// ---- The rest of the node -----------------------------------------------------------------

namespace {
bool restored;         // setup::ready()
bool saved_autostart;  // the saved startup preference
FakePort usb;
FakePort tcp;
}  // namespace

namespace setup {
bool ready()
{
    return restored;
}
bool boot_autonomous()
{
    return saved_autostart;
}
Problem change(const Proposal &)
{
    return {};
}
}  // namespace setup

namespace setting_commands {
Data data_port(std::string_view, setup::Change &)
{
    return Data::other;
}
}  // namespace setting_commands

namespace transport::tcp {
Port &port()
{
    return ::tcp;
}
void poll(bool) {}
}  // namespace transport::tcp

// Used by the settings table only.
namespace capture {
uint8_t requested_range()
{
    return 2;
}
}  // namespace capture
namespace processing {
uint32_t requested_spectrum_interval()
{
    return 1;
}
}  // namespace processing
namespace monitor {
Settings default_settings()
{
    return {};
}
Settings settings()
{
    return {};
}
}  // namespace monitor

// ---- The test drives the data task --------------------------------------------------------

namespace {

using acquisition::Owner;
using acquisition::Result;
using data_stream::Command;

// One step of a scenario. The data task runs one pass, or several while bytes go out, between two
// calls. False repeats the step in the next pass.
using Step = std::function<bool()>;
using Steps = std::vector<Step>;

void run(Steps steps)
{
    sim::node = {};
    host_time_us = 1'000'000'000;  // a whole number of ticks
    size_t at = 0;
    host_task::run_loop(data_stream::run, &usb, [&] {
        if (at == steps.size()) {
            host_task::stop();
        }
        at += steps[at]() ? 1 : 0;
    });
    assert(at == steps.size());
}

// Lets the node run, in passes of 1 ms.
Step wait(int64_t duration_us)
{
    return [duration_us, end = int64_t{-1}]() mutable {
        end = end < 0 ? host_time_us + duration_us : end;
        if (host_time_us >= end) {
            return true;
        }
        host_time_us += 1000;
        if (host_time_us % sim::TICK_US == 0) {
            sim::tick();
        }
        return false;
    };
}

Step check(std::function<void()> test)
{
    return [test = std::move(test)] {
        test();
        return true;
    };
}

// A request of another task. It waits for its reply in a thread, as a task does, while the data
// task goes on. The time stands still meanwhile.
template <typename Reply>
Step ask(std::function<Reply()> request, std::function<void(const Reply &)> test)
{
    struct Call {
        std::atomic<bool> done{false};
        Reply reply{};
        std::thread thread;
    };
    return [request, test, call = std::shared_ptr<Call>()]() mutable {
        if (!call) {
            call = std::make_shared<Call>();
            call->thread = std::thread([call = call.get(), request] {
                call->reply = request();
                call->done = true;
            });
        }
        if (!call->done) {
            std::this_thread::yield();
            return false;
        }
        call->thread.join();
        test(call->reply);
        return true;
    };
}

Step control(Command command, std::string_view expected)
{
    return ask<const char *>([command] { return data_stream::control(command); },
                             [expected](const char *const &reply) {
                                 if (expected != reply) {
                                     std::printf("reply: %s\n", reply);
                                 }
                                 assert(expected == reply);
                             });
}

// Mode and output together. `expected`: why it is refused, "" when it is taken.
Step connect(std::string_view mode, std::string_view output, std::string_view expected = {})
{
    return ask<const char *>([mode, output] { return data_stream::connect(mode, output); },
                             [expected](const char *const &reason) {
                                 assert(expected == (reason != nullptr ? reason : ""));
                             });
}

Step connected(std::string_view mode, std::string_view output)
{
    return check([mode, output] {
        assert(mode == data_stream::mode_name() && output == data_stream::output_name());
    });
}

Step autonomous(bool on, Result expected, std::string_view reason = {})
{
    return ask<acquisition::Reply>(
        [on] { return data_stream::autonomous(on); },
        [expected, reason](const acquisition::Reply &reply) {
            assert(reply.result == expected);
            assert(reason == (reply.reason != nullptr ? reply.reason : ""));
        });
}

Step ended(Owner owner, uint32_t waited_ms)
{
    return ask<acquisition::Snapshot>(
        [waited_ms] {
            const TickType_t before = host_task::delayed;
            const acquisition::Snapshot state = data_stream::autonomous_ended();
            assert(host_task::delayed - before == pdMS_TO_TICKS(waited_ms));
            return state;
        },
        [owner](const acquisition::Snapshot &state) { assert(state.owner == owner); });
}

// The capture ends by itself, as after a FIFO overrun.
void capture_error()
{
    assert(sim::node.state == capture::State::recording);
    sim::node.result = {};
    sim::node.result.samples = sim::node.samples;
    sim::node.result.fifo_overruns = 1;
    sim::node.state = capture::State::finished;
}

// ---- Boot ---------------------------------------------------------------------------------

// A program that reopened the data port at once must not keep the node from its saved mode and
// output: node_store would then save the defaults over them.
void restore_with_an_open_port()
{
    restored = false;
    usb.open = true;
    run({
        wait(400'000),
        control(Command::monitor, "ok mode monitor"),
        control(Command::tcp, "ok output tcp"),
        check([] {
            assert(std::string_view(data_stream::mode_name()) == "monitor");
            assert(std::string_view(data_stream::output_name()) == "tcp");
            assert(sim::node.starts == 0);  // the program gets no capture before the restore
            restored = true;
        }),
        wait(1'000),
        // From now on an open port keeps both as they are.
        control(Command::usb, "ok output usb"),  // nobody is connected on TCP
        wait(1'000),
        control(Command::raw, "busy close data port before switching"),
        control(Command::tcp, "busy close data connection and wait for capture to stop"),
    });
}

void requests_before_the_restore_wait()
{
    restored = false;
    run({
        autonomous(true, Result::unavailable, "restoring"),
        autonomous(false, Result::unavailable, "restoring"),
        control(Command::gsvmulti, "ok mode gsvmulti"),
        control(Command::stream_on, "busy restoring the saved settings, try again"),
        check([] { assert(sim::node.starts == 0); }),
    });
}

void the_saved_autonomous_start()
{
    restored = false;
    saved_autostart = true;
    run({
        check([] { sim::node.state = capture::State::initialising; }),
        wait(500'000),
        check([] {
            assert(data_stream::acquisition_state().owner == Owner::none);
            restored = true;
        }),
        wait(500'000),
        check([] {
            assert(sim::node.starts == 0);  // the sensor is not ready yet: the start waits
            sim::node.state = capture::State::idle;
        }),
        wait(200'000),
        check([] {
            assert(sim::node.starts == 1 && sim::node.profile == capture::Profile::monitoring);
            assert(data_stream::acquisition_state().owner == Owner::autonomous);
        }),
        autonomous(false, Result::ok),
        wait(5'000'000),
        check([] {
            assert(sim::node.starts == 1);  // once per boot
            assert(data_stream::acquisition_state().owner == Owner::none);
        }),
    });
}

void no_autonomous_start_without_the_setting()
{
    restored = true;
    run({
        wait(3'000'000),
        check([] { assert(sim::node.starts == 0); }),
    });
}

// ---- Capture errors -----------------------------------------------------------------------

void the_detection_starts_again_after_an_error()
{
    restored = true;
    run({
        autonomous(true, Result::ok),
        wait(2'000'000),
        check([] {
            assert(sim::node.starts == 1);
            capture_error();
        }),
        wait(500'000),
        check([] {
            const auto state = data_stream::acquisition_state();
            assert(sim::node.starts == 1 && sim::node.releases == 1);
            assert(state.restarting && state.errors == 1);
            assert(std::string_view(state.last_error) == "FIFO overrun");
        }),
        wait(700'000),
        check([] {
            const auto state = data_stream::acquisition_state();
            assert(sim::node.starts == 2 && sim::node.profile == capture::Profile::monitoring);
            assert(state.owner == Owner::autonomous && !state.restarting);
            capture_error();
        }),
        wait(1'500'000),
        check([] { assert(sim::node.starts == 2); }),  // the second wait is twice as long
        wait(700'000),
        check([] {
            assert(sim::node.starts == 3);
            capture_error();
        }),
        wait(100'000),
        autonomous(false, Result::ok),  // ends the waiting as well
        wait(70'000'000),
        check(
            [] { assert(sim::node.starts == 3 && !data_stream::acquisition_state().restarting); }),
    });
}

// A program that holds the port open and reads nothing must not keep the node blind.
void a_stalled_program_does_not_stop_the_restart()
{
    restored = true;
    run({
        control(Command::monitor, "ok mode monitor"),
        autonomous(true, Result::ok),
        wait(1'000'000),
        check([] { usb.open = true; }),
        wait(2'000'000),
        check([] {
            assert(sim::node.starts == 1 && !usb.output.empty());  // it joined the capture
            usb.room = 0;
        }),
        wait(1'500'000),
        check([] { capture_error(); }),
        wait(4'000'000),
        check([] { assert(sim::node.starts == 1); }),  // the program still has time to read
        wait(3'000'000),
        check([] {
            assert(sim::node.starts == 2);
            assert(data_stream::acquisition_state().owner == Owner::autonomous);
        }),
    });
}

// ---- Requests -----------------------------------------------------------------------------

void a_running_capture_keeps_mode_and_output()
{
    restored = true;
    run({
        control(Command::monitor, "ok mode monitor"),
        control(Command::stream_on, "error select gsvmulti first"),
        autonomous(true, Result::ok),
        control(Command::raw, "busy capture active"),
        control(Command::tcp, "busy close data connection and wait for capture to stop"),
        autonomous(false, Result::ok),
        // The reply comes before the end of the capture. The time stands still during a request,
        // so the capture does not end here, and the wait for it gives up after 1 s.
        ended(Owner::autonomous, 1000),
        wait(500'000),
        ended(Owner::none, 0),
        control(Command::tcp, "ok output tcp"),
        control(Command::gsvmulti, "error conflict data.mode, select USB for GSVmulti"),
        control(Command::usb, "ok output usb"),
        control(Command::gsvmulti, "ok mode gsvmulti"),
        control(Command::tcp, "error conflict data.output, select raw or monitor for TCP"),
        autonomous(true, Result::unavailable, "gsvmulti"),
    });
}

// data_stream::connect() selects both or none and disturbs neither a capture nor a program.
void mode_and_output_change_together()
{
    restored = true;
    run({
        connect("monitor", "tcp"),
        connected("monitor", "tcp"),
        connect("gsvmulti", "usb"),
        connected("gsvmulti", "usb"),
        connect("raw", "tcp"),
        connected("raw", "tcp"),
        check([] { tcp.open = true; }),
        connect("raw", "tcp"),  // nothing to change
        connect("raw", "usb", "dataPortOpen"),
        connect("monitor", "tcp", "dataPortOpen"),
        check([] { tcp.open = false; }),
        connect("monitor", "usb"),
        autonomous(true, Result::ok),
        connect("monitor", "usb"),
        connect("raw", "tcp", "capture"),
        connected("monitor", "usb"),
        check([] { assert(data_stream::acquisition_state().owner == Owner::autonomous); }),
        autonomous(false, Result::ok),
        wait(500'000),
        connect("raw", "usb"),
        connected("raw", "usb"),
        check([] { usb.open = true; }),
        connect("monitor", "usb", "dataPortOpen"),
        check([] { usb.open = false; }),
        // A preview that is only reserved keeps them as well.
        ask<acquisition::Reply>(
            [] { return data_stream::preview(Command::preview_start, "p1"); },
            [](const acquisition::Reply &reply) { assert(reply.result == Result::ok); }),
        connect("raw", "tcp", "capture"),
        ask<acquisition::Reply>(
            [] { return data_stream::preview(Command::preview_stop, "p1"); },
            [](const acquisition::Reply &reply) { assert(reply.result == Result::ok); }),
        connect("raw", "tcp"),
        connected("raw", "tcp"),
    });
}

// The text stream owns its capture, and the arbiter hears of its start and its end.
void the_text_stream_owns_its_capture()
{
    restored = true;
    usb.open = true;
    run({
        check([] { usb.open = false; }),
        control(Command::gsvmulti, "ok mode gsvmulti"),
        control(Command::stream_on, "error data port closed"),
        check([] { usb.open = true; }),
        control(Command::stream_on, "ok stream on"),
        wait(300'000),
        check([] {
            assert(data_stream::acquisition_state().owner == Owner::gsvmulti);
            assert(data_stream::acquisition_state().epoch == 1);
        }),
        control(Command::stream_off, "ok stream off"),
        wait(300'000),
        check([] {
            assert(data_stream::acquisition_state().owner == Owner::none);
            assert(sim::node.state == capture::State::idle);
        }),
    });
}

// Several tasks ask at the same time. Each gets its own reply.
void parallel_requests_get_their_own_replies()
{
    restored = true;
    std::vector<std::thread> threads;
    std::atomic<int> done{0};
    run({
        [&] {
            if (threads.empty()) {
                for (int i = 0; i < 3; ++i) {
                    threads.emplace_back([&done, i] {
                        for (int repeat = 0; repeat < 200; ++repeat) {
                            if (i == 0) {
                                const std::string_view reply =
                                    data_stream::control(Command::stream_on);
                                assert(reply == "error select gsvmulti first");
                            } else if (i == 1) {
                                const std::string_view reply = data_stream::control(Command::usb);
                                assert(reply == "ok output usb");
                            } else {
                                assert(data_stream::autonomous(false).result == Result::ok);
                            }
                        }
                        ++done;
                    });
                }
            }
            std::this_thread::yield();
            return done == 3;
        },
    });
    for (auto &thread : threads) {
        thread.join();
    }
}

constexpr scenarios::Scenario ALL[] = {
    {"restore_with_an_open_port", restore_with_an_open_port},
    {"requests_before_the_restore_wait", requests_before_the_restore_wait},
    {"the_saved_autonomous_start", the_saved_autonomous_start},
    {"no_autonomous_start_without_the_setting", no_autonomous_start_without_the_setting},
    {"the_detection_starts_again_after_an_error", the_detection_starts_again_after_an_error},
    {"a_stalled_program_does_not_stop_the_restart", a_stalled_program_does_not_stop_the_restart},
    {"a_running_capture_keeps_mode_and_output", a_running_capture_keeps_mode_and_output},
    {"mode_and_output_change_together", mode_and_output_change_together},
    {"the_text_stream_owns_its_capture", the_text_stream_owns_its_capture},
    {"parallel_requests_get_their_own_replies", parallel_requests_get_their_own_replies},
};

}  // namespace

int main(int argc, char **argv)
{
    return scenarios::main(argc, argv, ALL);
}
