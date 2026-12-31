# Protocol between sensor node and CAN Edge

[Project overview](../../README.md) · [Cycle result](zyklusergebnis.md) · [Bearing core](bearing-core.md) · [Interval mode](intervallbetrieb-und-betriebsarten.md) · [USB frame format](../usb-schnittstellen.md#41-raw-mode-frame-format-v1) · [Detection architecture](../research/detection-architecture-review.md#6-recommended-decision)

> **Status, 2026-12-25: draft for review by the gateway owner.** Nothing on this page is agreed yet.
>
> - **Node to gateway:** specified, with encoder, reader and test files. The firmware sends the frame only while the [bearing diagnosis on trial](bearing-core.md#on-the-node-the-diagnosis-in-the-background) is switched on (`bearing on`).
> - **Gateway to node:** a described proposal. The node has the setup protocol it builds on, but only on the USB shell.

The node measures, diagnoses and decides by itself. CAN Edge archives the results, compares nodes and is the place where a person approves something. This page is the entry point for both directions.

**In short:**

- **One frame per measurement cycle,** type `0xE7`, in the envelope that CAN Edge already reads. 327 bytes, or 419 bytes with the bearing diagnosis of one axis.
- **Every frame stands alone.** It needs no INFO frame and no earlier frame.
- **Three values identify a cycle:** node, boot and cycle number. They find duplicates, gaps and restarts.
- **Old readers survive new nodes.** Unknown sections and added fields are skipped by their length.
- **Outer and inner race can be a suspect.** Rolling element and cage are only a hint and never an alarm on their own.
- **Settings, approvals and updates** wait at the gateway until the node wakes up and connects.

| Section | Content |
| --- | --- |
| [1](#1-who-does-what)–[3](#3-frame) | Roles, connection, frame |
| [4](#4-section-bearing)–[6](#6-growing-without-breaking-readers) | Bearing section, rejected measurements, versions |
| [7](#7-loss-duplicates-restarts-and-missing-time)–[9](#9-data-volume) | Loss and time, storage in CAN Edge, data volume |
| [10](#10-reader-and-test-files) | Python reader, test files, what CAN Edge has to change |
| [11](#11-gateway-to-node-proposal) | Proposal for the return direction |
| [12](#12-questions-for-the-gateway-owner) | Questions with a recommended answer |

![Sequence of four cycles between sensor node, CAN Edge and point spool. The node sends the waiting results, gets an acknowledgement and new settings on trial. A failed connection and a lost acknowledgement lead to repeated frames that the gateway recognises.](../assets/can-edge-flow.svg)

*Four cycles with a failed connection and a lost acknowledgement. Solid arrows are specified and tested with files, dashed arrows are the proposal of [section 11](#11-gateway-to-node-proposal).*

## 1. Who does what

| Task | Node | CAN Edge |
| --- | --- | --- |
| Measure, diagnose, set the verdict | yes | never recomputes it |
| Keep the healthy reference | uses it | archives every version, shows it for approval |
| Alarm | sends `verdict` | forwards it to people, no limits of its own |
| History and comparison of nodes | no | yes |
| Settings | validates, applies, rolls back | keeps the profiles, asks for changes |

## 2. Connection

**Continuous mode, as today.** The node is the TCP server on port 5001 or a USB data port. CAN Edge connects and sends nothing. The frame `0xE7` appears between the other frames and takes part in their sequence numbers. The port stays read-only.

**Interval mode, recommended.** The node sleeps for 10 to 60 min and is awake for seconds. CAN Edge would have to hit that moment: its GSV-32 reader retries after 1, 2, 5, 10 and then every 30 s, and treats 5 s without data as a broken link. So the node connects to CAN Edge after every measurement. This is a change on both sides and [question 1](#12-questions-for-the-gateway-owner).

**LoRa** has low priority. It carries only the [45-byte status](zyklusergebnis.md#4-compact-status-for-lora) with the verdict, not the bearing section. The status has no boot ID and no time, so the rules of [section 7](#7-loss-duplicates-restarts-and-missing-time) do not cover it.

## 3. Frame

All integers are unsigned and big-endian, `f32` is IEEE 754 big-endian. The envelope, the CRC and the byte order are those of GSV-32, so `Gsv32FrameParser` of CAN Edge splits the stream unchanged.

| Frame offset | Type | Field | Value |
| ---: | --- | --- | --- |
| 0 | u8 | Prefix | `0xAA` |
| 1 | u8 | Type | `0xE7`, [provisional](#12-questions-for-the-gateway-owner) |
| 2 | u16 | Payload length n | Bytes from offset 4 up to the CRC. At most 4096 |
| 4 | u32 | Configuration number | Of the running session. The settings are identified by the configuration ID in the body |
| 8 | u32 | Sequence | 0 for the first frame of a connection, then +1 per frame of any type |
| 12 | u64 | Sample index | First 10 kHz sample of the window in its recording |
| 20 | u64 | Uptime | µs since the start of the firmware when the window was complete. Restarts after deep sleep |
| 28 | | Body | Fixed part, bands, optional sections |
| 4 + n | u16 | CRC | CRC-16/MODBUS over type, length and payload: start `0xFFFF`, reflected polynomial `0xA001`. Check value of the text `123456789`: `0x4B37`. High byte first |
| 6 + n | u8 | Suffix | `0x85` |

![Byte map of the 419-byte test frame in rows of 28 bytes: 28 bytes of envelope and header, the fixed part with the parts A to F, the bands G, the bearing section of 92 bytes and the CRC. Every box shows a field and its value.](../assets/can-edge-frame.svg)

*Every field of `bearing.bin` at its real offset. The left columns count from the start of the frame and from the start of the body.*

**The body, in this order:**

1. **Fixed part,** parts A to F, 236 bytes today. Its real length is the u16 at body offset 2. All fields are in the [field tables](zyklusergebnis.md#3-frame-layout).
2. **Bands,** part G, start at that length: band set (u8), number of bands n (u8, 0 to 8), n + 1 edges in Hz (u16), then n values (f32) for X, n for Y, n for Z.
3. **Optional sections** up to the end of the payload: ID (u8), version (u8), length of the data (u16), data.

**Not available.** A float that is not finite (the node sends NaN) means "not available", never zero. Integer fields name their own marker in the tables. Codes that a reader does not know are not an error: show the number.

**Splitting the byte stream.** TCP and USB cut frames anywhere.

1. Search for `0xAA`. Read type and length. A length above 4096 is a false start.
2. Wait for length + 7 bytes, but at most 10 s without a new byte, or 2 s in a session of [section 11](#111-session). Check the suffix and the CRC.
3. On any error drop only this one `0xAA` and search again from the next byte. A good frame may start inside the damaged one.
4. **When the connection or file ends, or after that pause,** treat an incomplete frame the same way. A damaged length field can otherwise hold back or swallow complete frames that follow. The CAN Edge parser discards its buffer at this point today.

The reader counts good frames of type `0xE7`, frames of other types, false starts and dropped bytes. `CycleReader.stream` shows them. A frame with a correct CRC that it cannot use is **refused**: `CycleReader.take_refused()` hands out all of them since the last call, with error, identity and raw payload.

## 4. Section bearing

Section ID 1, version 1. One section describes one bearing. The node sends it for every measured cycle when a bearing geometry is configured, also when the diagnosis was not possible. **No section in a measured cycle means: no bearing configured.** A cycle without a measurement (window samples 0) has no section and says nothing about the configuration. The same holds when the reader skipped a section it does not know. 

**Several bearings.** Every section has its own bearing number. A repeated number makes the frame invalid, because the stored points of the two would overwrite each other. The node sends at most two sections. A reader accepts more and checks every one of them, so a damaged third section is an error too.

Offsets count from the start of the section data, so after the 4 bytes ID, version and length.

**Head, 32 bytes**

| Offset | Type | Field | Meaning |
| ---: | --- | --- | --- |
| 0 | u8 | Head length H | 32 |
| 1 | u8 | Axis length A | 8, without its lines |
| 2 | u8 | Line length L | 12 |
| 3 | u8 | Axes | 1 to 3 diagnosed axes |
| 4 | u8 | Lines per axis | 4 |
| 5 | u8 | Bearing number | 0 for the first bearing of the measuring point. Different in every section of a frame |
| 6 | u16 | Method | Bit 0: shaft-locked part of the envelope removed |
| 8 | u16 | Rules revision | 1, the [scoring rules](../../tools/research/order_analysis/contract.md#scoring-rules) of package R |
| 10 | u16 | Pulses per revolution | |
| 12 | u16 | Rolling elements | |
| 14 | u16 | Envelope band, low | Hz |
| 16 | u16 | Envelope band, high | Hz |
| 18 | u16 | Reserved | 0 |
| 20 | f32 | Rolling element diameter | mm |
| 24 | f32 | Pitch diameter | mm |
| 28 | f32 | Contact angle | degrees |

**Axis entry, 8 bytes,** the first one at H, followed by its lines. The next axis entry comes A + lines × L bytes later.

| Offset | Type | Field | Meaning |
| ---: | --- | --- | --- |
| 0 | u8 | Axis | 0 X, 1 Y, 2 Z. Each axis once |
| 1 | u8 | State | 0 ok, 1 degraded (pulses were repaired), 2 invalid |
| 2 | u8 | Reason | Why it is invalid, see below. 0 none |
| 3 | u8 | Signal problems | Bits: 0 too short, 1 flat, 2 clipped, 3 dropout, 4 level far below the learned one, 5 single knock ([limits](bearing-core.md#unusable-measurements-are-rejected-first)). "Clipped" counts per axis and needs more than 0.05 % of the sensor samples in the window (142 of 284,000). The quality bit "saturation" of the fixed part is set by a single clipped sample on any axis |
| 4 | u16 | Revolutions | Complete revolutions analysed, 0 when invalid |
| 6 | u16 | Repaired pulses | Missing pulses that were filled in |

**Line entry, 12 bytes,** one per bearing part, directly after its axis entry.

| Offset | Type | Field | Meaning |
| ---: | --- | --- | --- |
| 0 | u8 | Component | 0 BPFO (outer race), 1 BPFI (inner race), 2 BSF (rolling element), 3 FTF (cage) |
| 1 | u8 | Status | 0 not scored, 1 clear, 2 hint, 3 suspect |
| 2 | u8 | Owner | Whose pattern the line belongs to: a component number, 254 the shaft, 255 nobody else |
| 3 | u8 | Confidence | 0 to 100 %, 255 not available |
| 4 | f32 | Order | Lines per shaft revolution. The frequency is order × speed / 60 |
| 8 | f32 | Score | dB above the surrounding spectrum. The limit for a finding is 16 dB |

The data length must be exactly H + axes × (A + lines × L).

| Reason | Meaning | Reason | Meaning |
| ---: | --- | ---: | --- |
| 0 | None | 7 | Abrupt speed change |
| 1 | Impossible geometry | 8 | Fewer than 16 revolutions |
| 2 | Envelope band out of range | 9 | Speed range too wide |
| 3 | Invalid acceleration values | 10 | Speed outside the configured range |
| 4 | No or invalid pulses | 11 | Signal problems, see the bits |
| 5 | Pulses do not cover the window | 12 | Internal: work buffer too small |
| 6 | Ambiguous pulse spacing | | |

**Rules for alarms:**

- The node sends `suspect` only for the outer and inner race. A rolling element or cage above the limit becomes `hint` with at most 25 % confidence.
- A hint alone never raises the node's verdict to warning or alarm, and CAN Edge must not build an alarm from it either.
- `clear` with an owner means: the line is there, but it belongs to the pattern of the owner. A score above 16 dB is then no finding.
- How findings of several axes and the health reference combine into the verdict is still open on the node side. The gateway only needs the verdict.

## 5. Rejected and missing measurements

| Case | Frame | Window samples | Features and bands | Bearing section | Verdict |
| --- | --- | --- | --- | --- | --- |
| Good cycle, no finding | sent | > 0 | values | state ok | normal |
| **Good cycle, too few for the vote:** a used axis has fewer than 3 usable measurements since the start or a changed bearing setting | sent | > 0 | values | state ok | unknown |
| **Diagnosis rejected:** clipping, knock, flat signal | sent | > 0 | values, for the record | state invalid, reason 11 and problem bits | unknown, unless something else decides |
| **No usable speed** | sent | > 0 | values | state invalid, reason 4 to 10 | as above |
| **Window with a gap** | sent | > 0, flag bit 8 when shorter | values | as computed | as computed |
| **Not measured:** machine not in its operating range | sent | 0 | not available | missing | unknown |
| **Not measured:** sensor or recording failed | sent | 0, quality bit 2 | not available | missing | unknown |

- **An invalid axis keeps its orders** and has no result: score NaN, confidence 255, status 0, owner 255. Never read it as healthy.
- **A cycle without a measurement is still sent** in interval mode. The shadow cycle, the only sender so far, does not do this yet: when its window breaks off, it sends no frame, neither a window with a gap nor one marked as not measured. The frame shows that the node is alive and keeps the cycle numbers without gaps. Its window start is the time at which the cycle began.
- **NaN decides.** When a value is NaN it is not available, whatever a flag says. Whole numbers that depend on it (strongest bin, carrier edges, segments) are then 0 and have no meaning.
- **Many rejected cycles in a row** are a finding for the operator: a loose sensor or a machine that works in strokes. CAN Edge should show the share of rejected cycles per day.

## 6. Growing without breaking readers

| Change | How | An older reader |
| --- | --- | --- |
| New field for every cycle | At the end of the fixed part, its length grows | Finds the bands through the length |
| New kind of data | New section ID | Skips it and counts it |
| New field in the bearing section | At the end of head, axis or line entry. H, A or L grows, the version stays 1 | Steps by H, A and L |
| New bearing component | More lines per axis | Skips or shows the number |
| New code, flag or problem bit | Next free number | Shows the number |
| Meaning of a known field changes | New section version, or new layout number for the fixed part | Skips the section or rejects the frame and says so |

- Reserved fields are sent as 0 and ignored.
- **Body offsets 0 to 23 stay the same in every layout,** from the layout number to the cycle number. So a gateway can name and acknowledge a cycle that it cannot decode (`refusal()` in the reader).
- **A payload below 48 bytes ends before the cycle number** and has no identity. No node sends one. The gateway archives and reports it, cannot acknowledge it, and does not guess.
- Section IDs 1 to 127 are assigned on this page, 128 to 254 are free for tests. 0 and 255 are not used.
- A frame with a correct CRC and lengths that do not fit is a fault of the sender. The reader rejects the whole frame and counts it. This includes:
  - a fixed length below 236 or beyond the payload, and more than 8 bands
  - a section that is longer than the payload, and a rest of 1 to 3 bytes
  - a bearing section with entries shorter than today, 0 or more than 3 axes, or an axis that is unknown or repeated
  - a repeated bearing number

**Checked:** the decoder from before the sections (commit `7e9ef76`) reads the fixed part and the bands of all new test frames, and the frame without a section is identical byte for byte.

## 7. Loss, duplicates, restarts and missing time

**Identity.** Node ID, boot ID and cycle number together name one cycle for all time.

- **Node ID:** the low 32 bits of the factory MAC address, the last eight digits of the `deviceId` of the setup protocol.
- **Boot ID:** a new random number after every start except waking from deep sleep.
- **Cycle number:** +1 per cycle within a boot. After a new boot it starts at 1. When the gateway meets a node for the first time, it counts from the first number it sees. The number is used once.

| Event | What the gateway sees | What it does |
| --- | --- | --- |
| Frame lost on the link | Gap in the sequence number of the connection, gap in the cycle number | Counts it. The gap may fill later |
| Cycle repeated | Known identity | Drops it and acknowledges it again as `stored` |
| Late cycle | Lower number of a known boot | Stores it at its own time |
| Cycle older than the memory of the gateway | It cannot tell whether the cycle is new | Stores it in a way that does no harm, see below, and acknowledges it as `stored` |
| Node restarted | New boot ID | Numbers missing before the first cycle of the new boot are a gap. Unsent results at the end of the old boot can be lost without a trace in the numbers. `hello` reports them when the node knows |
| Node silent | No frame for longer than two intervals | Reports the node as missing. The node cannot do this itself. The frame does not contain the interval: CAN Edge takes it from the settings of the input, later from `hello` |
| Damaged bytes | CRC error | Drops them, see [section 3](#3-frame) |

The gateway must keep the known cycle numbers over its own restart. `CycleTracker` in the reader holds them as ranges, plain JSON values, and reports gaps as ranges too. A jump in the number therefore costs no memory. It answers `new`, `repeat` or `unknown`.

**When the gateway does not know,** it must not drop the cycle. `CycleTracker` keeps 1,000 ranges per boot and forgets the oldest one when there are more. Up to that number its answer is then `unknown`:

- **With a time from the node** (`node` in the table below) the points are stored as usual. A copy has the same series and time stamps, so it only overwrites itself.
- **Without it** the time stamp of a copy would differ and the cycle would count twice. Then only the raw frame is stored (`esp_cycle_frame`), and a person can decide.

**What stays the same in a repetition.** The body (payload from offset 24) of a cycle is fixed when the cycle ends. The node does not change it later, not even when it learns UTC. The common header is written anew at every sending: the sequence counts the frames of the connection, and with it the CRC changes. The gateway compares node, boot and cycle number only, never the whole frame. If it compares the bodies as well and they differ, it keeps the first one, acknowledges the second and reports a fault of the node.

**Order of sending:** oldest cycle first, the one just measured last. The node keeps a result until it is acknowledged ([section 11](#11-gateway-to-node-proposal)). Without the return direction it can only hope that a closed connection delivered everything.

**Time.** The body has the start of the window in seconds (offset 28) and the age of the last synchronisation (offset 32). CAN Edge stamps windows at their last sample, so the time stamp is start + (window samples − 1) / 10,000 s. With 0 window samples it is the start itself.

A **delivery** is everything a node sends at one contact, oldest first. On port 5001 every frame is its own delivery. In a session it ends with the **first** of these:

- The number of `0xE7` frames announced in `hello` has arrived in this session. Every frame with a correct CRC counts, also a repeated or refused one. A frame with a wrong CRC does not count.
- 2 s have passed without a byte. The node waits 5 s, so the `ack` still reaches it.
- The connection has ended.

Then the gateway assigns the times, stores and acknowledges **what has arrived**. A frame that comes later starts a new delivery of the same session. The receive time of a delivery is that of its last frame.

| Flag bit 0 | Offset 28 | Time stamp | Name in the reader |
| --- | --- | --- | --- |
| 1 | UTC, seconds since 1970 | From the frame. The same for every repetition | `node` |
| 0, field not 0 | The node's own clock since power-on. It runs on in deep sleep | Receive time of the own clock − (its value − clock of this cycle) + (window samples − 1) / 10,000 s. Only with the same boot ID | `clock` |
| Everything else | Nothing usable | Receive time − 1 ms for each later cycle of the delivery, whatever their source | `receipt` |

- **The own clock** and its receive time come from `hello`. It also works when the delivery stays incomplete and when the node has learned UTC in the meantime. Without `hello` the last cycle of the delivery takes its place: its last sample counts as measured at the receive time. Then **neither may have UTC**.
- **The clock in the frame is the start of the window,** as with UTC, so both rows add the length of the window. With 0 window samples nothing is added.
- When the node sets UTC it keeps the difference to its own clock, so that the own clock goes on without a jump.
- The own clock works because ESP-IDF keeps the system time on the RTC timer through deep sleep and every reset except power-on, while the high-resolution timer restarts ([system time](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/system_time.html)). The default RTC clock source is an RC oscillator that drifts with temperature, so the node should synchronise at every contact.
- **UTC that lies more than 60 s after the receive time is wrong.** Use `receipt` then.
- **The 1 ms steps keep the points apart.** InfluxDB overwrites a point with the same series and time stamp. A `receipt` time is only an upper limit. Such a cycle can stand after a younger one that has a better time; within one boot the cycle number gives the order.
- **Without UTC, drop duplicates before storing.** Their time stamps differ, so InfluxDB would keep both.

## 8. Storage in CAN Edge

The points have the form of the existing spool: `measurement`, `tags`, `ts`, `fields`. They pass through without aggregation, like the other `esp_` points of the proposed ESP input (`f2f06ba`). Values that are not available are left out, because InfluxDB stores no NaN.

| Measurement | Points per cycle | Extra tags | Fields |
| --- | ---: | --- | --- |
| `esp_cycle` | 1 | | boot, cycle, verdict and its code, quality, flags, speed, load, temperature, battery, configuration ID, reference revision, time source, counters |
| `esp_cycle_frame` | 1 | | The payload as Base64, so that a later reader can decode it again |
| `esp_cycle_axis` | 3 | `channel` | mean, RMS, peak, crest, kurtosis, velocity RMS, strongest line, deviations from the reference, quality, signal problems |
| `esp_cycle_band` | 12 | `channel`, `band` such as `200-1000` | rms |
| `esp_bearing` | 1 per axis | `channel`, `bearing` | state, reason, signal problems, revolutions, geometry, envelope band |
| `esp_bearing_line` | 4 per axis | `channel`, `bearing`, `component` | order, hz, score_db, confidence_pct, status and its code, owner |

- **Tags of every point:** those of the input (`protocol`, `input_name`, `source`, `device`, `serial`), the `instance` that the spool adds, and `node`.
- **Values of the tags:** `node` is the node ID as 8 hex digits, `channel` is `x`, `y` or `z`, `bearing` is the bearing number, `component` is `bpfo`, `bpfi`, `bsf` or `ftf`.
- **`strongest_hz`** uses the measured sensor rate when flag bit 1 is set. The names of the bands and the velocity RMS come from the node and assume the nominal clock, at most about 1 % off ([limits](zyklusergebnis.md#2-definitions-of-the-values)).
- **A component the reader does not know** gets its number, such as `code_4`.
- **`quality` and, for a diagnosed axis, `signal_problems` stand at every axis point too,** so that clipping or a knock does not look like a normal peak.
- **Boot ID and cycle number are fields,** not tags. As tags every cycle would open a new series.
- **A cycle without a measurement** gives only `esp_cycle` and `esp_cycle_frame`.
- **The retention time matters for late cycles.** The CAN Edge backlog describes that points older than the retention of the bucket block the uploader for good. Fix that first, or drop such cycles before the spool.

## 9. Data volume

Bytes of the frames, without TCP and Wi-Fi overhead. A day has 144 or 24 cycles, a year 52,560 or 8,760.

| Frame | Bytes per cycle | 10 min: per day | 10 min: per year | 60 min: per day | 60 min: per year |
| --- | ---: | ---: | ---: | ---: | ---: |
| Without bearing | 327 | 47.1 kB | 17.2 MB | 7.8 kB | 2.9 MB |
| **Bearing, one axis** | **419** | **60.3 kB** | **22.0 MB** | **10.1 kB** | **3.7 MB** |
| Bearing, three axes | 531 | 76.5 kB | 27.9 MB | 12.7 kB | 4.7 MB |
| LoRa status | 45 | 6.5 kB | 2.4 MB | 1.1 kB | 0.4 MB |

**In the point spool** one cycle with one axis becomes 22 points with about 7.6 kB of text, 1.2 million points and about 400 MB of text per year at 10 min. Without `esp_cycle_frame` it is 21 points and about 361 MB. This is the size of the rows that pass through SQLite, not the size on disk in InfluxDB, which was not measured. `scripts/generate_can_edge_figures.py` prints the numbers.

## 10. Reader and test files

[`scripts/cycle_reader.py`](../../scripts/cycle_reader.py) is one file for Python 3.9 or newer without other packages. CAN Edge requires 3.10.

```powershell
python scripts\cycle_reader.py tests\fixtures\cycle_frames\bearing.bin           # JSON
python scripts\cycle_reader.py tests\fixtures\cycle_frames\bearing.bin --points  # storage points
```

| Function | Use |
| --- | --- |
| `decode_payload(payload)` | After `Gsv32FrameParser`, for frames of type `0xE7` |
| `CycleReader` | Splits the byte stream itself: `feed(data)` and `finish()` at the end of the connection. `take_refused()` returns the frames to acknowledge as refused, none is dropped. With `payloads=True` every record comes with its payload |
| `refusal(payload, error)` | The same after another parser, when `decode_payload()` raises `FrameError` |
| `CycleTracker` | `add(record)` says `new`, `repeat` or `unknown`. `missing(node, boot)` gives the gaps as ranges |
| `delivery_times(records, received_at, clock)` | Time stamp and its source for every cycle of a delivery. `clock` is the own clock from `hello`, if there is one |
| `points(record, tags, ts, source, payload, seen)` | Points of [section 8](#8-storage-in-can-edge). `seen` is the answer of `CycleTracker.add()`: no points for `repeat`, the rule of [section 7](#7-loss-duplicates-restarts-and-missing-time) for `unknown` |

**Test files** in `tests/fixtures/cycle_frames/`, each with the expected JSON. All signals are simulated. The C++ decoder and the Python reader check the same files independently.

| File | Bytes | Content |
| --- | ---: | --- |
| `normal.bin` | 327 | Cycle without a configured bearing |
| `bearing.bin` | 419 | Simulated outer race damage on X, suspect |
| `bearing-hint.bin` | 531 | Simulated rolling element damage, three axes, hint |
| `rejected.bin` | 419 | One blow against the housing, diagnosis rejected, features kept |
| `no-speed.bin` | 419 | No pulses, node without UTC |
| `not-measured.bin` | 654 | Two frames: machine standing still, sensor failed |
| `future.bin` | 480 | A later node: longer fixed part and entries, a fifth component, unknown codes and three unknown sections |
| `damaged-crc.bin` | 746 | A damaged frame, then a good one |
| `split-reads.bin` | 711 | The end of an older frame, then two frames. The tests cut it at many places and byte by byte |
| `three-bearings.bin` | 603 | Three bearing sections with the numbers 0, 1 and 7 |
| `refused.bin` | 1822 | Four frames with a correct CRC that every reader must refuse (later layout, repeated bearing number, damaged third section, payload of 47 bytes), then a good one |

In `normal.bin` and the frames made from it, speed and verdict are assigned values, as are the identity, the temperature and the health deviations everywhere.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check_setup.ps1   # C++ side, cycle_frames_test.cpp
python tests\test_cycle_reader.py                                  # Python side
```

**What CAN Edge has to change,** on top of the proposed ESP input `f2f06ba`:

1. Add type `0xE7` to `FrameType` and decode it with `decode_payload()`. Do this before the check for a missing INFO frame.
2. Turn the record into points with `delivery_times()` and `points()` and count it as a measurement, so that the stale timeout works.
3. Keep the state of `CycleTracker` in the database, in the same transaction as the points.
4. At the end of a connection, or after 10 s without a byte, search the rest of the buffer ([section 3](#3-frame)).
5. For interval mode: a listening input that maps the node ID to `dev_no`, and a timeout of two intervals instead of 5 s.

`f2f06ba` counts the frame as an unknown type and stores nothing, so nothing breaks before these changes.

## 11. Gateway to node, proposal

**Not coded and not decided.** The contents of requests and replies are those of the JSON [setup protocol](../xyz-setup-protocol.md) (`describe`, `read`, `validate`, `apply`), so there is only one way to change a setting. The firmware has this protocol on the USB shell. The session with the gateway, the trial and the messages below do not exist yet.

### 11.1 Session

1. The node wakes, measures, computes and then connects to the gateway.
2. It sends `hello` and its waiting results.
3. The gateway acknowledges and sends what is waiting for this node, one request at a time.
4. The gateway sends `done`. The node sleeps. Without `done` it sleeps 5 s after the last message it received or sent (*assumption*: the gateway must store the results within 3 s after the [end of the delivery](#7-loss-duplicates-restarts-and-missing-time), otherwise they come again).

**In continuous mode** the node opens the same session after every shadow cycle, at least once per hour, beside the read-only port 5001. Otherwise a trial of a continuous profile could never get a contact. The gateway drops the results it already has from port 5001 and acknowledges them.

Messages use the same envelope with a second provisional type, `0xE8`, in both directions. The body after the common header is: part number (u8, from 0), number of parts (u8), then a piece of UTF-8 JSON. In the header the sample index is 0 and the uptime is that of the sender. The parts are needed because a reply of the setup protocol can have 8 KB and a payload at most 4096 bytes.

| Message | From | Content |
| --- | --- | --- |
| `hello` | node | Protocol version, `deviceId`, boot ID, own clock, firmware, `configRev`, profile and version, reference and candidate with revision and checksum, open trial or how the last one ended, state of the update or why the last one failed, interval, number of waiting results, number of results dropped since the last `ack` |
| `0xE7` | node | One result per frame |
| `ack` | gateway | Boot ID and cycle numbers the gateway is finished with, each `stored` or `refused` with a reason. The node deletes both. See below |
| `time` | gateway | UTC in ms. The node corrects by half the round trip |
| `read`, `describe`, `validate` | gateway | As in the setup protocol |
| `apply` | gateway | As in the setup protocol, plus the trial of [section 11.3](#113-profiles-trial-and-rollback) |
| `confirm`, `revert` | gateway | End of a trial |
| `reference.read`, `reference.approve`, `reference.reject`, `reference.restore` | gateway | [Section 11.4](#114-approval-of-the-healthy-reference) |
| `learning.start` | gateway | Start learning again, for example after a bearing change |
| `learning.finish` | gateway | Offer a candidate now, although not all operating states were seen |
| `update.offer`, `update.cancel` | gateway | [Section 11.5](#115-firmware-update) |
| `stayAwake` | gateway | Stay connected for up to 10 min, for service |
| `reply` | node | `requestId`, `ok`, result or error |
| `done` | gateway | Nothing more is waiting |

**Every `0xE7` frame with a correct CRC and an identity gets an `ack`:**

| Gateway | `ack` | Node |
| --- | --- | --- |
| Result written to disk, now or earlier | `stored` | Deletes the result |
| Cannot decode it, or it is older than the retention | `refused` with the reason. Before that the gateway archives the raw payload and tells a person | Deletes the result |
| Cannot write, for example because the disk is full | none | Keeps the result and sends it again |
| Payload without identity | none | |

- **No result is sent forever.** When a result stays without `ack` in 10 contacts in which the gateway acknowledged another one, the node drops it and counts it in `hello` as dropped. A gateway that acknowledges nothing at all does not trigger this.
- **A contact** in the following sections is a session in which the node got at least one `ack` (`stored` or `refused`) or `done`.

Every request has a `requestId`, the `deviceId`, an expiry time and `by`, a short ID of the person at the gateway. A repeated `requestId` gets the same reply and changes nothing. The node saves the last 8 executed `requestId`s, so this holds after sleep and power loss too. It checks the expiry only when it has UTC. The gateway always checks it before sending.

### 11.2 Authentication and rights

- **Both sides show a certificate** (TLS with client and server certificate). The node trusts only the project's own certificate authority. ESP-TLS supports client certificates ([ESP-TLS](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/protocols/esp_tls.html)).
- **Certificates must not lock nodes out.** By default ESP-IDF ignores the dates of a certificate (`CONFIG_MBEDTLS_HAVE_TIME_DATE` is off), and a node without UTC could not check them anyway. *Recommended:* leave it so and give the node two trusted authorities, the present and the next one. A new node certificate needs the USB shell, so it is issued for the life of the node. The gateway locks out a single node by its `deviceId`.
- **The key of the node** is created at production and lies in its factory partition. Flash encryption or the HMAC scheme of NVS encryption has to protect it, otherwise anyone who holds the board can read it.
- **Port 5001 stays without authentication and read-only.** It accepts no message of this section. In interval mode it is off. The authenticated session uses another port, in every mode.
- **The gateway knows the people, the node knows the gateway.** The gateway checks who may do what and records it. The node records `by` with the change.

| Role | See results | Approve, reject or restore a reference, start learning | Change, confirm or revert a profile, keep awake | Offer or cancel an update | Sign firmware |
| --- | :---: | :---: | :---: | :---: | :---: |
| Viewer | yes | | | | |
| Machine expert | yes | yes | | | |
| Maintainer | yes | yes | yes | yes | |
| Release key, offline | | | | | yes |

**The node protects itself** also against a wrong or hijacked gateway: it checks every value against its limits, installs only signed firmware and never accepts Wi-Fi credentials, certificates or keys over this link. These need the USB shell.

### 11.3 Profiles, trial and rollback

**A few versioned profiles** instead of free settings. A profile has a name, a version and a complete set of values. A published version never changes. What belongs to the measuring point is separate: bearing geometry, pulses per revolution, speed range, envelope band.

- **`configRev`** counts every change of the settings on the node. The configuration ID of a result is the newest one that was completely in use when its window began, so it can be older than the `configRev` in `hello`. CAN Edge stores for each node which `configRev` had which content.
- **A change over USB** also gets a new `configRev`. The node then reports the profile as "changed locally". CAN Edge shows this and does not overwrite it on its own.

**Trial:**

1. `apply` carries `baseRev` and a number of judged contacts, for example 3. If someone else changed the settings meanwhile, the node answers `staleRevision`.
2. The node saves the new set, the old set and the counters of the trial, then uses the new set from the next cycle.
3. Results with the new `configRev` arrive, and the gateway sends **`confirm`** or **`revert`**. Both name the `configRev` of the trial. A `confirm` can be automatic for a known profile. It is allowed at any time of the trial, also while the machine stands.

**The trial ends with the first of these.** Only `confirm` keeps the new settings:

| Event | Purpose | New settings |
| --- | --- | --- |
| `confirm` | Normal end | kept |
| `revert` | A person or the gateway rejects them | rolled back |
| The agreed number of **judged contacts** is over without `confirm`. A judged contact has at least one *measured* cycle with the new `configRev` that was acknowledged as `stored` | Results are there and nobody approves them | rolled back |
| 24 h **without any contact**, at least 6 cycles | The settings broke the connection | rolled back |
| **14 days** since the start, at least 6 cycles, whatever happened | Upper limit. It also ends a trial in which every cycle is "not measured" | rolled back |

- **A machine that stands still** does not end the trial early. Its contacts are not judged, but they count as contact, so the 24 h start again each time. Only the 14 days go on. When a longer standstill is planned, a person confirms or reverts before it.
- **A `refused` result counts as contact, not as judged.** The link works, but nobody could look at the result.
- **Time is counted in started cycles:** each adds the interval that applies to it, here that of the new settings. At 10 min 24 h are 144 cycles, and 14 days are 2,016. The node saves the count at the start of every cycle, before it uses the new settings. So the limits also hold without UTC, and a node that crashes in every cycle reaches them faster. Every profile must start at least one cycle per hour, also in continuous mode. The node refuses other settings.
- **The node decides at the end of a session,** so a `confirm` in the same session is in time. It checks the two time limits at the start of a cycle.
- **A late or repeated `confirm`** gets `noTrial` with the present `configRev`. When this is the number of the trial, the first `confirm` had worked. Otherwise the settings were rolled back: the gateway shows this to a person and does not repeat the `apply` on its own.

**After a rollback** there is a new `configRev` with the old content, so the number never goes back and always names one content. A request that still waits with the old `baseRev` gets `staleRevision`. The gateway then shows it to a person again and does not adapt it on its own.

**During a trial** the node answers `busy` to `apply`, `reference.approve`, `reference.reject`, `reference.restore`, `learning.start`, `learning.finish` and `update.offer`. The same holds for changes over USB, where `confirm` and `revert` work too. The gateway holds such requests back until the trial is over. This is never longer than the 14 days, and `revert` ends it at once.

The two [storage slots](einsatzprofile.md#3-saved-settings-and-band) of the firmware protect one save against power loss. The trial has to keep the old set in addition.

### 11.4 Approval of the healthy reference

The node learns what is normal. **It never approves the result itself,** because it could have learned a damaged bearing.

**A reference belongs to certain settings:** measuring range, window, bands, bearing geometry, pulses per revolution, envelope band and the table of operating states. The node keeps a checksum of them with every reference and candidate, the *settings key*. The interval or the Wi-Fi settings are not part of it.

1. When learning has covered the operating states, the node freezes a copy as the **candidate**, with a revision, a checksum and its settings key. Learning stops, and the candidate does not change any more. `hello` announces it. When a machine never reaches some of its operating states, a person ends learning with `learning.finish`. States without data then have no comparison.
2. CAN Edge reads it (`reference.read`): levels per channel and operating state, number of cycles, period, share of rejected cycles, `configRev`.
3. A machine expert compares it with the history and similar machines and answers with the revision **and** the checksum:
   - **`reference.approve`** makes it the reference, but only if its settings key fits the running settings. From then on the results carry its revision and the deviations from it.
   - **`reference.reject`** deletes it, and learning starts again from zero.
4. When revision, checksum or settings key do not fit, the node answers `staleReference` and changes nothing. An approval of the reference that is already in use is answered with `ok`.

| Event | Candidate | Reference in use |
| --- | --- | --- |
| Nobody answers | Waits without a limit | Stays as it is |
| `learning.start`, for example after a bearing change | Deleted, learning starts from zero | No longer used. `reference.restore` can bring it back |
| Trial of settings with another key begins | Kept, but cannot be approved. Learning pauses | Not used: no comparison of unlike values |
| That trial is rolled back | Valid again, learning goes on | Used again |
| That trial is confirmed, or the key changes over USB | **Deleted**, learning starts from zero | Kept for a return to the old settings, not used |

- **Without a reference in use** the health status is "learning", and no health deviation raises the verdict. The bearing diagnosis goes on.
- **The previous approved reference is kept.** `reference.restore` brings it back, also only with a fitting settings key. It does not touch a candidate or running learning.

### 11.5 Firmware update

1. **Offer.** `update.offer` has version, size, SHA-256 and a path. The node takes the host from its own settings, never from the message. It answers at once whether it accepts: version newer than the running one, size fits the 3 MB slot, no open trial. The offer itself is not signed, so this only saves a useless download.
2. **Download** by HTTPS into the free slot, over several cycles if needed. ESP-IDF can continue a broken download at the last written byte (`ota_resumption`, [HTTPS OTA](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/esp_https_ota.html)). Measuring goes on in between.
3. **Wait for a good moment:** directly after a contact in which every waiting result got its `ack`, because the restart loses those in RTC memory. Also enough battery or external power, and no open trial.
4. **Check version and signature,** see below, switch to the new slot and restart at once.
5. **First start on trial** (`CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`). The new firmware must read the settings, record one window from the sensor, also when the machine stands still, and get one `ack` with `stored`. Then it confirms itself. Any reset before the confirmation brings back the old firmware ([app rollback](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/ota.html#app-rollback)).

**The version that counts is the one inside the signed image.** A wrong or hijacked gateway could offer an old, correctly signed firmware under a new version number.

- **Where it stands:** in the application description of the image (`esp_app_desc_t`: `version`, `project_name`, `secure_version`), which the signature covers.
- **When to check:** `esp_https_ota_get_img_desc()` reads it at the start of the download, *before* the signature is checked. That is good for an early stop only. The check that counts reads the description from the finished slot (`esp_ota_get_partition_description()`). Then `esp_https_ota_finish()` or `esp_ota_set_boot_partition()` verifies the signature over the same flash content and switches the slot.
- **Rule:** same project name, version of the form `major.minor.patch` and **greater than the running one**, equal to the offered one. Otherwise the node deletes the image and reports why. There is no exception for a request from the gateway. To go back to older code, the release key signs it again under a higher number.
- **No sleep after the switch.** The bootloader starts the new slot after any reset, and waking from deep sleep is one.
- **Signature:** the key is not on the gateway. ESP-IDF can check it at every update without hardware Secure Boot (`CONFIG_SECURE_SIGNED_APPS_NO_SECURE_BOOT`). The first firmware on the node must already be signed, and only one key is possible ([signed apps](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/security/secure-boot-v2.html#signed-app-verification-without-hardware-secure-boot)).

**What stays open:**

- **Someone who can write the flash** can install anything, also an old version. Only hardware Secure Boot prevents foreign code. It cannot be undone, so it needs its own decision.
- **The version rule is a check of the running firmware,** not of the bootloader. The hardware form is anti-rollback (`CONFIG_BOOTLOADER_APP_ANTI_ROLLBACK`): the bootloader refuses images whose `secure_version` is below a counter in the eFuses ([anti-rollback](https://docs.espressif.com/projects/esp-idf/en/v6.0.2/esp32s3/api-reference/system/ota.html#anti-rollback)). On the ESP32-S3 the counter has 16 steps and never goes back. *Recommended:* decide on it together with Secure Boot, and raise it only for closed security holes.
- **A gateway can hold back** updates or the `stored` of a new firmware. The node then stays on the version it has, or returns to the one before.
- **The version number is not set in the project yet.** The build has to take it from the release.

**How an update ends:**

- **No deep sleep before the confirmation.** Waking from deep sleep runs through the bootloader. By default it treats an unconfirmed firmware there like after any other reset and goes back to the old one.
- **The unconfirmed firmware tries for 10 min,** then it goes back. A watchdog covers a firmware that hangs. Until then it answers `busy` to every request that changes something.
- **`refused` does not count.** A gateway that cannot read the new frames would lose every later result. **So CAN Edge gets its update before the nodes.**
- **After a failure** the node reports the version and the reason in `hello`. The gateway offers the same version again only when a person asks for it, so there is no loop.
- **An offer ends** when it is installed, when it fails, with `update.cancel`, with a newer offer, or after 14 days. The node counts them like those of the [trial](#113-profiles-trial-and-rollback), without UTC: every started cycle adds the interval that applies to it, and the node saves the sum at the start of the cycle. Time without power does not count. So a download that never finishes, or a node whose results are never acknowledged, does not wait forever.
- **The settings must survive the way back.** The new firmware may write a new storage format only after its confirmation.

### 11.6 Sleep and broken links

| Situation | Behaviour |
| --- | --- |
| Node sleeps | Requests wait at the gateway until the next contact, up to one interval. CAN Edge shows "waiting" and the expected time |
| Several changes wait for one node | Only the newest set of settings is sent |
| Request expired | The gateway drops it and tells the person |
| Gateway not reachable | The node keeps the result, sleeps on time and tries again after the next cycle. No extra attempts, they cost battery |
| Memory for waiting results full | The oldest results are dropped. The gap in the cycle numbers shows it |
| One frame of a delivery is damaged or missing | The gateway acknowledges the others after 2 s. The node sends the missing one at the next contact |
| Link breaks before `ack` | The node sends the results again. The gateway drops the known ones |
| Link breaks after `apply`, before the reply | The gateway repeats the same `requestId` and gets the same reply |
| Link breaks during a trial | The trial goes on. After 24 h without contact the node returns to the old settings ([section 11.3](#113-profiles-trial-and-rollback)) |
| Link breaks during a download | It continues at the next contact. The running firmware is not touched |
| Power fails | Waiting results in RTC memory are lost, saved settings are not |

**Memory for waiting results:** the ESP32-S3 has 8 KB of RTC slow memory that keeps its content in deep sleep. About 12 results of 531 bytes fit beside other data (*estimate*), which is 2 h at 10 min and 12 h at 60 min. More needs the flash.

### 11.7 Left out on purpose

- **Raw recordings.** Fetching a clip of 1.6 MB needs its own transfer and its own decision.
- **Single settings from the gateway.** Only profiles and the data of the measuring point.
- **Limits or diagnosis at the gateway.** A second opinion with other rules would only confuse.
- **Automatic approval** of a reference.
- **Wi-Fi credentials, certificates and keys** over the link, and a remote shell.
- **Settings over LoRa.**
- **Several gateways for one node.**

## 12. Questions for the gateway owner

Ready to send. Each question has a recommended answer, so "yes" is enough where it fits.

1. **Who connects in interval mode?** The node is awake for seconds every 10 to 60 min.
   *Recommended:* the node connects to CAN Edge, with a listening ESP input. Continuous mode stays as it is, with CAN Edge as the client on port 5001.
2. **Is the type number `0xE7` free,** and `0xE8` for the return direction?
   *Recommended:* assign the range `0xE0` to `0xEF` to the vibration node in the GSV-32 table.
3. **Are floats in the full result fine?**
   *Recommended:* yes. Scaled integers would save about 100 bytes per cycle, which matters only for LoRa, and LoRa has its own status.
4. **Fixed part plus optional sections, or tag-length-value for everything?**
   *Recommended:* fixed part plus sections, as tested here.
5. **Which time stamp?**
   *Recommended:* the last sample of the window, as for the other `esp_` points. Node UTC when valid, otherwise the rules of [section 7](#7-loss-duplicates-restarts-and-missing-time).
6. **Do the measurements and tags of [section 8](#8-storage-in-can-edge) fit your dashboards,** and do you want the original payload stored too?
   *Recommended:* yes to both. The payload costs about 0.7 kB per cycle.
7. **Can the known cycle numbers be stored with the points in one transaction?**
   *Recommended:* yes, in a small table beside `point_spool`. The memory backend cannot promise `stored`, so it fits only continuous mode.
8. **How long is the retention,** and when is the blocked uploader fixed for older points?
   *Recommended:* fix it before nodes send waiting results. A separate bucket with at least 2 years for the `esp_cycle` and `esp_bearing` points.
9. **Who maps the operating states?**
   *Recommended:* the node. It sends the class and the version of its table. CAN Edge only shows them.
10. **Does the read-only rule of CAN Edge allow a return direction for this node?**
    *Recommended:* yes, only for the authenticated connection of interval mode. Port 5001 and all other devices stay read-only.
11. **Who may approve a reference and change a profile,** and where do people log in?
    *Recommended:* the roles of [section 11.2](#112-authentication-and-rights). If CAN Edge should stay without user accounts, a separate service does this part.
12. **Is the proposed ESP input (`f2f06ba`) the right base,** or do you prefer another place in the code?
    *Recommended:* take it as the base and add the five changes of [section 10](#10-reader-and-test-files).
