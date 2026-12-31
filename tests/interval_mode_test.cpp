// Host test of the step order in interval mode (main/interval_mode.cpp): single situations with
// exact times, and simulated years of nodes with random faults, radio gaps, batteries and
// machines that stand still.
#include "interval_mode.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>

using interval::Action;
using interval::Config;
using interval::Machine;
using interval::State;
using interval::Step;
using interval::Verdict;
using interval::Wake;

#define CHECK(condition)                                                        \
    do {                                                                        \
        if (!(condition)) {                                                     \
            std::printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #condition); \
            std::exit(1);                                                       \
        }                                                                       \
    } while (false)

// A node whose steps take fixed times. Each sleep destroys the machine, as deep sleep does.
struct Node {
    explicit Node(const Config &c) : config(c) {}

    Config config;
    State state;
    uint32_t now = 0;
    uint8_t battery = 100;
    Step step;

    Step start(Wake wake)
    {
        return step = Machine(config, state).start(wake, now, battery);
    }
    // Reports the current step after `seconds`.
    Step done(uint32_t seconds, bool ok = true, Verdict verdict = Verdict::normal)
    {
        now += seconds;
        Machine machine(config, state);
        return step = machine.next({ok, verdict}, now);
    }
    void sleep()
    {
        CHECK(step.action == Action::sleep && step.seconds > 0);
        now += step.seconds;
    }
};

// Runs one cycle from check to sleep. Returns whether it tried to send.
bool cycle(Node &node, Verdict verdict = Verdict::normal, bool sent = true)
{
    CHECK(node.step.action == Action::check);
    CHECK(node.done(1).action == Action::measure);
    CHECK(node.done(11).action == Action::compute);
    node.done(4, true, verdict);
    const bool sending = node.step.action == Action::send;
    if (sending) {
        node.done(3, sent);
    }
    CHECK(node.step.action == Action::sleep);
    return sending;
}

Node running(const Config &config)
{
    Node node(config);
    node.start(Wake::power_on);
    CHECK(node.step.action == Action::wait && node.step.seconds == config.setup_s);
    node.done(config.setup_s);
    return node;
}

void test_regular()
{
    Node node = running({});
    for (uint32_t i = 0; i < 1000; ++i) {
        CHECK(node.now == 180 + i * 600 + (i == 0 ? 0 : i % 3));  // late starts do not add up
        CHECK(cycle(node));
        node.sleep();
        node.now += (i + 1) % 3;
        node.start(Wake::timer);
    }
    CHECK(node.state.cycles == 1000 && node.state.missed == 0 && node.state.waiting == 0);
}

void test_long_cycle()
{
    Node node = running({.interval_s = 60});
    CHECK(node.done(1).action == Action::measure);
    node.done(200);  // longer than three intervals
    node.done(1);
    node.done(1);
    CHECK(node.step.action == Action::sleep && node.now + node.step.seconds == 180 + 4 * 60);
    CHECK(node.state.missed == 3);
}

void test_send_together()
{
    Node node = running({.send_every = 6});
    for (int i = 1; i <= 24; ++i) {
        CHECK(cycle(node) == (i % 6 == 0));
        node.sleep();
        node.start(Wake::timer);
    }
    // An alarm goes out at once, with everything that waits.
    cycle(node);
    node.sleep();
    node.start(Wake::timer);
    CHECK(node.state.waiting == 1 && cycle(node, Verdict::alarm) && node.state.waiting == 0);
}

void test_radio_gone()
{
    Node node = running({.results = 5, .suspicion_repeats = 0});
    std::string tries;
    for (int i = 0; i < 40; ++i) {
        tries += cycle(node, Verdict::normal, false) ? 'x' : '.';
        node.sleep();
        node.start(Wake::timer);
    }
    CHECK(tries == "xx.x...x.......x.......x.......x.......x");
    CHECK(node.state.waiting == 5 && node.state.dropped == 35);
    // A new alarm is tried at once, whatever the pause says.
    CHECK(node.state.send_pause > 1 && cycle(node, Verdict::alarm, false));
    CHECK(node.state.urgent == 1);
    int cycles = 0;
    do {
        node.sleep();
        node.start(Wake::timer);
        ++cycles;
    } while (!cycle(node));
    CHECK(cycles <= 8 && node.state.waiting == 0 && node.state.urgent == 0 &&
          node.state.send_failures == 0);
}

void test_not_ready()
{
    Node node = running({});
    const uint32_t start = node.now;
    for (int i = 0; i < 3; ++i) {
        CHECK(node.done(2, false).action == Action::sleep && node.step.seconds == 60);
        node.sleep();
        CHECK(node.start(Wake::timer).action == Action::check);
    }
    CHECK(node.done(2, false).action == Action::send);  // reports "not ready"
    CHECK(node.done(3).action == Action::sleep && node.now + node.step.seconds == start + 600);
    CHECK(node.state.cycles == 1);
    node.sleep();
    node.start(Wake::timer);
    // Ready at the second look.
    node.done(2, false);
    node.sleep();
    node.start(Wake::timer);
    cycle(node);
    CHECK(node.now + node.step.seconds == start + 1200 && node.state.cycles == 2);
    // No retry that would reach the next regular start.
    Node close = running({.interval_s = 60, .retry_s = 60});
    CHECK(close.done(2, false).action == Action::send);
}

void test_suspicion()
{
    Node node = running({});
    const uint32_t start = node.now;
    for (int i = 0; i < 4; ++i) {
        cycle(node, Verdict::suspicious);
        CHECK(node.step.seconds == 120);
        node.sleep();
        node.start(Wake::timer);
    }
    cycle(node, Verdict::suspicious);
    CHECK(node.now + node.step.seconds == start + 600);  // back to the regular starts
    for (int i = 0; i < 5; ++i) {  // suspicion that stays does not repeat again
        node.sleep();
        node.start(Wake::timer);
        cycle(node, Verdict::suspicious);
        CHECK(node.now + node.step.seconds == start + 1200 + i * 600);
    }
    node.sleep();
    node.start(Wake::timer);
    cycle(node);
    node.sleep();
    node.start(Wake::timer);
    cycle(node, Verdict::suspicious);  // a new one does
    CHECK(node.step.seconds == 120);
    // The machine stops during the repeats: they end.
    int starts = 0;
    while (node.state.repeats > 0 || node.state.extra != 0) {
        node.sleep();
        node.start(Wake::timer);
        node.done(1, false);
        if (node.step.action == Action::send) {
            node.done(1);
        }
        CHECK(++starts < 25);
    }
}

void test_battery()
{
    Node node = running({});
    cycle(node);
    node.sleep();
    node.battery = 29;
    const uint32_t start = node.now;
    node.start(Wake::timer);
    cycle(node, Verdict::suspicious);  // no repeats, three times the interval
    CHECK(node.now + node.step.seconds == start + 1800);
    // Critical: one last message, then only looks at the battery.
    node.battery = 14;
    node.now += 5000;
    CHECK(node.start(Wake::timer).action == Action::send);
    CHECK(node.done(3).action == Action::sleep && node.step.seconds == 6 * 3600 - 3);
    for (const uint8_t level : {14, 10, 16, 19}) {
        node.sleep();
        node.battery = level;
        CHECK(node.start(Wake::timer).action == Action::sleep && node.step.seconds == 6 * 3600);
    }
    node.sleep();
    CHECK(node.start(Wake::fault).seconds == 6 * 3600);
    node.sleep();
    node.battery = 20;
    CHECK(node.start(Wake::timer).action == Action::check && node.state.paused == 0);
}

// The last message at a critical battery: tried again at the looks at the battery, only while an
// alarm waits and only a few times, whether an attempt fails or ends in a brownout.
void test_critical_message()
{
    enum class Radio { fails, crashes, works };
    // A node with an alarm that could not be sent, at the moment its battery is critical.
    const auto empty = [](Verdict verdict) {
        Node node = running({.suspicion_repeats = 0});
        CHECK(cycle(node, verdict, false));
        node.sleep();
        node.battery = 14;
        return node;
    };
    // Looks at the battery `looks` times. Returns one character per look, x for an attempt.
    const auto look = [](Node &node, int looks, Radio radio) {
        std::string tries;
        for (int i = 0; i < looks; ++i) {
            node.start(Wake::timer);
            const uint32_t start = node.now;
            tries += node.step.action == Action::send ? 'x' : '.';
            if (node.step.action == Action::send) {
                if (radio == Radio::crashes) {
                    node.now += 2;
                    node.start(Wake::fault);
                } else {
                    node.done(3, radio == Radio::works);
                }
            }
            node.sleep();
            CHECK(node.now - start >= node.config.pause_s);  // never more often than the looks
        }
        return tries;
    };
    for (const Radio radio : {Radio::fails, Radio::crashes}) {
        Node node = empty(Verdict::alarm);
        CHECK(look(node, 10, radio) == "xxxx......");
        CHECK(interval::critical_send_retries == 3);
        CHECK(node.state.urgent == 1 && node.state.waiting == 1);  // kept for the recovery
        node.battery = 20;
        node.start(Wake::timer);
        CHECK(cycle(node) && node.state.urgent == 0 && node.state.waiting == 0);  // at once
        // The next pause has its own attempts.
        node.sleep();
        node.start(Wake::timer);
        cycle(node, Verdict::alarm, false);
        node.sleep();
        node.battery = 14;
        CHECK(look(node, 6, radio) == "xxxx..");
    }
    // Delivered at the first attempt, or at a later one: then quiet.
    Node sent = empty(Verdict::alarm);
    CHECK(look(sent, 5, Radio::works) == "x....");
    Node late = empty(Verdict::alarm);
    CHECK(look(late, 2, Radio::fails) == "xx" && look(late, 5, Radio::works) == "x....");
    CHECK(late.state.urgent == 0 && late.state.waiting == 0);
    // "cycle now" during the pause starts nothing, uses up no attempt and does not move the look.
    Node asked = empty(Verdict::alarm);
    CHECK(look(asked, 1, Radio::fails) == "x");
    asked.now -= 100;
    interval::Machine machine(asked.config, asked.state);
    for (int i = 0; i < 5; ++i) {
        const interval::Step step = machine.cycle_now(asked.now);
        CHECK(step.action == Action::sleep && step.seconds == 100);
    }
    asked.now += 100;
    CHECK(look(asked, 5, Radio::fails) == "xxx..");
    // Without an alarm the message is tried once, as before.
    Node calm = empty(Verdict::normal);
    CHECK(look(calm, 5, Radio::fails) == "x....");
}

void test_faults()
{
    Node node = running({});
    cycle(node);
    node.sleep();
    uint32_t expected = 600;
    for (int i = 0; i < 30; ++i) {
        node.start(Wake::timer);
        node.now += 5;
        CHECK(node.start(Wake::fault).action == Action::sleep && node.step.seconds == expected);
        node.sleep();
        expected = std::min(expected * 2, 86400u);
    }
    CHECK(node.state.faults == 30);
    node.start(Wake::timer);
    cycle(node);
    node.sleep();
    node.start(Wake::timer);
    CHECK(node.start(Wake::fault).seconds == 600);  // one good cycle ends the row
    // A fault while a person sets the node up: awake again, but only once in a row.
    Node setup({});
    setup.start(Wake::power_on);
    CHECK(setup.start(Wake::fault).action == Action::wait);
    CHECK(setup.start(Wake::fault).action == Action::sleep);
}

// RTC memory after a power-on holds anything. Without a valid state the node waits for a person.
void test_lost_state()
{
    std::mt19937 random(5);
    for (int i = 0; i < 20000; ++i) {
        Node node = running({});
        cycle(node);
        node.sleep();
        auto *bytes = reinterpret_cast<uint8_t *>(&node.state);
        if (i % 2) {
            bytes[random() % sizeof(State)] ^= static_cast<uint8_t>(1u << random() % 8);
        } else {
            for (size_t b = 0; b < sizeof(State); ++b) {
                bytes[b] = static_cast<uint8_t>(random());
            }
        }
        CHECK(node.start(i % 3 ? Wake::timer : Wake::fault).action == Action::wait);
        CHECK(node.state.cycles == 0);
    }
    State zero;
    std::memset(static_cast<void *>(&zero), 0, sizeof zero);
    CHECK(Machine({}, zero).start(Wake::timer, 100, 100).action == Action::wait);
    Node back = running({});  // the clock restarted, so the state is old
    cycle(back);
    back.now = 3;
    CHECK(back.start(Wake::timer).action == Action::wait);
}

void test_cycle_now()
{
    Node node = running({});
    cycle(node);
    const uint32_t due = node.now + node.step.seconds;
    node.now += 100;
    Machine machine(node.config, node.state);
    CHECK((node.step = machine.cycle_now(node.now)).action == Action::check);
    CHECK(machine.cycle_now(node.now).action == Action::check);  // already running
    cycle(node);
    CHECK(node.now + node.step.seconds == due);  // the regular start stays
    // During the time for a person it replaces the rest of the waiting.
    Node fresh({});
    fresh.start(Wake::power_on);
    fresh.now = 20;
    Machine second(fresh.config, fresh.state);
    CHECK((fresh.step = second.cycle_now(fresh.now)).action == Action::check);
    cycle(fresh);
    CHECK(fresh.now + fresh.step.seconds == 620);
}

// A brownout during every attempt to send must not stop the measuring.
void test_fault_while_sending()
{
    Node node = running({});
    const uint32_t end = node.now + 30 * 86400;
    uint32_t measured = 0;
    while (node.now < end) {
        CHECK(node.step.action == Action::check);
        node.done(1);
        node.done(11);
        ++measured;
        node.done(4);
        if (node.step.action == Action::send) {
            node.now += 2;
            node.start(Wake::fault);
        }
        node.sleep();
        node.start(Wake::timer);
    }
    CHECK(measured > 3800 && node.state.faults < 560);  // of 4320 regular cycles
}

void test_changed_interval()
{
    Node node = running({.interval_s = 7 * 86400});
    cycle(node);
    node.now += 100;
    node.config.interval_s = 600;
    Machine machine(node.config, node.state);
    CHECK((node.step = machine.cycle_now(node.now)).action == Action::check);
    cycle(node);
    CHECK(node.step.seconds == 600);
}

// A wake-up long before its time does not push the regular starts away.
void test_early_wake()
{
    Node node = running({});
    cycle(node);
    const uint32_t due = node.now + node.step.seconds;
    for (int i = 0; i < 4; ++i) {
        node.now += 10;
        CHECK(node.start(Wake::timer).action == Action::check);
        cycle(node);
        CHECK(node.now + node.step.seconds == due);
    }
    for (int i = 1; i <= 50; ++i) {  // each time a little early: the starts keep their distance
        node.now = due + (i - 1) * 600 - 45;
        node.start(Wake::timer);
        cycle(node);
        CHECK(node.now + node.step.seconds == due + i * 600);
    }
}

void test_config()
{
    CHECK(interval::valid({}));
    CHECK(!interval::valid({.interval_s = 0}));
    CHECK(!interval::valid({.setup_s = 0}));
    CHECK(!interval::valid({.send_every = 0}));
    CHECK(!interval::valid({.send_every = 13}));  // more than the node can keep
    CHECK(!interval::valid({.low_percent = 10}));
    State state;
    CHECK(Machine({.interval_s = 0}, state).start(Wake::power_on, 0, 100).seconds == 180);
}

// Random nodes for 60 days each. Checked after every step:
// - no sleep of 0 s, and none beyond the longest pause the configuration allows
// - never awake for longer than one cycle without a sleep
// - every result is sent, waiting or counted as dropped
// - an alarm that waits is tried again within 8 cycles
void test_long_runs()
{
    std::mt19937 random(6);
    long cycles = 0;
    for (int run = 0; run < 400; ++run) {
        Config config;
        config.interval_s = 60 + random() % 3600;
        config.setup_s = 30 + random() % 300;
        config.low_factor = 1 + random() % 5;
        config.pause_s = 600 + random() % 40000;
        config.critical_percent = random() % 30;
        config.resume_percent = config.critical_percent + random() % 10;
        config.low_percent = config.resume_percent + random() % 30;
        config.retry_s = 5 + random() % 120;
        config.retries = random() % 5;
        config.results = 1 + random() % 20;
        config.send_every = 1 + random() % config.results;
        config.suspicion_s = 10 + random() % 200;
        config.suspicion_repeats = random() % 6;
        CHECK(interval::valid(config));
        State state;
        uint32_t now = 0;
        int level = 100;
        uint32_t sent = 0;
        uint32_t quiet = 0;  // results since the last attempt, while an alarm waits
        const uint32_t radio = random() % 100;
        const uint32_t standing = random() % 60;
        const uint32_t faulty = random() % 4;
        Step step;
        bool fresh = true;
        while (now < 60 * 86400) {
            // The firmware starts: a new machine on the kept state.
            Machine machine(config, state);
            const bool fault = !fresh && step.action != Action::sleep;
            step = machine.start(fresh   ? Wake::power_on
                                 : fault ? Wake::fault
                                         : Wake::timer,
                                 now, static_cast<uint8_t>(level));
            fresh = false;
            bool broken = false;
            int steps = 0;
            while (step.action != Action::sleep) {
                CHECK(++steps <= 5);
                if (step.action == Action::send) {
                    quiet = 0;  // also when a fault ends the attempt
                }
                if (random() % 200 < faulty) {
                    now += random() % 5;
                    broken = true;
                    break;
                }
                interval::Report report;
                const Action action = step.action;
                const State before = state;
                switch (action) {
                    case Action::wait:
                        now += step.seconds;
                        break;
                    case Action::check:
                        now += 1;
                        report.ok = random() % 100 >= standing;
                        break;
                    case Action::measure:
                        now += 11;
                        report.ok = random() % 50 != 0;
                        break;
                    case Action::compute: {
                        now += 4;
                        const uint32_t draw = random() % 40;
                        report.verdict = draw == 0  ? Verdict::alarm
                                         : draw < 4 ? Verdict::suspicious
                                                    : Verdict::normal;
                        break;
                    }
                    default:
                        now += random() % 20;
                        report.ok = random() % 100 < radio;
                        break;
                }
                step = machine.next(report, now);
                if (action == Action::send) {
                    if (report.ok) {
                        sent += before.waiting;
                        CHECK(state.waiting == 0 && state.urgent == 0);
                    } else {
                        CHECK(state.waiting == before.waiting && state.urgent == before.urgent);
                    }
                }
                if (action == Action::compute && before.urgent == 0 &&
                    report.verdict == Verdict::alarm) {
                    CHECK(step.action == Action::send);  // at once
                }
                if (state.cycles != before.cycles && state.urgent != 0) {
                    CHECK(++quiet <= 8);
                }
                CHECK(sent + state.waiting + state.dropped == state.cycles);
                CHECK(state.waiting <= config.results);
            }
            if (!broken) {
                const uint32_t regular =
                    config.interval_s * (level < config.low_percent ? config.low_factor : 1);
                uint32_t longest = std::max(regular, config.retry_s);
                if (state.paused != 0) {
                    longest = std::max(longest, config.pause_s);
                }
                if (fault) {
                    longest = std::max(longest, 86400u);
                }
                CHECK(step.seconds >= 1 && step.seconds <= longest);
                now += step.seconds;
            }
            if (random() % 50 == 0) {
                level = std::clamp(level + static_cast<int>(random() % 21) - 11, 5, 100);
            }
        }
        cycles += state.cycles;
    }
    std::printf("interval_mode: ok, 400 nodes for 60 days, %ld cycles\n", cycles);
}

int main()
{
    test_config();
    test_regular();
    test_long_cycle();
    test_send_together();
    test_radio_gone();
    test_not_ready();
    test_suspicion();
    test_battery();
    test_critical_message();
    test_faults();
    test_lost_state();
    test_cycle_now();
    test_fault_while_sending();
    test_changed_interval();
    test_early_wake();
    test_long_runs();
}
