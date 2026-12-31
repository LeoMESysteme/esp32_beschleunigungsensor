#include "interval_mode.hpp"

#include <algorithm>
#include <cstddef>
#include <limits>

#include "settings_slots.hpp"

namespace interval {
namespace {

constexpr uint32_t MIN_SLEEP_S = 1;
constexpr uint32_t DAY_S = 86400;
constexpr uint32_t MAX_SEND_PAUSE_LOG2 = 3;     // 8 cycles
constexpr uint32_t CHECKSUM_SEED = 0x494E5631;  // so that zeroed memory is not valid

uint32_t checksum(const State &state)
{
    const auto *bytes = reinterpret_cast<const uint8_t *>(&state);
    return settings_slots::crc32({bytes, offsetof(State, checksum)}, CHECKSUM_SEED);
}

template <typename T>
void count(T &value)
{
    if (value < std::numeric_limits<T>::max()) {
        ++value;
    }
}

}  // namespace

bool valid(const Config &c)
{
    return c.interval_s >= 10 && c.interval_s <= 7 * DAY_S && c.setup_s >= 30 &&
           c.setup_s <= 3600 && c.retry_s >= 1 && c.retry_s <= DAY_S && c.retries <= 100 &&
           c.send_every >= 1 && c.results >= 1 && c.results <= 10000 && c.send_every <= c.results &&
           c.suspicion_s >= 1 && c.suspicion_s <= DAY_S && c.suspicion_repeats <= 100 &&
           c.critical_percent <= c.resume_percent && c.resume_percent <= c.low_percent &&
           c.low_percent <= 100 && c.low_factor >= 1 && c.low_factor <= 100 && c.pause_s >= 60 &&
           c.pause_s <= 7 * DAY_S;
}

Machine::Machine(const Config &config, State &state)
    : config_(valid(config) ? config : Config{}), state_(state)
{}

uint32_t Machine::step() const
{
    return config_.interval_s * (state_.battery < config_.low_percent ? config_.low_factor : 1);
}

Step Machine::go(Action action, uint32_t now, uint32_t seconds)
{
    state_.action = action;
    state_.seen = now;
    state_.checksum = checksum(state_);
    return {action, seconds};
}

void Machine::send_failed()
{
    count(state_.send_failures);
    state_.send_pause = static_cast<uint16_t>(
        1u << std::min<uint32_t>(state_.send_failures - 1u, MAX_SEND_PAUSE_LOG2));
}

Step Machine::start(Wake wake, uint32_t now, uint8_t battery)
{
    if (wake == Wake::power_on || state_.checksum != checksum(state_) || now < state_.seen) {
        state_ = State{};
        state_.battery = battery;
        state_.due = now + config_.setup_s;
        return go(Action::wait, now, config_.setup_s);
    }
    state_.battery = battery;
    if (wake == Wake::fault) {
        // No waiting for a person here: with a weak battery every attempt can end in a brownout,
        // and minutes awake after each one would empty it. The pause doubles up to one day.
        count(state_.faults);
        count(state_.faults_in_a_row);
        state_.extra = 0;
        if (state_.action == Action::send) {
            // The current peak of the radio can be the cause. The next cycles measure without it.
            send_failed();
        }
        if (state_.action == Action::wait && state_.faults_in_a_row == 1) {
            return go(Action::wait, now, config_.setup_s);  // a person may be at work
        }
        const uint32_t factor = 1u << std::min<uint32_t>(state_.faults_in_a_row - 1u, 10u);
        const uint64_t pause =
            std::min<uint64_t>(uint64_t{step()} * factor, std::max(DAY_S, step()));
        const uint32_t seconds =
            std::max(static_cast<uint32_t>(pause), state_.paused != 0 ? config_.pause_s : 0u);
        state_.due = now + seconds;
        return go(Action::sleep, now, seconds);
    }
    return begin(now);
}

Step Machine::begin(uint32_t now)
{
    if (state_.battery < config_.critical_percent ||
        (state_.paused != 0 && state_.battery < config_.resume_percent)) {
        const bool first = state_.paused == 0;
        state_.paused = 1;
        state_.extra = 0;
        state_.due = now + config_.pause_s;
        if (first) {
            state_.critical_sends = critical_send_retries;
            return go(Action::send, now);
        }
        if (state_.urgent != 0 && state_.critical_sends > 0) {
            // Counted before the attempt, so that a crash while sending uses it up too.
            --state_.critical_sends;
            return go(Action::send, now);
        }
        return go(Action::sleep, now, config_.pause_s);
    }
    if (state_.paused != 0) {
        state_.paused = 0;
        state_.due = now;
        if (state_.urgent != 0) {
            state_.send_pause = 0;  // the failures at an empty battery do not delay the alarm
        }
    }
    // A start long before its time, whatever caused it, does not use up the regular one.
    const bool early = state_.due > now && state_.due - now > step() / 10;
    if ((state_.extra == 0 && !early) || now >= state_.due) {
        // The start times keep their distance, however long a cycle takes.
        const uint32_t late = now > state_.due ? (now - state_.due) / step() : 0;
        state_.missed += late;
        state_.due += (late + 1) * step();
        if (state_.extra == 0) {
            state_.retries = 0;
        }
    }
    state_.extra = 0;
    return go(Action::check, now);
}

Step Machine::next(const Report &report, uint32_t now)
{
    switch (state_.action) {
        case Action::wait:
            state_.due = now;
            return begin(now);
        case Action::check:
            if (report.ok) {
                state_.retries = 0;
                return go(Action::measure, now);
            }
            if (state_.retries < config_.retries && now + config_.retry_s < state_.due) {
                ++state_.retries;
                state_.extra = 1;
                return go(Action::sleep, now, config_.retry_s);
            }
            state_.retries = 0;
            return result(now);
        case Action::measure:
            return report.ok ? go(Action::compute, now) : result(now);
        case Action::compute:
            if (report.ok) {
                if (report.verdict == Verdict::normal) {
                    state_.suspicion = state_.repeats = 0;
                } else if (state_.suspicion == 0) {
                    state_.suspicion = 1;
                    state_.repeats = static_cast<uint8_t>(config_.suspicion_repeats);
                }
                if (report.verdict == Verdict::alarm && state_.urgent == 0) {
                    state_.urgent = 1;
                    state_.send_pause = 0;
                }
            }
            return result(now);
        case Action::send:
            if (report.ok) {
                state_.waiting = 0;
                state_.urgent = state_.send_failures = 0;
                state_.send_pause = 0;
            } else {
                send_failed();
            }
            return rest(now);
        case Action::sleep:
            break;
    }
    return rest(now);  // a report without a step
}

Step Machine::result(uint32_t now)
{
    count(state_.cycles);
    if (state_.waiting < config_.results) {
        ++state_.waiting;
    } else {
        count(state_.dropped);
    }
    if (state_.send_pause > 0) {
        --state_.send_pause;
    }
    if ((state_.urgent != 0 || state_.waiting >= config_.send_every) && state_.send_pause == 0) {
        return go(Action::send, now);
    }
    return rest(now);
}

Step Machine::rest(uint32_t now)
{
    state_.faults_in_a_row = 0;
    if (state_.due < now + MIN_SLEEP_S) {
        const uint32_t late = (now + MIN_SLEEP_S - state_.due + step() - 1) / step();
        state_.missed += late;
        state_.due += late * step();
    }
    // After a shorter interval was set. A wake-up slightly before its time stays within the tenth.
    if (state_.paused == 0 && state_.due > now + step() + step() / 10) {
        state_.due = now + step();
    }
    uint32_t wake = state_.due;
    if (state_.paused == 0 && state_.repeats > 0 && state_.battery >= config_.low_percent &&
        now + config_.suspicion_s < state_.due) {
        wake = now + config_.suspicion_s;
        state_.extra = 1;
        --state_.repeats;
    }
    return go(Action::sleep, now, wake - now);
}

Step Machine::cycle_now(uint32_t now)
{
    if (state_.action != Action::sleep && state_.action != Action::wait) {
        return {state_.action, 0};
    }
    if (state_.paused != 0 && now < state_.due) {
        // An empty battery allows no cycle. The attempts for a waiting alarm belong to the looks
        // at the battery, so the pause goes on unchanged.
        return {Action::sleep, state_.due - now};
    }
    if (state_.action == Action::wait) {
        state_.due = now;
    }
    state_.extra = now < state_.due;
    return begin(now);
}

const char *name(Action action)
{
    switch (action) {
        case Action::wait:
            return "wait";
        case Action::check:
            return "check";
        case Action::measure:
            return "measure";
        case Action::compute:
            return "compute";
        case Action::send:
            return "send";
        case Action::sleep:
            return "sleep";
    }
    return "?";
}

}  // namespace interval
