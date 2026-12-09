import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../tools/xyz-live.html", import.meta.url), "utf8");
const parserSource = page.slice(page.indexOf("const NOMINAL_HZ"), page.indexOf("class Recorder"));
const frameSource = page.match(/^function frameBytes\([\s\S]*?^}/m)[0];

function openSession(profile = "full") {
  const context = { performance, TextDecoder };
  runInNewContext(`
    let wfOff; const sp = {};
    function $() { return {}; }
    function resetSpectrum() {}
    function setSession(session) { S.session = session; }
    ${parserSource}
    ${frameSource}
    this.view = { S, ingest, describeEvent, frameBytes };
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
