// node --test tests/test_xyz_setup.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { captureRows, duration, eventRows, NodeSession, settingGroups, storedRows, summary, UNKNOWN, windowRows } from "../tools/xyz-setup-model.js";
import { SimulatedTransport, UsbTransport } from "../tools/xyz-setup-transport.js";
import { FakePort, firmware, MONITORING, NO_SENSOR, scenario } from "./xyz_setup_fake_port.mjs";

const FIRST_START = scenario("describe", "read-first-start", "status-first-start");
const IDLE = { intervalMs: 1e6 };
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const copy = (node, change) => { const next = structuredClone(node); change(next); return next; };
const rowsOf = (node) => Object.fromEntries(settingGroups(node).flatMap((g) => g.rows).map((row) => [row.key, row]));
const cellsOf = (node) => Object.fromEntries(summary(node).map((cell) => [cell.label, cell]));

/* Session */
test("connecting by USB and every refresh only read", async () => {
  const port = new FakePort({ answer: firmware() });
  const session = new NodeSession(() => {}, IDLE);
  await session.connect(() => UsbTransport.open(port));
  assert.equal(session.state, "connected");
  await session.refresh();
  await session.disconnect();
  const sent = port.lines.map((line) => JSON.parse(line.replace(/^setup /, "")));
  assert.deepEqual(sent.map((m) => m.op), ["describe", "read", "status", "describe", "read", "status"]);
  // Only the first question goes to a node that is not known yet.
  assert.deepEqual(sent.map((m) => m.deviceId ?? null), [null, ...Array(5).fill(MONITORING.describe.deviceId)]);
  assert.equal(port.closes, 1);
});

test("USB and the simulator show the same values", async () => {
  const shown = [];
  for (const open of [() => UsbTransport.open(new FakePort({ answer: firmware() })), async () => new SimulatedTransport(MONITORING)]) {
    const session = new NodeSession(() => {}, IDLE);
    await session.connect(open);
    const { node } = session;
    shown.push([summary(node), settingGroups(node), captureRows(node), eventRows(node), storedRows(node), windowRows(node)]);
    await session.disconnect();
  }
  assert.deepEqual(shown[0], shown[1]);
});

test("the page reads again by itself", async () => {
  let readings = 0;
  const session = new NodeSession(() => {}, { intervalMs: 10 });
  await session.connect(async () => {
    const transport = new SimulatedTransport(MONITORING, { delayMs: 0 });
    const { request } = transport;
    transport.request = (message) => { if (message.op === "status") readings++; return request.call(transport, message); };
    return transport;
  });
  await pause(120);
  assert.ok(readings >= 3, String(readings));
  await session.disconnect();
  const stopped = readings;
  await pause(60);
  assert.equal(readings, stopped);
});

test("a lost connection keeps the last values, a new one starts empty", async () => {
  const port = new FakePort({ answer: firmware() });
  const session = new NodeSession(() => {}, IDLE);
  await session.connect(() => UsbTransport.open(port));
  port.unplug();
  await pause(5);
  assert.deepEqual([session.state, session.error.code, session.node.describe.deviceId], ["lost", "lost", MONITORING.describe.deviceId]);
  const states = [];
  session.onChange = () => states.push([session.state, session.node?.describe.deviceId ?? null]);
  await session.connect(async () => new SimulatedTransport(NO_SENSOR));
  assert.deepEqual(states.at(-1), ["connected", NO_SENSOR.describe.deviceId]);
  assert.ok(states.slice(0, -1).every(([, id]) => id === null), JSON.stringify(states));
  await session.disconnect();
});

test("a failed reading keeps the values and recovers", async () => {
  let fail = false;
  const good = firmware();
  const port = new FakePort({ answer: (line) => (fail ? null : good(line)) });
  const session = new NodeSession(() => {}, IDLE);
  await session.connect(() => UsbTransport.open(port, { timeoutMs: 60 }));
  fail = true;
  await session.refresh();
  assert.deepEqual([session.state, session.error.code, !!session.node, session.busy], ["connected", "timeout", true, false]);
  fail = false;
  await session.refresh();
  assert.equal(session.error, null);
  await session.disconnect();
});

test("a wrong port, old firmware and a cancelled choice end without a connection", async () => {
  for (const [open, expected] of [
    [() => UsbTransport.open(new FakePort({ role: "data" })), "wrongPort"],
    [() => UsbTransport.open(new FakePort()), "unsupportedFirmware"],
    [async () => { throw new DOMException("No port selected by the user.", "NotFoundError"); }, undefined],
  ]) {
    const session = new NodeSession(() => {}, IDLE);
    await session.connect(open);
    assert.deepEqual([session.state, session.transport, session.node, session.error?.code], ["idle", null, null, expected]);
  }
});

test("cancelling while the port opens closes it", async () => {
  const port = new FakePort({ answer: firmware() });
  const session = new NodeSession(() => {}, IDLE);
  const connecting = session.connect(() => UsbTransport.open(port));
  await pause(5);
  await session.disconnect();
  await connecting;
  assert.deepEqual([session.state, port.closes, port.lines], ["idle", 1, []]);
});

test("a restart between the replies starts the reading again", async () => {
  let reads = 0;
  const session = new NodeSession(() => {}, IDLE);
  await session.connect(async () => {
    const transport = new SimulatedTransport(MONITORING, { delayMs: 0 });
    const { request } = transport;
    transport.request = async (message) => {
      const reply = await request.call(transport, message);
      return message.op === "read" && reads++ === 0 ? { ...reply, bootId: "99999999" } : reply;
    };
    return transport;
  });
  assert.deepEqual([session.state, reads], ["connected", 2]);
  await session.disconnect();
});

/* Values */
test("settings show the set and the active value, source, limits and effect", () => {
  const rows = rowsOf(MONITORING);
  const { range_g: range } = rows;
  assert.deepEqual([range.set, range.active, range.origin, range.allowed, range.effect, range.pending, range.note],
    ["\u00b14 g", "\u00b18 g", "Changed", "\u00b12 g, \u00b14 g, \u00b18 g, \u00b116 g", "Next capture", true, "Not active yet"]);
  const spectrum = rows["spectrum.interval_s"];
  assert.deepEqual([spectrum.set, spectrum.active, spectrum.pending, spectrum.note], ["10 s", "Off", false, "Paused while monitoring"]);
  assert.deepEqual([rows["monitor.horizon_s"].set, rows["monitor.k"].allowed, rows["monitor.pre_s"].allowed, rows["monitor.learn_s"].allowed],
    ["24 h", "0.5 to 20 spreads", "0 to 10 s", "30 s to 7 d"]);
  assert.deepEqual([rows["sensor.rate_hz"].set, rows["sensor.rate_hz"].active, rows["sensor.rate_hz"].effect], ["", "26,667 Hz", "Cannot change"]);
});

test("every setting of the node appears once, also an unknown one", () => {
  const node = copy(MONITORING, (next) => {
    next.describe.fields["future.level"] = { type: "number", unit: "m/s2", min: 1, max: null, writable: true, transferable: true, effect: "now" };
    next.read.fields["future.level"] = { set: 2.5, active: 2.5, origin: "custom" };
  });
  const rows = settingGroups(node).flatMap((g) => g.rows);
  assert.deepEqual(rows.map((row) => row.key).sort(), Object.keys(node.describe.fields).sort());
  assert.deepEqual(settingGroups(node).at(-1).rows.map((row) => [row.label, row.set, row.allowed]), [["future.level", "2.5 m/s\u00b2", "From 1 m/s\u00b2"]]);
  assert.ok(settingGroups(MONITORING).every((g) => g.name !== "Other settings"));
});

test("unknown values stay unknown", () => {
  const rows = rowsOf(FIRST_START);
  assert.equal(rows["monitor.k"].active, UNKNOWN);
  assert.equal(rows["monitor.k"].set, "3 spreads");
  assert.equal(windowRows(FIRST_START), null);
  assert.deepEqual(eventRows(FIRST_START), [["Since start", "0"]]);
  assert.deepEqual([cellsOf(FIRST_START).Monitoring.value, cellsOf(FIRST_START)["Data quality"].value], ["Not started", "No capture yet"]);
});

test("a missing sensor blocks its settings and is shown first", () => {
  const cells = cellsOf(NO_SENSOR);
  assert.deepEqual([cells.Sensor.value, cells.Sensor.detail, cells.Sensor.level], ["Not detected", "No answer on SPI", "bad"]);
  assert.equal(rowsOf(NO_SENSOR).range_g.note, "Blocked: unsupported sensor");
  assert.equal(captureRows(NO_SENSOR)[0][1], "Not possible: unsupported sensor");
});

test("the overview names errors, the event and a range that waits", () => {
  const cells = cellsOf(MONITORING);
  assert.deepEqual([cells["Data quality"].value, cells["Data quality"].level], ["3 lost blocks", "bad"]);
  assert.deepEqual([cells.Monitoring.value, cells.Monitoring.detail], ["Event active", "Band restored after restart, thresholds held"]);
  assert.equal(cells["Measuring range"].detail, "\u00b14 g from the next capture");
  assert.deepEqual(eventRows(MONITORING), [["Since start", "1"], ["Last reason", "Z peak 5.25 above 3.5 m/s\u00b2"], ["Last start", "1 s ago, still active"]]);
});

test("without a capture the page does not claim to monitor", () => {
  for (const [phase, detail] of [["armed", "Last state: armed"], ["learning", "Learned 71 of 7,200 windows"]]) {
    const cell = cellsOf(copy(MONITORING, (next) => { next.status.acquisition.state = "idle"; next.status.learning.phase = phase; })).Monitoring;
    assert.deepEqual([cell.value, cell.level, cell.detail], ["Paused", "", detail]);
  }
  const learning = cellsOf(copy(MONITORING, (next) => { next.status.learning.phase = "learning"; })).Monitoring;
  assert.deepEqual([learning.value, learning.progress], ["Learning", 71 / 7200]);
});

test("durations are exact", () => {
  assert.deepEqual([0, 30, 90, 600, 3600, 5400, 86400, 604800].map(duration), ["0 s", "30 s", "90 s", "10 min", "1 h", "90 min", "24 h", "7 d"]);
});

/* Page */
test("the built page holds the tested code and loads nothing from outside", () => {
  const page = readFileSync(new URL("../tools/xyz-setup.html", import.meta.url), "utf8");
  for (const file of ["xyz-setup-transport.js", "xyz-setup-model.js"]) {
    assert.ok(page.includes(readFileSync(new URL(`../tools/${file}`, import.meta.url), "utf8").trimEnd()), file);
  }
  assert.doesNotMatch(page, /<script[^>]*\ssrc=|<link[^>]*stylesheet|https?:\/\//);
});
