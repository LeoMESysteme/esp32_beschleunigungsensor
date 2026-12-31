import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

// A damaged length field must not make the parser wait for 64 KB.
test("a stray cycle header with an impossible size does not stop the frames behind it", () => {
  const { view, event } = openSession("monitoring");
  view.ingest(Uint8Array.of(0xaa, 0xe7, 0xff, 0xff));
  event(1, 7, 500, 400, 1);
  assert.equal(view.S.dev.events, 1);
});

const page = readFileSync(new URL("../tools/xyz-live.html", import.meta.url), "utf8");
const parserSource = page.slice(page.indexOf("const NOMINAL_HZ"), page.indexOf("class Recorder"));
const frameSource = page.match(/^function frameBytes\([\s\S]*?^}/m)[0];

// Replies of the firmware as in main/shell_commands.cpp.
test("the shell panel knows every line of the firmware's status, trigger and store", () => {
  const source = page.match(/^function parseShellReply\([\s\S]*?^}/m)[0];
  const parse = runInNewContext(`${source}; parseShellReply`);
  const v = {};
  const unknown = [
    ...parse("status", ["  Version  20e3dfe, ESP-IDF v6.0.2", "  Sensor   id 0x7B, +/-2 g", "  State    recording",
      "  Rate     26667 Hz nominal, 26627.00 Hz estimated", "  Samples  322688", "  Buffer   0/2048 blocks, peak 17",
      "  FIFO     peak 283/512 entries, longest block 3.76 ms", "  Errors   fifo 0, spi 0, tag 0, dropped 0",
      "  Output   mode monitor, stream off, missed ticks 0", "  Memory   156 KB free, largest block 112 KB, PSRAM 4175 KB free",
      "  Core 1   20.5 % busy, SPI 2.7 % (65 us per block)"], v),
    ...parse("trigger", ["  Rule B   on, impact lines and sustained rise, z 4.0", "  Impacts  normal 0, extra 0, missing 0"], v),
    ...parse("store", ["  Settings saved, revision 7, saved 7, 3 writes, loaded at boot", "  At boot  slots",
      "  Band     saved, 1 writes, last at 90 s uptime, not used: other range", "  In use   band learned since boot",
      "  NVS      40 of 504 entries used, 2 errors, last: write failed"], v),
  ];
  assert.deepEqual(unknown, []);
  assert.deepEqual([v.version, [...v.fifo], v.impactRule], ["20e3dfe", [283, 512, 3.76], "on, z 4.0"]);
  assert.deepEqual([v.storeProblem, v.storeErrors], ["saved band not used: other range", "2 errors, last: write failed"]);
  const fine = {};
  parse("trigger", ["  Rule B   off, stage A, z 0.0"], fine);
  parse("store", ["  NVS      40 of 504 entries used, 0 errors"], fine);
  const wifi = (...lines) => { const values = {}; parse("wifi status", lines, values); return values.wifi; };
  assert.equal(wifi("wifi connecting", "  retries 3"), "connecting");
  assert.match(wifi("error Wi-Fi station setup failed"), /fail/); // shown in red
  assert.deepEqual([fine.impactRule, fine.storeErrors, v.storeBoot], ["off", undefined, undefined]);
  parse("store", ["  At boot  slots, older firmware changed its settings since, not taken over"], fine);
  assert.match(fine.storeBoot, /older firmware/);
});

function openSession(profile = "full", simulate = false) {
  const context = { performance, TextDecoder };
  const simulatorSource = simulate ? page.slice(page.indexOf("class SimSource"), page.indexOf("function impactSignal")) : "";
  runInNewContext(`
    let wfOff; const sp = {};
    function $() { return {}; }
    function resetSpectrum() {}
    function setSession(session) { S.session = session; }
    const frameWaiters = new Set(); // filled by the port code, which this harness leaves out
    ${parserSource}
    ${frameSource}
    ${simulatorSource}
    this.view = { S, ingest, describeEvent, frameBytes ${simulate ? ", SimSource" : ""} };
  `, context);
  const view = context.view;
  let seq = 0;
  function feed(type, index, body) {
    view.ingest(view.frameBytes(type, seq++, index, 1000, body));
  }
  const monitoring = profile === "monitoring";
  const info = Buffer.alloc(monitoring ? 29 : 28);
  info.set([monitoring ? 2 : 1, 0x7b, 2]);
  if (monitoring) info[28] = 1;
  info.writeUInt32BE(26667, 4);
  info.writeUInt32BE(10000, 8);
  info.writeUInt32BE(10000, 12);
  info.writeFloatBE(0.0005982, 24);
  feed(0xe0, 0, info);
  function event(kind, id, index, first, flags, end = 0) {
    const body = Buffer.alloc(40);
    body.set([kind, flags, 0, 1]);
    body.writeUInt32BE(id, 4);
    body.writeFloatBE(0.68, 8);
    if (flags === 1) {
      body.writeFloatBE(0.13, 12);
      body.writeFloatBE(0.50, 20);
    }
    body.writeBigUInt64BE(BigInt(first), 24);
    body.writeBigUInt64BE(BigInt(end), 32);
    feed(0xe6, index, body);
  }
  function raw(first, values) {
    const body = Buffer.alloc(4 + values.length * 2);
    body.set([1, 3]);
    body.writeUInt16BE(values.length / 3, 2);
    values.forEach((v, i) => body.writeInt16BE(v, 4 + i * 2));
    feed(0xe1, first, body);
  }
  return { view, event, raw, feed };
}

test("monitoring accepts device measurements without a continuous RAW stream", () => {
  const { view, feed, event, raw } = openSession("monitoring");
  assert.equal(view.S.profile, "monitoring");
  const stats = Buffer.alloc(84);
  stats.writeUInt32BE(10000);
  stats.writeUInt32BE(75000, 4);
  for (let i = 0; i < 18; i++) stats.writeFloatBE(i + 0.25, 12 + i * 4);
  feed(0xe2, 0, stats);
  assert.equal(view.S.dev.stats[0].index, 0);
  assert.deepEqual(Array.from(view.S.dev.stats[0].axes[1]), [6.25, 7.25, 8.25, 9.25, 10.25, 11.25]);
  assert.equal(view.S.W, 0);
  event(1, 1, 100, 90, 8);
  raw(90, [-1, 0, 1]);
  event(2, 1, 120, 90, 8, 120);
  const status = Buffer.alloc(41);
  status[0] = 1;
  status.writeBigUInt64BE(1000n, 1);
  status.writeBigUInt64BE(1000000n, 9);
  status.writeUInt32BE(400, 37);
  feed(0xe4, 26688, status);
  assert.equal(view.S.report.mismatch, false);
  assert.equal(view.S.report.samples, 26688);
  assert.equal(view.S.dev.eventRaw, 1);
});

test("decodes impact rule B and names a sustained rise", () => {
  function band(state) {
    const { view, feed } = openSession("monitoring");
    const stats = Buffer.alloc(84), header = Buffer.alloc(48);
    stats.writeUInt32BE(10000);
    header.set([4, 3, state, 1]);
    feed(0xe2, 0, stats);
    feed(0xe4, 0, header);
    for (let c = 0; c < 9; c++) {
      const body = Buffer.alloc(60);
      body.set([8, c, 4, 255]);
      // main/frame_builder.cpp, band_channel(): body trigger, body end, cluster, run, longest.
      body.writeFloatBE(0.75, 48);
      body.writeFloatBE(0.5, 52);
      body.writeUInt16BE(c === 1 ? 1200 : 0, 56);
      body.set([5, 3], 58);
      feed(0xe4, 0, body);
    }
    return { view, feed };
  }
  const { view, feed } = band(128 | 8);
  assert.equal(view.S.dev.band.impact, true);
  const { bodyOn, bodyOff, members, run, longest } = view.S.dev.band.channels[1];
  assert.deepEqual([bodyOn, bodyOff, members, run, longest], [0.75, 0.5, 1200, 5, 3]);
  assert.equal(view.S.dev.band.channels[0].members, 0);

  const body = Buffer.alloc(40);
  body.set([1, 128, 0, 1]);
  body.writeUInt32BE(1, 4);
  body.writeFloatBE(0.875, 8);
  body.writeFloatBE(0.25, 12);
  body.writeFloatBE(0.75, 20);
  feed(0xe6, 0, body);
  const label = view.describeEvent(view.S.dev.history[0]);
  assert.match(label, /X peak sustained rise at 0\.875 m\/s²/);
  assert.match(label, /body trigger 0\.750 m\/s²/);

  // Without the rule the bytes are reserved and must not reach the view.
  const off = band(8).view.S.dev.band;
  assert.equal(off.impact, false);
  assert.equal(off.channels[1].members, undefined);
});

test("skips the versioned start of a preview or a joined stream", () => {
  const { view, feed } = openSession("monitoring");
  // main/frame_builder.cpp: a STATUS that is not final, flags 32, layout 1, 48 bytes.
  const start = Buffer.alloc(48);
  start.set([32, 1, 2, 1, 0x01, 0x23, 0x45, 0x67, 0x89, 0xab]);
  start.writeUInt32BE(0x0a1b2c3d, 10);
  start.writeUInt32BE(3, 14);
  feed(0xe4, 0, start);
  const stats = Buffer.alloc(84);
  stats.writeUInt32BE(10000);
  feed(0xe2, 0, stats);
  assert.equal(view.S.session, "streaming");
  assert.equal(view.S.report, null);
  assert.equal(view.S.dev.stats.length, 1);
  assert.equal(view.S.gaps, 0);
});

test("labels the three rhythm reasons and keeps the ordinary trigger threshold", () => {
  const { event, view } = openSession();
  for (const [id, flag, reason] of [
    [1, 1, /100 ms trigger/],
    [2, 8, /Extra impact/],
    [3, 16, /Missing impact/],
    [4, 32, /Impact strength out of range/],
  ]) {
    event(1, id, id * 100, id * 100 - 10, flag);
    const label = view.describeEvent(view.S.dev.active);
    assert.match(label, reason);
    if (flag === 1) assert.match(label, /trigger at 0\.500/);
    else assert.doesNotMatch(label, /baseline|trigger at 0/);
    if (flag === 16) assert.doesNotMatch(label, /0\.680/);
    event(2, id, id * 100 + 50, id * 100 - 10, flag, id * 100 + 50);
  }
});

test("keeps all reasons coalesced in an end frame", () => {
  const { event, view } = openSession();
  event(1, 1, 100, 90, 8);
  event(2, 1, 150, 90, 8 | 16 | 32, 150);
  const label = view.describeEvent(view.S.dev.history[0]);
  assert.match(label, /Extra impact/);
  assert.match(label, /Missing impact/);
  assert.match(label, /Impact strength out of range/);
});

test("keeps indexed XYZ pre-trigger samples per event when RAW arrives after END", () => {
  const { event, raw, view } = openSession();
  event(1, 1, 100, 90, 1);
  raw(91, [1, -2, 300, 4, 5, 6]);
  event(2, 1, 120, 90, 1, 120);
  event(1, 2, 130, 120, 8);
  raw(119, [7, 8, 9]);
  raw(120, [-32768, 3, 32767, 0, 1, 2]);
  event(2, 2, 140, 120, 8, 140);
  const [first, second] = view.S.dev.history;
  assert.equal(first.index - first.rawFirst, 10);
  assert.equal(first.rawEnd, 120);
  assert.equal(first.received, 3);
  assert.equal(first.chunks[0].first, 91);
  assert.equal(first.chunks[1].first, 119);
  assert.deepEqual(Array.from(first.chunks[0].xyz), [1, -2, 300, 4, 5, 6]);
  assert.equal(second.received, 2);
  assert.deepEqual(Array.from(second.chunks[0].xyz), [-32768, 3, 32767, 0, 1, 2]);
  assert.equal(view.S.W, 0, "event data stays separate from the live signal ring");
});

test("allows a backdated trigger before the first retained RAW sample", () => {
  const { event, raw, view } = openSession();
  event(1, 1, 100, 90, 8);
  event(2, 1, 120, 90, 8, 120);
  event(1, 2, 118, 120, 16);
  raw(119, [4, 5, 6, 7, 8, 9]);
  const [first, second] = view.S.dev.history;
  assert.equal(first.chunks[0].first, 119);
  assert.deepEqual(Array.from(first.chunks[0].xyz), [4, 5, 6]);
  assert.equal(second.preSeconds, 0);
  assert.equal(second.chunks[0].first, 120);
  assert.deepEqual(Array.from(second.chunks[0].xyz), [7, 8, 9]);
});

test("keeps RAW that beats its event start frame to the USB writer", () => {
  const { event, raw, view } = openSession();
  raw(90, [-1, 0, 1, -2, 0, 2]);
  event(1, 1, 100, 90, 8);
  raw(92, [-3, 0, 3]);
  const [clip] = view.S.dev.history;
  assert.equal(clip.received, 3);
  assert.equal(clip.chunks[0].first, 90);
  assert.deepEqual(Array.from(clip.chunks[0].xyz), [-1, 0, 1, -2, 0, 2]);
});

test("moves a provisional tail to the next event when its start reveals a boundary", () => {
  const { event, raw, view } = openSession();
  event(1, 1, 100, 90, 8);
  raw(119, [4, 5, 6, 7, 8, 9]);
  event(1, 2, 130, 120, 32);
  const [first, second] = view.S.dev.history;
  assert.equal(first.received, 1);
  assert.deepEqual(Array.from(first.chunks[0].xyz), [4, 5, 6]);
  assert.equal(second.received, 1);
  assert.equal(second.chunks[0].first, 120);
});

test("reads the baseline STATUS once per window and keeps the session open", () => {
  const { view, feed } = openSession("monitoring");
  function baseline(index, phase, minutes, mad = 0.01) {
    const body = Buffer.alloc(101);
    body.set([2, phase]);
    body.writeUInt16BE(minutes, 2);
    body.writeUInt32BE(180, 4);
    body.writeUInt32BE(3600, 8);
    body.writeFloatBE(6, 12);
    [0.1, 0.5, 6].forEach((v, f) => body.writeFloatBE(v, 16 + 4 * f));
    for (let c = 0; c < 9; c++) {
      body.writeFloatBE(0.25 * (c + 1), 28 + 8 * c);
      body.writeFloatBE(mad, 32 + 8 * c);
    }
    feed(0xe4, index, body);
  }
  baseline(0, 1, 0);
  baseline(10000, 2, 3);
  baseline(10000, 2, 3);  // repeated window is ignored
  const d = view.S.dev;
  assert.equal(view.S.session, "streaming");
  assert.equal(view.S.report, null);
  assert.equal(d.bands.length, 2);
  assert.equal(d.band.phase, 2);
  assert.equal(d.band.learnS, 3600);
  const xRms = d.band.channels[0], xKurtosis = d.band.channels[2];
  assert.ok(Math.abs(xRms.on - (0.25 + 6 * 1.4826 * 0.01)) < 1e-6);
  assert.ok(Math.abs(xRms.off - (0.25 + 3 * 1.4826 * 0.01)) < 1e-6);
  assert.equal(xKurtosis.on, 6);  // the floor wins
  assert.ok(Math.abs(xKurtosis.off - 4.8) < 1e-6);
  assert.equal(view.S.seq, 3);
});

test("computes drop thresholds when the baseline STATUS enables drop triggers", () => {
  const { view, feed } = openSession("monitoring");
  const body = Buffer.alloc(101);
  body.set([2, 2]);
  body.writeUInt16BE(5, 2);
  body.writeFloatBE(6, 12);
  [0.1, 0.5, 6].forEach((v, f) => body.writeFloatBE(v, 16 + 4 * f));
  for (let c = 0; c < 9; c++) body.writeFloatBE(0.25 * (c + 1), 28 + 8 * c);  // MAD 0
  body[100] = 2;  // drop triggers on
  feed(0xe4, 0, body);
  const band = view.S.dev.band, [xRms, xPeak, xKurtosis] = band.channels;
  assert.equal(band.drop, true);
  assert.ok(Math.abs(xRms.dropOn - 0.125) < 1e-6);  // median 0.25: half the median
  assert.ok(Math.abs(xRms.dropOff - 0.1875) < 1e-6);
  assert.ok(Math.abs(xPeak.dropOn - 0.25) < 1e-6);  // median 0.5 equals the floor: drops apply
  assert.equal(xKurtosis.dropOn, -Infinity);  // median 0.75 is below the floor 6
});

function cyclicSimulation() {
  const { view } = openSession("monitoring", true);
  const sim = new view.SimSource();
  sim.seq = 1;
  sim.setLearn(120);
  const window = (second, rms) => sim.statsFrame({
    first: second * 10000, n: 1, sum: [0, 0, 0], sq: [rms ** 2, 0.3 ** 2, 0.22 ** 2],
    min: [-0.8, -0.8, -0.8], max: [0.8, 0.8, 0.8], values: [[0], [0], [0]],
  });
  return { sim, window, device: view.S.dev };
}

const cycle = (second) => 0.22 + 0.015 * Math.sin(2 * Math.PI * second / 39.5 + 0.4);

test("learns the waveform and moves both thresholds with its phase", () => {
  const { window, device } = cyclicSimulation();
  for (let second = 0; second < 160; second++) {
    window(second, second === 51 ? 1 : cycle(second) + 0.0004 * Math.sin(second * 1.7));
  }
  const { band, bands, events, stats } = device;
  assert.equal(band.index, stats.at(-1).index);
  assert.equal(bands[119].phase, 1);
  assert.equal(bands[120].phase, 2);
  assert.equal(events, 0);
  const channels = bands.slice(120).map((b, i) => {
    const channel = b.channels[0];
    assert.ok(Math.abs(channel.median - cycle(i + 120)) < 0.001);
    assert.ok(channel.dropOn < cycle(i + 120) && cycle(i + 120) < channel.on);
    assert.ok(Math.abs((channel.lo - channel.dropOn) - (channel.on - channel.hi)) < 1e-6);
    return channel;
  });
  for (const key of ["on", "dropOn"]) {
    const values = channels.map((c) => c[key]);
    assert.ok(Math.max(...values) - Math.min(...values) > 0.028);
  }
});

test("holds the learned model through outliers and detects a shift within the old value range", () => {
  const control = cyclicSimulation(), faults = cyclicSimulation(), shifted = cyclicSimulation();
  for (let second = 0; second < 165; second++) {
    const healthy = cycle(second);
    control.window(second, healthy);
    faults.window(second, second === 130 ? healthy + 0.001 : second === 145 ? 0.02 : healthy);
    shifted.window(second, second < 145 ? healthy : cycle(second + 39.5 / 4));
    if (second < 120) continue;
    for (const { device } of [faults, shifted]) {
      assert.equal(device.band.channels[0].on, control.device.band.channels[0].on);
      assert.equal(device.band.channels[0].dropOn, control.device.band.channels[0].dropOn);
    }
    if (second === 145) {
      const { device } = faults;
      assert.equal(device.band.channels[0].verdict & 3, 2);
      assert.equal(device.active.threshold, device.band.channels[0].dropOn);
    }
  }
  assert.equal(control.device.events, 0);
  assert.equal(faults.device.events, 1);
  const [event] = shifted.device.history;
  assert.ok(event.index >= 1450000 && event.index <= 1550000);
  assert.ok(event.value > 0.205 && event.value < 0.235);
});

test("publishes only complete v2 band groups linked to a STATS window and abandons a group at the next STATS", () => {
  const { view, feed } = openSession("monitoring");
  const stats = Buffer.alloc(84), header = Buffer.alloc(48);
  stats.writeUInt32BE(10000);
  header.set([4, 2, 8, 1]);
  function channel(index, c) {
    const body = Buffer.alloc(60);
    body.set([8, c, 2, 255]);
    body.writeFloatBE(0.125, 16);
    feed(0xe4, index, body);
  }
  // The firmware sends the STATS frame of a window before its band group. A complete group
  // without it, for example after joining a stream in the middle, is a gap and not drawn.
  feed(0xe4, 0, header);
  for (let c = 0; c < 9; c++) channel(0, c);
  assert.equal(view.S.dev.band, null);
  assert.equal(view.S.dev.bands.length, 0);

  feed(0xe2, 0, stats);
  feed(0xe4, 0, header);
  for (let c = 0; c < 8; c++) channel(0, c);
  assert.equal(view.S.dev.band, null);
  channel(0, 8);
  assert.equal(view.S.dev.band.index, 0);

  feed(0xe2, 10000, stats);
  feed(0xe4, 10000, header);
  for (let c = 0; c < 8; c++) channel(10000, c);
  channel(10000, 7); // a repeated channel does not complete the group
  assert.equal(view.S.dev.band.index, 0);
  feed(0xe2, 20000, stats);
  channel(10000, 8);
  assert.equal(view.S.dev.band.index, 0);
  assert.equal(view.S.dev.groupsAbandoned, 1);

  feed(0xe4, 20000, header);
  for (let c = 0; c < 9; c++) channel(20000, c);
  assert.equal(view.S.dev.bands.length, 2);
  assert.equal(view.S.dev.band.index, 20000);
  assert.equal(view.S.dev.band.channels[0].dropOn, 0.125);
});

// The firmware does not do this yet. It may once EVENT frames move ahead of a started group.
test("an event and its raw data between the frames of a band group do not break the group", () => {
  const { view, event, raw, feed } = openSession("monitoring");
  const stats = Buffer.alloc(84), header = Buffer.alloc(48);
  stats.writeUInt32BE(10000);
  header.set([4, 3, 8, 1]);
  feed(0xe2, 10000, stats);
  feed(0xe4, 10000, header);
  for (let c = 0; c < 9; c++) {
    const body = Buffer.alloc(60);
    body.set([8, c, 2, 255]);
    feed(0xe4, 10000, body);
    if (c === 2) event(1, 7, 19000, 18900, 1);
    if (c === 5) raw(18900, [1, 2, 3, 4, 5, 6]);
  }
  const { S } = view;
  assert.deepEqual([S.dev.band?.index, S.dev.groupsComplete, S.dev.groupsAbandoned, S.gaps], [10000, 1, 0, 0]);
  assert.deepEqual([S.dev.active?.id, S.dev.active?.received], [7, 2]);
});
