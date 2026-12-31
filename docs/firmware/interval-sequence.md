# Interval mode: the order of the steps

[Project overview](../../README.md) · [Interval mode, the plan](intervallbetrieb-und-betriebsarten.md) · [Cycle result](zyklusergebnis.md) · [Energy budget](interval-energy-budget.md) · [Recordings on the SD NAND](recording-store.md)

> **Status, 2026-12-23: code and PC tests, not connected.** [`main/interval_mode.cpp`](../../main/interval_mode.cpp) decides which step comes next and how long the node sleeps. The running firmware does not call it yet, and **no board has slept with it**. All default values are proposals.

In interval mode the node wakes every 10 min, measures, computes, sends and sleeps. This module holds only the order and the waiting times. It does not measure, send or sleep itself: the firmware carries out each step and reports whether it worked. The same code therefore runs with deep sleep, light sleep and no sleep at all, and years of operation can be simulated on the PC in seconds.

```mermaid
flowchart LR
    P[Power on] --> W[Wait 3 min for a person]
    W --> C{Machine ready?}
    C -- yes --> M[Measure] --> R[Compute] --> D{Send now?}
    C -- no --> L[Sleep 1 min] --> C
    C -- still no --> D
    D -- yes --> T[Send all waiting results] --> S[Sleep]
    D -- not yet --> S
    S -- timer --> C
```

## What happens when

| Situation | Behaviour | Default |
| --- | --- | --- |
| **Regular cycle** | From start to start. The length of a cycle and a late start do not shift the following ones. If a cycle takes longer than the interval, the starts it covered are counted as missed | 600 s |
| **Power-on, reset button** | Stays awake first, so that the node can always be reached over USB | 180 s |
| **Machine not ready** | Looks again after a pause. If it is still not ready, the cycle ends with the result "not ready" | 3 more looks, 60 s apart |
| **Sending** | Collects results and sends them together. An alarm goes out at once | every cycle |
| **Receiver not reachable** | Keeps the results and tries again after 1, 2, 4, then every 8 cycles. A new alarm is tried at once, unless an earlier one is still waiting. If the memory is full, results are given up and counted | 12 results |
| **Suspicion or alarm** | Repeats the measurement soon, so that the [vote over five measurements](bearing-core.md#on-the-node-the-diagnosis-in-the-background) has its answer in minutes instead of 50. A suspicion that stays does not repeat again | 4 repeats, each 120 s after the end of the one before |
| **Battery low** | Longer interval, no repeats | below 30 %: 3 times the interval |
| **Battery critical** | One last message, then only a look at the battery now and then. If the message fails or the node crashes while sending it, the next looks try again, but only while an alarm waits. Goes on once the battery has recovered, and an alarm that still waits is then sent after the first cycle | below 15 %, look every 6 h, at most 3 more attempts, on from 20 % |
| **Crash, watchdog, brownout** | Sleeps one interval. Each further one in a row doubles the pause, up to one day. One complete cycle ends the row. A crash while sending also counts as a failed attempt, so that the next cycles measure without the radio | |
| **Command `cycle now`** (planned) | Starts a cycle at once. The regular starts stay. During the pause at a critical battery it starts nothing and uses up no attempt | |
| **Shorter interval set** | Counts from the end of the next cycle. A sleep that has begun still ends as planned | |

**Why the pause after a crash.** With a weak battery the current peak of the Wi-Fi can pull the voltage down, and the node restarts. If it stayed awake three minutes each time, it would drain what is left. Only a crash during the waiting time after power-on starts that time again, once, because somebody may be setting the node up.

**Why only three more attempts.** An alarm must not stay silent until somebody charges the battery, but every attempt costs the energy of a Wi-Fi connection. One pause therefore has at most four attempts: the first one and one at each of the next three looks, 18 h with the default. The count is a constant (`critical_send_retries`) and is kept in the state, so that a crash cannot start it again.

## What the firmware has to provide

- **A memory that outlasts deep sleep and a crash.** The 44 bytes of `interval::State` belong into RTC memory with `RTC_NOINIT_ATTR`. With `RTC_DATA_ATTR` the start after a crash would load the initial values, and the pauses after crashes would never grow. Whether the content survives a brownout has to be tried on the board. A checksum recognises chance values after a power-on, and the node then starts like after power-on.
- **A clock in seconds that runs on in deep sleep.** It may restart with the power; an earlier time than before counts as a restart.
- **The reason for the wake-up:** `power_on`, `timer` or `fault`. `fault` must cover panic, watchdog and brownout.
- **The results themselves.** The module only counts them. When it reports dropped results, the firmware should give up the oldest one that is not an alarm.
- **A time limit for each step,** above all for sending. The module cannot interrupt a step.
- **The battery level** at every wake-up, and the message that it is empty: when `state().paused` is set, `send` can come without a waiting result.

While a USB cable is connected, the firmware should wait instead of sleeping and then call `start(Wake::timer)` in the same way.

## Tests on the PC

[`tests/interval_mode_test.cpp`](../../tests/interval_mode_test.cpp) calls the firmware code.

- **Single situations** with exact times: the rows of the table above, and 20,000 damaged states.
- **400 simulated nodes for 60 days each,** about a million cycles, with random settings, crashes, failed connections, standing machines and battery levels. After every step the test checks that no sleep is 0 s or longer than the settings allow, that at most five steps follow each other without sleep, that every result is sent, waiting or counted as dropped, that a new alarm is sent at once and that a waiting one is tried again within eight cycles.
- **An independent review** found a serious mistake that the first test had missed: a brownout in every attempt to send left 37 instead of about 4,300 measurements in 30 days. Now more than 3,800 remain, and the test covers it.

## Limits and open points

- **Nothing here was measured.** Energy and boot time need a board run with deep sleep. That run needs a person: in deep sleep the USB ports disappear.
- **A deep brownout looks like a power-on.** If the voltage falls far enough, the chip reports a normal power-on, and the node waits three minutes each time. A battery reading before the wait could shorten it.
- **The sleep clock is not exact.** Without a crystal the start times drift against real time. The module keeps them even in its own clock; the time of day must come from the receiver.
- **Decisions for the owner:** send every cycle or every 6th or 12th (the [energy model](interval-energy-explained.md#what-is-left-to-save) needs the latter for a year), repeats on suspicion and their share of the battery, the battery limits.
- **Next steps:** run it in the firmware with no sleep and a short interval beside the present modes, then light sleep, then deep sleep.
