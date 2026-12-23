# Recordings on the SD NAND: a ring that survives power loss

[Project overview](../../README.md) · [Interval mode](intervallbetrieb-und-betriebsarten.md) · [Carrier Rev A](../../hardware/v1/README.md) · [Modules](modularitaet.md)

> **Status, 2026-12-23: code and PC tests, no hardware.** [`main/recording_store.cpp`](../../main/recording_store.cpp) is compiled with the firmware but not connected. No SD NAND was available, so there is **no driver and nothing was measured on a real memory**.

Carrier Rev A has a soldered SD NAND for raw recordings: on suspicion, as a daily reference, and while the link is down. When it is full, the newest recording takes the place of the oldest.

**In short:**

- **A finished recording survives a power loss,** and also read errors that pass. Only the chunk being written can be lost. What was already written of an interrupted recording stays readable and is marked incomplete.
- **306 raw windows fit** into the nominal 512 MB of the chosen part, with 1.7 MB each (three axes, about 10 s).
- **The start needs about 200 short reads,** not a scan of the whole memory. Only heavier damage near the newest chunk makes it read every header.
- **Damaged data is never returned as good.** Every chunk has checksums over its header and its content.

![Ring of 16 chunks in three states. Before: B to E are listed. After writing F completely: D, E and F. After a power loss in chunk 21: C, D and E unchanged, F keeps two chunks.](../assets/recording-store-ring.svg)

*What a power loss does. Example with the smallest ring; the real one has 16,255 chunks.*

## Why no file system

A FAT file system keeps its table and directory in fixed places and changes them for every file. A power loss during such a change can damage files that were finished long ago. The ring never changes anything that is already written: the newest position follows from the chunks themselves.

The price: a PC cannot read the memory as a drive. The recordings leave the node over USB or Wi-Fi.

## Layout on the device

| Place | Content |
| --- | --- |
| Sector 0 | Superblock: layout number, store ID, chunk size, start of the ring |
| `first_sector` on | Ring of equal chunks, for example 64 sectors (32 KiB) each |
| Last sector | Second copy of the superblock |

A chunk is one header sector and its payload. All numbers are little-endian.

| Offset | Size | Header field |
| ---: | ---: | --- |
| 0 | 4 | Magic `1NRC` |
| 4 | 2 | Layout, 1 |
| 6 | 2 | Flags: 1 last chunk, 2 cut off at the size of the ring |
| 8 | 4 | Store ID |
| 12 | 8 | Chunk number, counts from 0 without end |
| 20 | 4 | Index within the recording |
| 24 | 4 | Payload bytes |
| 28 | 4 | Checksum of the header before, 0 for the first chunk |
| 32 | 4 | CRC-32 of the payload |
| 36 | 64 | Description from the caller, repeated in every chunk |
| 100 | 4 | CRC-32 of bytes 0 to 99 |

The content of the 64 description bytes is not fixed yet. Time, reason, sample rate, range, speed and settings revision belong there.

## Rules

1. **Fixed place.** Chunk *s* lies at position *s* mod *N*.
2. **One chunk at a time, payload before header.** The payload is written and synced, then the header, then the next chunk starts. So a header on the device always has its payload. The memory may lose or reorder sectors between two syncs; the checksums notice it.
3. **One position is always free.** The list goes back to chunk `next + 1 - N`. So the position being overwritten never belongs to a listed recording.
4. **Finding the newest chunk.** Up to the newest chunk the positions hold the current lap, behind it the one before. A binary search finds the edge and looks at groups of eight, so that single damaged chunks do not mislead it. Then the positions behind the result are checked. If one of them is newer, or too many cannot be read, every header is read.
5. **After read errors two searches in a row must agree.** Otherwise a disturbance that passes could hide the newest chunks. If they never agree, `open()` reports a read error and changes nothing.
6. **Only worthless chunks are overwritten early.** The newest chunk is checked completely; if its payload is wrong, it is written again. A chunk behind it that cannot be read right now may belong to a finished recording. The ring leaves up to 16 of them alone and goes on behind them.
7. **Formatting is a decision of the caller.** `open()` tells an empty memory, a damaged one, a newer layout and a device that does not answer apart, and never formats. Every format needs a new random store ID, so that older chunks do not come back.
8. **Write errors.** If a place refuses the first chunk of a recording, the ring tries the next one, up to 16. So a few bad places do not block it, even when the node restarts after every recording. A failure later on ends the recording as incomplete. A failed attempt does not take earlier recordings off the list.

## Tests on the PC

[`tests/recording_store_test.cpp`](../../tests/recording_store_test.cpp) runs the firmware code on a simulated memory. After a power loss every sector written since the last sync keeps its old content, has the new one or holds garbage or cannot be read any more, each at random.

| Test | Extent | Result |
| --- | --- | --- |
| Power loss after every sector and every sync, at 44 fill levels, with 12 outcomes each and often a second loss after the restart | 15,840 losses | Every finished recording unchanged, of the interrupted one only a correct beginning |
| Power loss while formatting again | 120 losses | The old store is complete or the new one is empty |
| Good sectors that cannot be read for a while during the start | 12,000 starts | No finished recording overwritten; 27 starts refused, the next one worked |
| 1 to 12 neighbouring chunks damaged or unreadable | 3,000 rings | Untouched recordings readable, no wrong data, the next recording is stored |
| 400 recordings of random length with a restart after each | about 60 laps | List and content equal the model |
| 1 to 9 neighbouring bad places on write, a restart after each recording | 891 recordings | All stored |
| Dead memory, failing sync, every payload refused | 53 attempts | The list stays, also after a restart |
| Real size, 4 Gbit with 32 KiB chunks | 330 windows | 306 kept, at most 214 reads at the start, 402 with four unreadable headers behind the newest chunk |

**Planted bugs** show what the test notices: without the sync, without the checksum of the payload, without the chain, with a wrong window and others it fails each time. An independent review in several rounds found serious mistakes that the first test had missed: a passing read error at the start could lead to a finished recording being overwritten, one unreadable sector could lock an empty store, and a failed sync could destroy older recordings. They are fixed, and the test now covers them.

## What the memory needs

The part on Rev A is the [CSNP4GCR01-DPW](https://partsplanai.com/d/9e7f410959c8ccf162a2d8c83748da4a3ead73dee812a802d7089ae54f43bfb8) with 4 Gbit.

| Question | Value | Kind |
| --- | --- | --- |
| Current while writing | 15 mA typical, 30 mA at most, at 3.3 V and 50 MHz | datasheet, page 8 |
| Standby | 70 µA typical, 100 µA at most | datasheet, page 8 |
| Before switching it on again | Below 0.5 V for at least 1 ms | datasheet, page 17 |
| Sequential writing | 17.5 to 19.2 MB/s | datasheet, page 7, benchmarks on a PC, not over SPI |
| One 1.7 MB window over SPI | 3.4 s at 4 MHz, 0.7 s at 20 MHz | *calculated*, bus time alone |
| Endurance | not stated in the datasheet | open |

- **Standby is too much for sleep:** 70 µA is fourteen times the 5 µA of the sensor in power-down. The load switch has to turn the memory off between cycles.
- **Not during a measurement yet.** Sensor and memory share the bus. A 32 KiB chunk takes 66 ms at 4 MHz, and the sensor FIFO leaves about 13 ms. Interval mode can write after the measurement, from PSRAM. Writing during a continuous measurement needs short transfers in between and a test on the board.

## Limits and open points

- **Driver.** `Device` needs `read`, `write` and `sync` on top of the SD driver of ESP-IDF, with its CRC on the bus switched on. `sync` must wait until the memory is no longer busy.
- **Promises of the memory itself.** The test assumes that sectors not being written keep their content. A flash controller moves data internally, and a power loss could hit that too. The datasheet says nothing about it. Before relying on it: some hundred real power cuts while writing.
- **References compete with alarms.** The ring deletes by age only. With one window per day it reaches back 306 days, but with one in every 10 min cycle only about two. If daily references must survive a series of alarms, they need a second, smaller ring. **Decision open.**
- **A memory that fails in the middle of many writes** can damage the oldest recordings, up to 16 chunks per attempt. They stay in the list, and reading reports the damage. A single bad place does no such harm.
- **A full scan takes time.** It reads 16,255 headers. At an assumed 0.5 ms each that is about 8 s, and after read errors twice that. It needs heavy damage around the newest chunk.
- **More than 16 neighbouring places that cannot be written, or not be read behind the newest chunk,** stop the ring. The caller then has to decide about formatting.
- **Next steps:** driver and power switch once a Rev A board exists, content of the description, commands to list and fetch recordings.
