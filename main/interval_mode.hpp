#pragma once

#include <cstdint>
#include <span>

// Order of the steps in interval mode: wait for a person, check the machine, measure, compute,
// send, sleep. It decides what comes next and for how long, and does nothing itself: the caller
// carries out each step and reports back. So the same code runs with deep sleep, light sleep, no
// sleep at all and in the host test (tests/interval_mode_test.cpp), without ESP-IDF calls.
//
// Deep sleep ends with a restart. Everything that has to outlast it is in State, which the caller
// keeps in RTC memory that also survives a restart by a fault (RTC_NOINIT_ATTR, not
// RTC_DATA_ATTR). State carries a checksum, because that memory holds chance values after a
// power-on. Design: docs/firmware/interval-sequence.md. Compiled, not connected yet.
namespace interval {

// Further attempts to deliver the last message at a critical battery, one per look at the battery
// and only while an alarm waits. With the first attempt this bounds the energy of one pause.
inline constexpr uint8_t critical_send_retries = 3;

struct Config {
    uint32_t interval_s = 600;   // from start to start
    uint32_t setup_s = 180;      // awake after a power-on, so that a person can reach the node
    uint32_t retry_s = 60;       // pause when the machine is not ready, for example standing
    uint32_t retries = 3;        // checks after the first one, then the cycle counts as not ready
    uint32_t send_every = 1;     // cycles per connection. An alarm goes out at once
    uint32_t results = 12;       // results the caller can keep
    uint32_t suspicion_s = 120;  // pause before a repeated measurement on suspicion
    uint32_t suspicion_repeats = 4;  // repeats after the first suspicious cycle
    uint8_t low_percent = 30;        // below: interval times low_factor, no repeats
    uint8_t critical_percent = 15;   // below: one last message, then a pause, see above
    uint8_t resume_percent = 20;     // ends the pause
    uint32_t low_factor = 3;
    uint32_t pause_s = 6 * 3600;  // between two looks at the battery during the pause
};

// Whether the values make sense together. The machine works only with a valid configuration.
bool valid(const Config &config);

enum class Wake : uint8_t {
    power_on,  // power switched on or reset button: State is lost
    timer,     // the sleep of the last step ended
    fault,     // panic, watchdog or brownout: the last step did not end properly
};

enum class Action : uint8_t {
    wait,     // stay awake for `seconds`, then report ok
    check,    // is the machine running, speed steady? ok = measure now
    measure,  // ok = the window is complete
    compute,  // ok with a verdict
    send,     // all waiting results; ok = the receiver has them. With state().paused set also the
              // message that the battery is empty, even if no result waits
    sleep,    // for `seconds`, then start(Wake::timer), also when the node only waited
};

enum class Verdict : uint8_t { normal, suspicious, alarm };

struct Step {
    Action action = Action::sleep;
    uint32_t seconds = 0;  // of wait and sleep
};

struct Report {
    bool ok = true;
    Verdict verdict = Verdict::normal;  // of compute
};

struct State {
    uint32_t due = 0;      // start of the next regular cycle
    uint32_t seen = 0;     // time of the last call. An earlier time means that the clock restarted
    uint32_t cycles = 0;   // cycles with a result, also "not ready" and failed ones
    uint32_t missed = 0;   // regular starts left out because a cycle took too long
    uint32_t dropped = 0;  // results given up because too many were waiting
    uint32_t faults = 0;   // restarts by a fault, in total
    uint16_t waiting = 0;  // results not sent yet
    uint16_t send_pause = 0;  // cycles until the next attempt to send
    uint8_t send_failures = 0;
    uint8_t retries = 0;
    uint8_t repeats = 0;  // repeated measurements left
    uint8_t faults_in_a_row = 0;
    uint8_t suspicion = 0;          // 1 from the first suspicious cycle until a normal one
    uint8_t urgent = 0;             // 1 while an alarm waits to be sent
    uint8_t extra = 0;              // 1: the next start is a retry or a repeat, not a regular one
    uint8_t paused = 0;             // 1 while the battery is critical
    Action action = Action::sleep;  // step being carried out
    uint8_t battery = 100;          // percent, as given to start()
    // Attempts left for the last message at a critical battery. It was a spare byte that is always
    // 0: a state from before means "none left", so size and checksum seed stay the same.
    uint8_t critical_sends = 0;
    uint8_t spare = 0;
    uint32_t checksum = 0;
};
static_assert(sizeof(State) == 44);  // no padding: the checksum covers every byte

class Machine {
public:
    // `state` must outlast the sleep. An invalid configuration is replaced by the defaults.
    Machine(const Config &config, State &state);

    // After every start of the firmware and after every sleep. `now` in seconds since power-on, a
    // clock that runs on in deep sleep. `battery` in percent, 100 without a battery.
    Step start(Wake wake, uint32_t now, uint8_t battery);
    // After the step before was carried out.
    Step next(const Report &report, uint32_t now);
    // Command "cycle now": starts a cycle at once from wait or sleep, otherwise nothing changes.
    // The regular starts stay as they are. A pause at a critical battery goes on.
    Step cycle_now(uint32_t now);

    const State &state() const
    {
        return state_;
    }

private:
    uint32_t step() const;  // seconds between regular starts
    Step begin(uint32_t now);
    Step result(uint32_t now);  // the cycle has a result: send or sleep
    void send_failed();
    Step rest(uint32_t now);  // sleep until the next start
    Step go(Action action, uint32_t now, uint32_t seconds = 0);

    Config config_;
    State &state_;
};

const char *name(Action action);

}  // namespace interval
