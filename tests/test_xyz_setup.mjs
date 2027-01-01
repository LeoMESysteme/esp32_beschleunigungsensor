// node --test tests/test_xyz_setup.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { afterEach, test } from "node:test";
import {
  captureControl, captureOutcome, captureRows, checkDraft, checkRequests, duration, explainTrigger, findings, followNode, GUIDE_START, guideSteps, isFirstStart, loadProfile, mayWrite, checkBasis, reviewBasis, learningLeft, NodeSession, parseValue, plannedPreset, planRequest, presetPlan, presetView, previewRefusal, pruneDraft, reviewDraft, saveProfile, settingGroups, splitDraft, storedRows, summary, supportFile,
  UNKNOWN, valueError, windowRows, watching, writeOutcome,
} from "../tools/xyz-setup-model.js";
import { SimulatedTransport, UsbTransport } from "../tools/xyz-setup-transport.js";
import { EXAMPLES, FakePort, firmware, MONITORING, NO_SENSOR, scenario } from "./xyz_setup_fake_port.mjs";

const FIRST_START = scenario("describe", "read-first-start", "status-first-start");
const IDLE = { intervalMs: 1e6 };
function copy(node, change) { const next = structuredClone(node); change(next); return next; }
const LEARNING = copy(scenario("describe", "read-first-start", "status-event"), ({ status }) => {
  Object.assign(status, { events: 0, trigger: null });
  status.losses.blocks = 0;
  Object.assign(status.learning, { phase: "learning", learnedWindows: 2100, learnWindows: 3600, bandSource: null, bandWindows: 0, thresholdsHeld: false });
});
const QUIET = copy(MONITORING, ({ read, status }) => { read.pending = []; status.losses.blocks = 0; status.trigger.active = false; });
// Firmware that takes no changes from the page.
const shellOnly = (node) => copy(node, ({ describe }) => { describe.operations.apply = false; });
// Firmware that starts and stops captures only by shell command.
const shellCapture = (node) => copy(node, ({ describe }) => { delete describe.operations["acquisition.start"]; delete describe.operations["acquisition.stop"]; });
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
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
    shown.push([summary(node), settingGroups(node), findings(node), presetView(node), captureRows(node), storedRows(node), windowRows(node)]);
    await session.disconnect();
  }
  assert.deepEqual(shown[0], shown[1]);
});

test("the page reads again by itself", { timeout: 5000 }, async (t) => {
  let readings = 0, refreshed;
  const twoRefreshes = new Promise((resolve) => { refreshed = resolve; });
  const session = new NodeSession(() => {}, { intervalMs: 10 });
  t.after(() => session.disconnect());
  await session.connect(async () => {
    const transport = new SimulatedTransport(MONITORING, { delayMs: 0 });
    const { request } = transport;
    transport.request = async (message) => {
      const reply = await request.call(transport, message);
      if (message.op === "status" && ++readings === 3) refreshed();
      return reply;
    };
    return transport;
  });
  await twoRefreshes;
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
    ["\u00b14 g", "\u00b18 g", "Changed", "\u00b12 g, \u00b14 g, \u00b18 g, \u00b116 g", "Next capture", true, "\u00b18 g in use until the next capture"]);
  assert.deepEqual([range.shown, range.value, range.changed, rows["monitor.k"].changed], ["\u00b14 g", 4, true, false]);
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
  assert.deepEqual([rows["monitor.k"].shown, rows["monitor.k"].note], ["3 spreads", ""]);
  assert.deepEqual([cellsOf(FIRST_START)["Last event"].value, cellsOf(FIRST_START)["Last event"].detail], ["None", "0 since start"]);
  assert.deepEqual([cellsOf(FIRST_START).Monitoring.value, cellsOf(FIRST_START)["Data quality"].value], ["Not started", "No capture yet"]);
});

test("a missing sensor blocks its settings and is shown first", () => {
  const cells = cellsOf(NO_SENSOR);
  assert.deepEqual([cells.Sensor.value, cells.Sensor.detail, cells.Sensor.level], ["Not detected", "No answer on SPI", "bad"]);
  assert.equal(rowsOf(NO_SENSOR).range_g.note, "Blocked: unsupported sensor");
  assert.deepEqual([cells.Capture.value, cells.Capture.detail, cells.Capture.level], ["Not possible", "unsupported sensor", "bad"]);
});

test("the overview names errors, the event and a range that waits", () => {
  const cells = cellsOf(MONITORING);
  assert.deepEqual([cells["Data quality"].value, cells["Data quality"].level], ["3 lost blocks", "bad"]);
  assert.deepEqual([cells.Monitoring.value, cells.Monitoring.detail], ["Event active", "Band restored after restart, thresholds held"]);
  assert.deepEqual([cells["Last event"].value, cells["Last event"].detail], ["Z peak 5.25 above 3.5 m/s\u00b2", "1 s ago, 1 since start"]);
});

test("only a node that measures, is armed and may trigger watches the machine", () => {
  const node = (change = () => {}) => copy(MONITORING, (next) => { next.status.learning.phase = "armed"; change(next); });
  assert.equal(watching(node()), true);
  assert.equal(watching(node((next) => { next.status.acquisition.state = "idle"; })), false);
  assert.equal(watching(node((next) => { next.status.learning.phase = "learning"; })), false);
  assert.equal(watching(node((next) => { next.read.fields["monitor.enabled"].set = false; })), false);
});

const titles = (node) => findings(node).map(({ level, title, topic }) => [level, title, topic]);

test("the findings name what needs attention and the topic it belongs to", () => {
  assert.deepEqual(titles(MONITORING), [["bad", "Event active", "Trigger"], ["bad", "3 lost blocks", ""], ["warn", "Measuring range waits", "Measurement"]]);
  assert.deepEqual(titles(FIRST_START), [["", "Nothing is monitored at the moment", ""]]);
  const healthy = copy(MONITORING, (next) => { next.status.losses.blocks = 0; next.status.trigger.active = false; next.read.pending = []; });
  assert.deepEqual(findings(healthy), []);
  const broken = (errorStops, restarting) => copy(healthy, (next) => Object.assign(next.status.acquisition, { errorStops, lastError: "FIFO overrun", restarting }));
  assert.deepEqual(titles(broken(1, false)), [["warn", "1 measurement broken off", ""]]);
  assert.match(findings(broken(2, true))[0].text, /last reason: FIFO overrun\. The node waits to measure again\./);
  const set = (key, value) => copy(healthy, (next) => { next.read.fields[key].set = value; });
  assert.deepEqual(titles(set("monitor.enabled", false)), [["warn", "Event triggers are off", "Trigger"]]);
  assert.deepEqual(titles(set("monitor.post_s", 61)), [["warn", "Quiet time is longer than the longest event", "Event recording"]]);
  assert.deepEqual(titles(copy(healthy, (next) => { next.read.preset = { lastApplied: "rail-bogie", matches: "rail-bogie" }; })), [["warn", "Limit of rail-bogie", "Preset"]]);
  assert.deepEqual(titles(copy(healthy, (next) => { next.read.stored.errors = 1; })), [["bad", "Saving failed", ""]]);
  assert.equal(titles(NO_SENSOR)[0][0], "bad");
});

test("an event that has ended is not reported as active", () => {
  const ended = copy(MONITORING, (next) => { next.status.acquisition.state = "idle"; });
  assert.ok(!titles(ended).some(([, title]) => title === "Event active"));
});

test("the preset lists the settings that differ from it", () => {
  const own = presetView(MONITORING);
  assert.deepEqual([own.now, own.detail, own.changed.map((row) => [row.key, row.topic])], ["Own settings", "Changed after rail-carbody", [["range_g", "Measurement"]]]);
  assert.deepEqual(own.list.map((preset) => preset.mark), ["", "Applied, then changed", "", ""]);
  const first = presetView(FIRST_START);
  assert.deepEqual([first.now, first.changed, first.list[0].mark, first.list[0].summary.includes("\u00b12 g")], ["machine", [], "In use", true]);
});

test("without a capture the page does not claim to monitor", () => {
  for (const [phase, detail] of [["armed", "Last state: armed"], ["learning", "Learned 71 of 7,200 windows"]]) {
    const cell = cellsOf(copy(MONITORING, (next) => { next.status.acquisition.state = "idle"; next.status.learning.phase = phase; })).Monitoring;
    assert.deepEqual([cell.value, cell.level, cell.detail], ["Paused", "", detail]);
  }
  // "off" is also the start value before the first window. It does not mean that the triggers are off.
  const fresh = cellsOf(copy(FIRST_START, (next) => { next.status.learning.phase = "off"; })).Monitoring;
  assert.deepEqual([fresh.value, fresh.level], ["Not started", ""]);
  const learning = cellsOf(copy(MONITORING, (next) => { next.status.learning.phase = "learning"; })).Monitoring;
  assert.deepEqual([learning.value, learning.progress], ["Learning", 71 / 7200]);
});

test("the state of the node is apart from the one of the machine", () => {
  for (const node of [MONITORING, FIRST_START, NO_SENSOR, LEARNING]) {
    assert.deepEqual(summary(node).map((cell) => cell.group), ["Node", "Node", "Node", "Machine", "Machine"]);
  }
  const text = (node, title) => findings(node).find((f) => f.title === title).text;
  assert.match(text(MONITORING, "3 lost blocks"), /not of the machine/);
  assert.match(text(MONITORING, "Event active"), /check the node before the machine/);
  assert.doesNotMatch(text(copy(MONITORING, (next) => { next.status.losses.blocks = 0; }), "Event active"), /check the node/);
});

test("a deflection at the measuring range is a finding of the node", () => {
  // The range in use counts (8 g), not the one that waits (4 g).
  const peak = (g) => copy(QUIET, (next) => { next.status.window.peak[1] = g * 9.80665; });
  assert.deepEqual(titles(peak(7.5)), []);
  assert.deepEqual(titles(peak(7.7)), [["warn", "Y at the range limit", "Measurement"]]);
  assert.deepEqual([cellsOf(peak(7.7))["Data quality"].value, cellsOf(peak(7.7))["Data quality"].level], ["Y at the range limit", "warn"]);
  assert.deepEqual(titles(copy(peak(7.7), (next) => { next.status.acquisition.state = "idle"; })).filter(([level]) => level), []);
});

test("learning shows the time that is left", () => {
  assert.equal(learningLeft(LEARNING), 1500);
  assert.equal(cellsOf(LEARNING).Monitoring.detail, "About 25 min left, 2,100 of 3,600 windows");
  assert.deepEqual(titles(LEARNING), [["", "Learning what is normal", "Learning"]]);
  const left = (learnedWindows, learnWindows) => cellsOf(copy(LEARNING, (next) => { Object.assign(next.status.learning, { learnedWindows, learnWindows }); })).Monitoring.detail.split(",")[0];
  assert.deepEqual([left(0, 604800), left(0, 86400), left(3555, 3600), left(3599, 3600), left(3600, 3600), left(3700, 3600)],
    ["About 7 d left", "About 24 h left", "About 50 s left", "About 10 s left", "Almost ready", "Almost ready"]);
});

test("an event is explained with its cause, its limit and the range it was compared with", () => {
  const words = (change) => explainTrigger(copy(MONITORING, ({ read, status }) => change(status.trigger, status, read)));
  assert.equal(words(() => {}), "The strongest deflection in direction Z is larger than normal, as from a knock. Peak 5.25 m/s\u00b2, the trigger is at 3.5 m/s\u00b2. "
    + "The normal range was learned before the last restart, from 2 h of operation.");
  assert.match(words((trigger) => { trigger.threshold = 2; }), /lowest trigger from the settings/);
  assert.match(words((trigger) => { Object.assign(trigger, { feature: "rms", reason: "below", threshold: 0.3 }); }), /^The vibration in direction Z is weaker.*0\.3 m\/s\u00b2\. The normal range/);
  assert.match(words((trigger) => { trigger.reason = "sustained"; }), /between the usual impacts in direction Z stayed high/);
  assert.match(words((trigger) => { trigger.feature = "kurtosis"; }), /Kurtosis 5\.25, the trigger is at 3\.5\./);
  assert.match(words((trigger, status) => { status.learning.bandSource = "learned"; }), /learned since the start, from 2 h/);
  assert.equal(words((trigger) => { Object.assign(trigger, { axis: null, reason: "rhythmMissing" }); }), "An impact of the learned rhythm did not come.");
  assert.equal(explainTrigger(FIRST_START), null);
});

test("every preset of the firmware names its use", () => {
  assert.ok(presetView(MONITORING).list.every((preset) => preset.use));
  const other = copy(MONITORING, (next) => { next.describe.presets.press = { summary: "press", warning: null }; });
  assert.equal(presetView(other).list.at(-1).use, "");
});

/* The node's own capture */
test("the page starts and stops only a capture of the node itself", () => {
  const does = (node) => captureControl(node).action;
  assert.deepEqual([FIRST_START, MONITORING, shellCapture(MONITORING), NO_SENSOR].map(does), ["start", "stop", "", ""]);
  assert.match(captureControl(NO_SENSOR).text, /sensor/);
  for (const [owner, text] of [["classic", /Another program/], ["preview", /USB preview/], ["gsvmulti", /Another program/]]) {
    const control = captureControl(copy(MONITORING, (next) => { next.status.acquisition.owner = owner; }));
    assert.equal(control.action, "", owner);
    assert.match(control.text, text);
  }
  assert.equal(does(copy(FIRST_START, (next) => { next.status.data.mode = "gsvmulti"; })), "");
});

test("start, stop and a new capture are single requests, judged after a reading", async () => {
  const sent = [], connect = async (node, answer = null) => {
    const session = new NodeSession(() => {}, IDLE), transport = new SimulatedTransport(node, { delayMs: 0 }), { exchange } = transport;
    transport.exchange = async (message) => {
      if (/^acquisition/.test(message.op)) { sent.push([message.op, message.deviceId]); if (answer) return answer(message, () => exchange.call(transport, message)); }
      return exchange.call(transport, message);
    };
    await session.connect(async () => transport);
    return session;
  };
  const { deviceId } = FIRST_START.describe;
  const session = await connect(FIRST_START);
  let record = await session.control(["start"]);
  assert.deepEqual([captureOutcome(record, session.node).level, session.node.status.acquisition.owner, session.writing], ["ok", "autonomous", false]);
  record = await session.control(["stop", "start"]);
  assert.deepEqual([captureOutcome(record, session.node).title, session.node.status.acquisition.epoch], ["The node measures", 2]);
  record = await session.control(["stop"]);
  assert.deepEqual([captureOutcome(record, session.node).title, session.node.status.acquisition.owner], ["The capture has ended", null]);
  assert.deepEqual(sent.splice(0), ["start", "stop", "start", "stop"].map((step) => [`acquisition.${step}`, deviceId]));

  // A program that shared the capture goes on with it. Then no new one starts.
  const shared = await connect(MONITORING, async (message, answer) => ({ ...await answer(), acquisition: { owner: "classic", epoch: 1 } }));
  record = await shared.control(["stop", "start"]);
  assert.deepEqual([sent.splice(0).length, captureOutcome(record, shared.node).title], [1, "No new capture started"]);
  assert.match(captureOutcome(record, shared.node).text, /^Another program shares the earlier capture and goes on with it until it closes\. After that the node measures nothing\./);
  record = await shared.control(["stop"]);
  assert.deepEqual([sent.splice(0).length, captureOutcome(record, shared.node).title], [1, "The capture goes on"]);

  // A lost reply: nothing is repeated, the reading says what the node does.
  const lost = await connect(FIRST_START, async (message, answer) => { await answer(); throw new Error("The node did not answer within 8 s."); });
  record = await lost.control(["start"]);
  const outcome = captureOutcome(record, lost.node);
  assert.deepEqual([sent.splice(0).length, outcome.level, /not repeated\. The node measures now/.test(outcome.text)], [1, "warn", true]);
  assert.match(captureOutcome(record, null).text, /next reading/);

  const busy = await connect(FIRST_START, async ({ requestId }) => ({ ...EXAMPLES["acquisition-start-busy"].reply, requestId }));
  record = await busy.control(["start"]);
  assert.deepEqual([captureOutcome(record, busy.node).title, captureOutcome(record, busy.node).text],
    ["The capture did not start", "Another preview is open. Close it, or wait a few seconds. The node does not measure now."]);
  for (const s of [session, shared, lost, busy]) await s.disconnect();
});

test("a capture request is judged only by a complete answer and a later reading", async () => {
  const record = { deviceId: MONITORING.describe.deviceId, step: "start", stopped: false, answeredAt: 1000, error: null, reply: { ok: true, acquisition: { owner: "autonomous", epoch: 2 } } };
  const at = (node, time) => ({ ...node, at: time }), idle = copy(MONITORING, ({ status }) => { Object.assign(status.acquisition, { owner: null, state: "idle" }); });
  assert.equal(captureOutcome(record, at(idle, 1001)).title, "The capture ended again");
  // An older reading, or the one of another node, says nothing about it.
  assert.equal(captureOutcome(record, at(idle, 999)).title, "The node measures");
  assert.equal(captureOutcome({ ...record, deviceId: "esp-00000000beef" }, at(idle, 1001)).title, "The node measures");
  const stop = { ...record, step: "stop", reply: { ok: true, acquisition: { owner: "autonomous", epoch: 2 } } };
  assert.equal(captureOutcome(stop, at(MONITORING, 1001)).title, "The capture has not ended yet");
  // Lost between stop and start: the person must know that the first part was done.
  const lost = { ...record, stopped: true, reply: null, error: new Error("The USB connection was lost.") };
  assert.match(captureOutcome(lost, at(MONITORING, 999)).text, /^The USB connection was lost\. The earlier capture was stopped\. .*Connect again/);
  assert.match(captureOutcome({ ...lost, error: null, reply: EXAMPLES["acquisition-start-busy"].reply }, at(idle, 1001)).text, /The earlier capture was stopped\. The node does not measure now\.$/);
  // Waiting after an error: a stop ends the waiting.
  const waiting = copy(idle, ({ status }) => { status.acquisition.restarting = true; });
  assert.deepEqual([captureControl(waiting).action, /waits to start/.test(captureControl(waiting).text)], ["stop", true]);
});

test("one capture request at a time, and no older reading after it", async () => {
  const transport = new SimulatedTransport(FIRST_START, { delayMs: 0 }), { exchange } = transport, sent = [];
  let hold = null;
  transport.exchange = async (message) => {
    sent.push(message.op);
    const reply = await exchange.call(transport, message);
    if (message.op === hold?.op) { const { until } = hold; hold = null; await until; }
    return reply;
  };
  const session = new NodeSession(() => {}, IDLE);
  await session.connect(async () => transport);
  // This reading has its values already when the capture starts.
  let go;
  hold = { op: "status", until: new Promise((resolve) => { go = resolve; }) };
  const reading = session.refresh();
  await pause(20);
  const first = session.control(["start"]);
  assert.deepEqual([await session.control(["stop"]), await session.write({ range_g: 4 }, 0), session.capturing], [null, null, true]);
  const owners = [];
  session.onChange = () => { if (session.node) owners.push([session.writing, session.node.status.acquisition.owner]); };
  go();
  await Promise.all([reading, first]);
  assert.deepEqual(sent.filter((op) => /^(acq|apply)/.test(op)), ["acquisition.start"]);
  assert.deepEqual(owners, [[false, "autonomous"]]);
  await session.disconnect();
});

/* First start */
const doneOf = (node, choices) => guideSteps(node, choices).filter((step) => step.done).map((step) => step.id);
const stepOf = (node, choices, id) => guideSteps(node, choices).find((step) => step.id === id);

test("the guide opens by itself only on a node that never measured", () => {
  assert.deepEqual([FIRST_START, MONITORING, LEARNING].map(isFirstStart), [true, false, false]);
});

test("the guide leads from the first capture to the hand-over", () => {
  let choices = GUIDE_START;
  assert.deepEqual(doneOf(FIRST_START, choices), []);
  assert.deepEqual([stepOf(FIRST_START, choices, "signal").capture, stepOf(FIRST_START, choices, "signal").commands], [["start"], []]);
  assert.deepEqual(stepOf(shellCapture(FIRST_START), choices, "signal").commands, ["acquisition start"]);
  assert.deepEqual(doneOf(LEARNING, choices), ["signal"]);
  // The default values equal a preset. The step still waits for a choice.
  choices = { ...choices, preset: "rail-bogie" };
  assert.deepEqual(stepOf(shellOnly(LEARNING), choices, "preset").commands, ["acquisition stop", "preset rail-bogie", "acquisition start"]);
  choices = { ...choices, preset: "machine" };
  assert.deepEqual(doneOf(LEARNING, choices), ["signal", "preset"]);
  assert.equal(stepOf(LEARNING, choices, "learn").progress, 2100 / 3600);
  // Ready without the confirmed healthy run is not done, and neither is the opposite.
  const armed = copy(LEARNING, (next) => { Object.assign(next.status.learning, { phase: "armed", learnedWindows: 3600, bandSource: "learned", bandWindows: 3600 }); next.status.events = 4; });
  assert.deepEqual(doneOf(armed, choices), ["signal", "preset"]);
  choices = { ...choices, healthy: true };
  assert.deepEqual(doneOf(LEARNING, choices), ["signal", "preset"]);
  choices = followNode(LEARNING, choices);
  assert.equal(choices.events, null);
  assert.deepEqual(doneOf(armed, choices), ["signal", "preset", "learn"]);
  // Earlier events do not count as the test.
  choices = followNode(armed, choices);
  assert.deepEqual([choices.events, doneOf(armed, choices).includes("knock")], [4, false]);
  assert.deepEqual(followNode(armed, choices), choices);
  const knocked = copy(armed, (next) => { next.status.events = 5; });
  assert.deepEqual(doneOf(knocked, choices), ["signal", "preset", "learn", "knock"]);
  const hand = stepOf(knocked, choices, "hand");
  assert.deepEqual([hand.commands, hand.plan], [[], { changes: { "acquisition.autostart": true } }]);
  assert.deepEqual(stepOf(shellOnly(knocked), choices, "hand").commands, ["acquisition autostart on"]);
  assert.deepEqual(Object.fromEntries(hand.summary)["Knock test"], "Event reported");
  assert.match(hand.text, /^The node is ready.*power cut/);
  const started = copy(knocked, (next) => { next.read.fields["acquisition.autostart"].set = true; });
  assert.ok(!doneOf(started, choices).includes("hand"));
  assert.equal(doneOf(started, { ...choices, copied: true }).length, 5);
  // A restart, a baseline reset and the learning after it need a new confirmation and a new knock.
  const restarted = copy(knocked, (next) => { next.describe.bootId = "11111111"; });
  const again = copy(knocked, (next) => { Object.assign(next.status.learning, { phase: "learning", learnedWindows: 5 }); });
  for (const node of [restarted, again]) {
    const after = followNode(node, { ...choices, copied: true });
    assert.deepEqual([after.healthy, after.copied, after.events], [false, false, null]);
    assert.deepEqual(doneOf(knocked, followNode(knocked, after)), ["signal", "preset"]);
    const confirmed = followNode(knocked, { ...followNode(knocked, after), healthy: true });
    assert.deepEqual([confirmed.events, doneOf(knocked, confirmed).includes("knock")], [5, false]);
  }
});

test("the guide names what stops it", () => {
  const signal = (node) => stepOf(node, GUIDE_START, "signal");
  assert.match(signal(NO_SENSOR).text, /^Sensor not detected|^Unsupported sensor/);
  assert.deepEqual(signal(NO_SENSOR).commands, []);
  assert.match(signal(MONITORING).text, /3 lost blocks/);
  assert.deepEqual([signal(MONITORING).capture, signal(MONITORING).commands], [["stop", "start"], []]);
  assert.deepEqual(signal(shellCapture(MONITORING)).commands, ["acquisition stop", "acquisition start"]);
  // The shell cannot restart the capture of another program.
  const foreign = copy(MONITORING, (next) => { next.status.acquisition.owner = "classic"; });
  assert.deepEqual([signal(foreign).commands, signal(foreign).capture, /Another program/.test(signal(foreign).text)], [[], undefined, true]);
  const off = copy(LEARNING, (next) => { next.read.fields["monitor.enabled"].set = false; });
  assert.deepEqual(stepOf(shellOnly(off), GUIDE_START, "learn").commands, ["trigger on"]);
  assert.deepEqual(stepOf(off, GUIDE_START, "learn").plan, { changes: { "monitor.enabled": true } });
  const text = copy(FIRST_START, (next) => { next.read.fields["data.mode"].set = "gsvmulti"; });
  assert.deepEqual(signal(noConnect(text)).commands, ["mode monitor", "acquisition start"]);
  assert.deepEqual([signal(text).plan, signal(text).commands], [{ changes: { "data.mode": "monitor" } }, []]);
  // Another data format starts no learning, so it needs no healthy run.
  const learn = stepOf(text, GUIDE_START, "learn");
  assert.deepEqual([learn.plan, learn.confirm], [{ changes: { "data.mode": "monitor" } }, false]);
  assert.deepEqual(stepOf(shellOnly(text), { ...GUIDE_START, preset: "rail-bogie" }, "preset").commands, ["preset rail-bogie", "mode monitor", "acquisition start"]);
});

test("lost event frames of an earlier capture do not block the guide", () => {
  const lossy = copy(LEARNING, (next) => { next.status.losses.eventFrames = 2; });
  assert.deepEqual(doneOf(lossy, GUIDE_START), ["signal"]);
  const cell = cellsOf(lossy)["Data quality"];
  assert.deepEqual([cell.value, cell.level, cell.detail], ["2 lost event frames", "warn", "Since the node started"]);
  assert.deepEqual(titles(lossy)[0], ["warn", "2 lost event frames", ""]);
});

test("own changes after the preset do not lead back to it", () => {
  const choices = { ...GUIDE_START, preset: "rail-carbody" };
  const step = stepOf(QUIET, choices, "preset");
  assert.deepEqual([step.done, step.text], [true, "rail-carbody is in the node, with own values for measuring range."]);
});

test("a preset that starts the learning anew asks for a healthy run", () => {
  const confirm = (node, preset) => stepOf(shellOnly(node), { ...GUIDE_START, preset }, "preset").confirm;
  // The rail presets share the learning settings, machine has others.
  assert.deepEqual([confirm(QUIET, "rail-bogie"), confirm(QUIET, "machine"), confirm(LEARNING, "rail-bogie")], [false, true, true]);
});

test("the preview of the page is not another program", () => {
  const preview = copy(LEARNING, (next) => { next.status.acquisition.owner = "preview"; });
  const step = stepOf(shellOnly(preview), { ...GUIDE_START, preset: "rail-bogie" }, "preset");
  assert.deepEqual([step.commands, /Stop the preview first/.test(step.text)], [["preset rail-bogie", "acquisition start"], true]);
  // The page asks to stop the preview first. Only the shell takes its capture over.
  assert.deepEqual([stepOf(preview, GUIDE_START, "learn").commands, stepOf(preview, GUIDE_START, "learn").capture], [[], undefined]);
  assert.deepEqual(stepOf(shellCapture(preview), GUIDE_START, "learn").commands, ["acquisition start"]);
  assert.equal(stepOf(preview, GUIDE_START, "learn").progress, undefined);
});

test("the basis of a continuous band is limited to its memory", () => {
  const basis = (change) => explainTrigger(copy(MONITORING, ({ read, status }) => { status.learning.bandWindows = 172800; change(read); }));
  assert.match(basis(() => {}), /from 24 h of operation/);
  assert.match(basis((read) => { read.fields["monitor.mode"].active = "fixed"; }), /from 2 d of operation/);
});

test("the hand-over does not claim more than there is", () => {
  const facts = (node) => Object.fromEntries(stepOf(node, GUIDE_START, "hand").summary);
  assert.match(stepOf(FIRST_START, GUIDE_START, "hand").text, /not finished/);
  assert.deepEqual([facts(FIRST_START)["Normal range"], facts(FIRST_START).Settings], ["Not learned", "Defaults"]);
  const early = copy(LEARNING, (next) => { Object.assign(next.status.learning, { bandSource: "learned", bandWindows: 600 }); });
  assert.equal(facts(early)["Normal range"], "Still learning");
});

test("every change that starts the learning anew asks for a healthy run", () => {
  const relearns = (draft) => reviewDraft(MONITORING, draft).relearns;
  assert.deepEqual([{ "monitor.learn_s": 60 }, { "monitor.mode": "fixed" }, { "monitor.impact_z": 4 }, { "monitor.k": 5 }, {}].map(relearns), [true, true, true, false, false]);
  assert.ok(reviewDraft(MONITORING, { "monitor.impact_z": 4 }).notes.some(({ text }) => text.includes("learns anew")));
});

test("durations are exact", () => {
  assert.deepEqual([0, 30, 90, 600, 3600, 5400, 86400, 604800].map(duration), ["0 s", "30 s", "90 s", "10 min", "1 h", "90 min", "24 h", "7 d"]);
});

/* Draft */
test("a draft shows the planned value and keeps the one of the node", () => {
  const draft = { "monitor.k": 6, range_g: 2, "spectrum.interval_s": 0 };
  const rows = Object.fromEntries(settingGroups(MONITORING, draft).flatMap((g) => g.rows).map((row) => [row.key, row]));
  assert.deepEqual([rows["monitor.k"].planned, rows["monitor.k"].shown, rows["monitor.k"].note], [true, "6 spreads", "Now 4 spreads"]);
  assert.deepEqual([rows.range_g.shown, rows.range_g.note, rows["spectrum.interval_s"].shown], ["\u00b12 g", "Set to \u00b14 g, \u00b18 g in use", "Off"]);
  assert.deepEqual([rows["monitor.pre_s"].planned, rows["monitor.pre_s"].shown], [false, "5 s"]);
  assert.deepEqual(pruneDraft(MONITORING, { "monitor.k": 4, "monitor.pre_s": 3, "sensor.rate_hz": 1 }), { "monitor.pre_s": 3 });
});

test("every slider keeps to the limits and offers the value of the node", () => {
  for (const node of [MONITORING, FIRST_START]) {
    for (const row of settingGroups(node).flatMap((g) => g.rows).filter((r) => r.editable && r.stops)) {
      const field = node.describe.fields[row.key];
      assert.ok(row.stops.every((v) => valueError(row.key, field, v) === ""), row.key);
      assert.ok(row.stops.includes(row.value), row.key);
      assert.deepEqual(row.stops, [...row.stops].sort((a, b) => a - b));
    }
  }
  assert.equal(rowsOf(NO_SENSOR).range_g.editable, false);
  assert.equal(rowsOf(MONITORING)["sensor.rate_hz"].editable, false);
});

test("typed values accept units, a decimal comma and nothing else", () => {
  const read = (key, text) => parseValue(key, MONITORING.describe.fields[key], text);
  for (const [key, text, value] of [["monitor.learn_s", "2 h", 7200], ["monitor.learn_s", "90", 90], ["monitor.learn_s", "10min", 600], ["monitor.quantile", "99,5 %", 0.995],
    ["monitor.k", "3.5", 3.5], ["monitor.k", "3,5 spreads", 3.5], ["monitor.floor_rms", "0.2 m/s\u00b2", 0.2], ["sensor.spi_clock_hz", "5 MHz", 5e6], ["spectrum.interval_s", "Off", 0],
    ["monitor.k", "abc", null], ["monitor.k", "3 g", null], ["monitor.learn_s", "2 weeks", null], ["monitor.k", "off", null], ["monitor.k", "-3", null]]) {
    assert.equal(read(key, text), value, `${key} ${text}`);
  }
  // The page writes thousands with a comma. Read as a decimal comma, 2,000 s became 2 s.
  for (const [key, text, value] of [["spectrum.interval_s", "2,000 s", 2000], ["monitor.learn_s", "604,800", 604800], ["monitor.k", "0,125", 0.125], ["monitor.k", "3,50", 3.5], ["monitor.floor_rms", "1,125 m/s\u00b2", 1.125],
    ["monitor.impact_z", "5 \u03c3", 5], ["monitor.impact_z", "5 sigma", 5]]) assert.equal(read(key, text), value, `${key} ${text}`);
  // A decimal value above 999 is therefore shown without the comma.
  const loud = copy(MONITORING, ({ read }) => { read.fields["monitor.floor_peak"].set = read.fields["monitor.floor_peak"].active = 1500; });
  const { shown } = settingGroups(loud).flatMap((g) => g.rows).find((r) => r.key === "monitor.floor_peak");
  assert.deepEqual([shown, read("monitor.floor_peak", shown)], ["1500 m/s\u00b2", 1500]);
  // Every value the page shows can be typed again.
  for (const row of settingGroups(MONITORING).flatMap((g) => g.rows).filter((r) => r.editable && r.stops)) assert.equal(read(row.key, row.shown), row.value, row.key);
  const error = (key, value) => valueError(key, MONITORING.describe.fields[key], value);
  assert.deepEqual([error("monitor.pre_s", 11), error("monitor.pre_s", 2.5), error("monitor.k", null), error("range_g", 3), error("monitor.k", 5)],
    ["Allowed: 0 to 10 s", "Use a whole number", "Allowed: 0.5 to 20 spreads", "Allowed: \u00b12 g, \u00b14 g, \u00b18 g, \u00b116 g", ""]);
  // The node takes 0 or 2 to 8 here (impact::z_min) but describes only 0 to 8.
  assert.deepEqual([0, 1, 2, 8, 9].map((v) => error("monitor.impact_z", v)), ["", "Allowed: Off, or 2 to 8 \u03c3", "", "", "Allowed: Off, or 2 to 8 \u03c3"]);
});

test("the review names consequences and the shell commands", () => {
  const review = reviewDraft(MONITORING, { "monitor.learn_s": 5400, "monitor.quantile": 0.998, "monitor.floor_kurtosis": 10, "monitor.drop": true, "sensor.spi_clock_hz": 2e6 });
  assert.deepEqual(review.commands, ["acquisition stop", "trigger learn 90m", "trigger drop on", "trigger quantile 99.8", "trigger floor kurt 10", "spi clock 2", "acquisition start"]);
  assert.deepEqual(review.changes[0], { key: "monitor.learn_s", label: "Learning time", from: "2 h", to: "90 min", when: "Next 1 s window", command: "trigger learn 90m" });
  assert.ok(review.notes.some(({ text }) => text.includes("reports no events for 90 min")));
  assert.ok(review.notes.some(({ text }) => text.includes("only without a capture")));
  const settled = copy(MONITORING, ({ read }) => { read.activation.waiting = null; });
  const levels = (draft) => reviewDraft(settled, draft).notes.map(({ key, level }) => [key, level]);
  assert.deepEqual(levels({ "monitor.post_s": 60, "monitor.max_s": 30 }), [["monitor.post_s", "warn"]]);
  assert.ok(levels({ "data.mode": "gsvmulti", "data.output": "tcp" }).some(([key, level]) => key === "data.output" && level === "bad"));
  assert.deepEqual(levels({ "monitor.k": 5 }), []);
  // Every writable setting has a command.
  const other = { boolean: (v) => !v, choice: (v, f) => f.options.find((o) => o !== v) };
  const all = Object.fromEntries(Object.entries(MONITORING.describe.fields).filter(([, f]) => f.writable).map(([key, f]) => {
    const { set } = MONITORING.read.fields[key];
    return [key, other[f.type]?.(set, f) ?? (set === f.min ? f.min + 1 : f.min)];
  }));
  assert.equal(reviewDraft(MONITORING, all).commands.filter((c) => !/^acquisition (stop|start)$/.test(c)).length, Object.keys(all).length);
});

test("data format and output change in an order the node accepts", () => {
  const from = (mode, output) => copy(MONITORING, (next) => { next.read.fields["data.mode"].set = mode; next.read.fields["data.output"].set = output; });
  // The capture belongs to the node, so the commands stop it. GSVmulti refuses to start it again.
  assert.deepEqual(reviewDraft(from("raw", "tcp"), { "data.mode": "gsvmulti", "data.output": "usb" }).commands, ["acquisition stop", "output usb", "mode gsvmulti"]);
  assert.deepEqual(reviewDraft(from("gsvmulti", "usb"), { "data.mode": "raw", "data.output": "tcp" }).commands, ["acquisition stop", "mode raw", "output tcp", "acquisition start"]);
  const foreign = copy(from("raw", "usb"), (next) => { next.status.acquisition.owner = "classic"; });
  assert.deepEqual(reviewDraft(foreign, { "data.mode": "monitor" }).commands, ["mode monitor"]);
});

test("the node checks a draft in lines that fit the shell", async () => {
  const draft = { range_g: 8, "monitor.pre_s": 3, "monitor.post_s": 10, "monitor.max_s": 120, "monitor.floor_rms": 0.75, "monitor.floor_kurtosis": 12, "monitor.learn_s": 604800,
    "monitor.horizon_s": 43200, "data.output": "usb", "data.mode": "gsvmulti" };
  const requests = checkRequests(MONITORING.describe.deviceId, draft);
  assert.ok(requests.length > 1);
  assert.deepEqual(Object.assign({}, ...requests.map((r) => r.changes)), draft);
  assert.deepEqual(Object.keys(requests[0].changes).slice(0, 2).sort(), ["data.mode", "data.output"]);
  // Firmware without apply has no frames either.
  const old = copy(MONITORING, ({ describe }) => { describe.operations.apply = false; });
  const port = new FakePort({ answer: (line) => {
    const message = JSON.parse(line.replace(/^setup /, ""));
    return `${JSON.stringify({ ...EXAMPLES[message.changes["monitor.pre_s"] === 11 ? "validate-out-of-range" : "validate"].reply, requestId: message.requestId })}\r\n`;
  } });
  const transport = await UsbTransport.open(port);
  const ask = (message) => transport.request(message);
  assert.equal((await checkDraft(ask, old, draft)).level, "ok");
  assert.equal((await checkDraft(ask, old, draft)).writable, undefined);
  assert.ok(port.lines.length > 1 && port.lines.every((line) => line.length <= 224 && line.includes('"op":"validate"')));
  assert.deepEqual(await checkDraft(ask, old, { "monitor.pre_s": 11 }), { level: "bad", text: "Before the trigger is outside the limits.", key: "monitor.pre_s" });
  await transport.close();
  assert.equal((await checkDraft(ask, old, draft)).level, "warn");
  const reply = (name) => checkDraft(async () => EXAMPLES[name].reply, MONITORING, { "sensor.spi_burst": "poll" });
  // This firmware supports every operation; an older one refuses validate as notSupported.
  const unsupported = await checkDraft(async () => ({ ...EXAMPLES["unknown-operation"].reply, op: "validate", error: "notSupported" }), MONITORING, { "sensor.spi_burst": "poll" });
  assert.deepEqual([(await reply("validate-busy")).level, (await reply("validate-conflict")).level, unsupported.level], ["warn", "bad", ""]);
});

/* Writing */
const CHANGES = { "monitor.k": 5, "monitor.pre_s": 3 };
// A node behind a shell port that takes changes. before(message, node) may change the node or
// return a reply of its own: text, or null for silence.
// Firmware before connection.apply.
function noConnect(node) { return copy(node, ({ describe }) => { delete describe.operations["connection.apply"]; }); }
function writableNode({ before = () => undefined, start = MONITORING } = {}) {
  const simulator = new SimulatedTransport(start, { delayMs: 0 }), node = simulator.scenario, asked = [];
  const answer = (line) => {
    const message = JSON.parse(line.slice(6)), { op, requestId } = message;
    asked.push(message);
    const own = before(message, node, simulator);
    if (own !== undefined) return own;
    const { protocol, deviceId, bootId } = node.describe;
    const reply = ["validate", "apply", "connection.apply"].includes(op) ? { protocol, op, ok: false, deviceId, bootId, ...simulator.change(message) } : node[op];
    return `${JSON.stringify({ ...reply, requestId })}\r\n`;
  };
  const port = new FakePort({ answer });
  return { node, asked, port, simulator, applies: () => asked.filter(({ op }) => op === "apply") };
}
// A failed assertion must not leave a session open, or the run would never end.
const open = [];
afterEach(async () => { for (const session of open.splice(0)) await session.disconnect(); });
async function connected(device, options = { timeoutMs: 150 }) {
  const session = new NodeSession(() => {}, IDLE);
  open.push(session);
  await session.connect(() => UsbTransport.open(device.port, options));
  assert.equal(session.state, "connected");
  return session;
}
const outcomeOf = (session, record) => { const { level, title, settled } = writeOutcome(record, session.node); return { level, title, settled }; };
const NOTHING = "Nothing was written";

test("a write is one request on the revision that was read, and only the reading confirms it", async () => {
  const device = writableNode(), session = await connected(device);
  assert.deepEqual(device.applies(), []);
  const record = await session.write(CHANGES, session.node.read.configRev);
  const [apply] = device.applies();
  assert.equal(device.applies().length, 1);
  assert.deepEqual([apply.baseRev, apply.deviceId, apply.changes], [7, MONITORING.describe.deviceId, CHANGES]);
  assert.match(apply.requestId, /^w-[0-9a-f]{16}$/);
  assert.deepEqual(device.asked.slice(-3).map(({ op }) => op), ["describe", "read", "status"]);
  assert.deepEqual(outcomeOf(session, record), { level: "ok", title: "2 settings written and read back", settled: true });
  assert.equal(session.writing, false);
  assert.deepEqual(pruneDraft(session.node, CHANGES), {});
  // The same reply without the reading is not a success.
  const before = { ...session.node, at: record.answeredAt - 1 };
  assert.deepEqual([writeOutcome(record, before).level, writeOutcome(record, null).level], ["warn", "warn"]);
  await session.disconnect();
});

test("two writes never share an ID, also after the page was loaded again", async () => {
  const device = writableNode(), session = await connected(device);
  await session.write({ "monitor.k": 5 }, 7);
  await session.write({ "monitor.k": 6 }, 8);
  assert.equal(new Set(device.applies().map((a) => a.requestId)).size, 2);
  await session.disconnect();
});

test("a value changed by something else between check and write stops the write", async () => {
  const device = writableNode({ before: ({ op }, node, simulator) => {
    if (op === "apply" && node.read.configRev === 7) simulator.change({ op, baseRev: 7, changes: { "monitor.k": 9 } });
  } });
  const session = await connected(device);
  const record = await session.write(CHANGES, 7);
  assert.equal(record.reply.error, "staleRevision");
  assert.deepEqual(outcomeOf(session, record), { level: "warn", title: NOTHING, settled: true });
  assert.equal(device.applies().length, 1);
  assert.equal(session.node.read.fields["monitor.pre_s"].set, 5);
  assert.equal(session.node.read.configRev, 8); // the review can start again from here
  await session.disconnect();
});

test("a refused write names every setting and changes nothing", async () => {
  const device = writableNode(), session = await connected(device);
  const record = await session.write({ "monitor.k": 99, "monitor.pre_s": 11 }, 7), outcome = writeOutcome(record, session.node);
  assert.deepEqual([outcome.level, outcome.title], ["bad", NOTHING]);
  assert.equal(outcome.text.match(/is outside the limits/g).length, 2);
  assert.equal(session.node.read.configRev, 7);
  await session.disconnect();
});

for (const [name, arrives] of [["arrived", true], ["did not arrive", false]]) {
  test(`a lost reply: the reading tells that the change ${name}`, async () => {
    const device = writableNode({ before: (message, _, simulator) => {
      if (message.op !== "apply") return undefined;
      if (arrives) simulator.change(message);
      return '{"protocol":1,"req\r\n'; // cut off
    } });
    const session = await connected(device), record = await session.write(CHANGES, 7);
    assert.equal(record.error.code, "badReply");
    assert.deepEqual(outcomeOf(session, record), arrives
      ? { level: "ok", title: "2 settings written and read back", settled: true } : { level: "bad", title: NOTHING, settled: true });
    assert.equal(device.applies().length, 1); // no blind repetition
    await session.disconnect();
  });
}

test("a cable pulled during the write leaves the answer open until the node is read again", async () => {
  const device = writableNode({ before: (message, _, simulator) => {
    if (message.op !== "apply") return undefined;
    simulator.change(message);
    setTimeout(() => device.port.unplug(), 5);
    return null;
  } });
  const session = await connected(device), record = await session.write(CHANGES, 7);
  assert.deepEqual([session.state, session.writing], ["lost", false]);
  assert.deepEqual(outcomeOf(session, record), { level: "warn", title: "Not confirmed", settled: false });
  assert.equal(await session.write(CHANGES, 7), null); // nothing to write to
  const again = await connected(writableNode({ start: device.node }));
  assert.equal(outcomeOf(again, record).level, "ok");
  const other = await connected(writableNode());
  assert.deepEqual(outcomeOf(other, record), { level: "bad", title: NOTHING, settled: true });
  // Another board with the very same values proves nothing.
  const stranger = copy(again.node, ({ describe }) => { describe.deviceId = "esp-ffffffffffff"; });
  assert.equal(writeOutcome(record, stranger).level, "warn");
  await again.disconnect();
  await other.disconnect();
});

test("values that differ after the write are not reported as success", async () => {
  const device = writableNode({ before: ({ op }, node) => {
    if (op === "read" && node.read.configRev === 8) node.read.fields["monitor.pre_s"].set = 4;
  } });
  const session = await connected(device), record = await session.write(CHANGES, 7), outcome = writeOutcome(record, session.node);
  assert.equal(record.reply.ok, true);
  assert.deepEqual([outcome.level, outcome.settled], ["bad", true]);
  assert.match(outcome.text, /Before the trigger/);
  await session.disconnect();
});

test("a change that the flash refused is in use but not a success", async () => {
  const device = writableNode({ before: (message, node, simulator) => {
    if (message.op !== "apply") return undefined;
    simulator.change(message);
    node.read.stored.unsavedChanges = true;
    const { protocol, deviceId, bootId } = node.describe;
    return `${JSON.stringify({ protocol, requestId: message.requestId, op: "apply", ok: false, error: "notSaved", deviceId, bootId, configRev: 8, reason: "writeFailed" })}\r\n`;
  } });
  const session = await connected(device), record = await session.write(CHANGES, 7);
  assert.deepEqual(outcomeOf(session, record), { level: "bad", title: "In use, but not saved", settled: true });
  await session.disconnect();
});

test("a refused save counts by itself, from the reply or from the reading", async () => {
  const device = writableNode(), session = await connected(device), record = await session.write(CHANGES, 7);
  const reply = { ...record.reply, ok: false, error: "notSaved", reason: "timeout" };
  const unsaved = copy(session.node, ({ read }) => { read.stored.unsavedChanges = true; });
  const older = copy(session.node, ({ read }) => { read.stored.savedRev = 7; });
  for (const node of [unsaved, older]) assert.equal(writeOutcome({ ...record, reply }, node).title, "In use, but not saved");
  // The save was only late: the reading shows this revision in flash.
  assert.equal(writeOutcome({ ...record, reply }, session.node).level, "ok");
  assert.equal(writeOutcome({ ...record, reply: null }, unsaved).title, "In use, but not saved");
  await session.disconnect();
});

test("a lost reply on a node that has moved on is not called unwritten", async () => {
  const device = writableNode({ before: (message, _, simulator) => {
    if (message.op !== "apply") return undefined;
    simulator.change(message);
    simulator.change({ op: "apply", baseRev: 8, changes: { "monitor.k": 9, "monitor.pre_s": 1 } });
    return "\r\n";
  } });
  const session = await connected(device), record = await session.write(CHANGES, 7);
  assert.deepEqual(outcomeOf(session, record), { level: "bad", title: "The node has other values", settled: true });
  await session.disconnect();
});

test("a reading that began before the write never judges it", async () => {
  let silent = false;
  const device = writableNode({ before: ({ op }) => { if (op === "apply") silent = true; else if (silent && op === "describe") return null; } });
  const session = await connected(device, { timeoutMs: 60 });
  const reading = session.refresh(), record = await session.write(CHANGES, 7); // its own reading gets no answer
  await reading;
  assert.equal(record.reply.ok, true);
  assert.deepEqual(outcomeOf(session, record), { level: "warn", title: "Not confirmed", settled: false });
  assert.deepEqual([session.busy, session.writing], [false, false]);
  silent = false;
  await session.disconnect();
});

test("the write button needs this check, this revision and a confirmed healthy run", () => {
  const draft = { "monitor.k": 5 }, basis = reviewBasis(MONITORING), other = copy(MONITORING, ({ read }) => { read.configRev = 8; });
  const session = { state: "connected", writing: false, error: null, node: MONITORING };
  const plan = { draft, check: { writable: true, draft, basis: checkBasis(MONITORING) }, healthy: null, outcome: null };
  assert.equal(mayWrite(session, plan), true);
  for (const change of [{ state: "lost" }, { writing: true }, { error: new Error("x") }, { node: null }, { node: other }]) {
    assert.equal(mayWrite({ ...session, ...change }, plan), false, Object.keys(change)[0]);
  }
  for (const change of [{ check: null }, { check: { ...plan.check, writable: undefined } }, { draft: { ...draft } }, { outcome: { level: "warn", settled: false } }]) {
    assert.equal(mayWrite(session, { ...plan, ...change }), false, JSON.stringify(change));
  }
  // A finished write, also one that waits for the next capture, leaves the way free.
  assert.equal(mayWrite(session, { ...plan, outcome: { level: "ok", settled: false } }), true);
  assert.equal(mayWrite(session, { ...plan, outcome: { level: "bad", settled: true } }), true);
  const relearn = { "monitor.learn_s": 600 }, again = { ...plan, draft: relearn, check: { ...plan.check, draft: relearn } };
  assert.equal(mayWrite(session, again), false);
  assert.equal(mayWrite(session, { ...again, healthy: basis }), true);
  // The confirmation does not outlive the revision it was given for.
  assert.equal(mayWrite({ ...session, node: other }, { ...again, healthy: basis, check: { ...again.check, basis: checkBasis(other) } }), false);
  // A capture that began or ended since the check can change the answer of the node.
  const idle = copy(MONITORING, ({ status }) => { Object.assign(status.acquisition, { owner: null, state: "idle" }); });
  assert.equal(mayWrite({ ...session, node: idle }, plan), false);
  const port = { "data.output": "tcp" };
  const portPlan = { ...plan, draft: port, check: { ...plan.check, draft: port } };
  assert.equal(mayWrite({ ...session, node: noConnect(MONITORING) }, portPlan), false);
  assert.equal(mayWrite(session, portPlan), true);
  assert.equal(mayWrite(session, { ...portPlan, check: { ...portPlan.check, writable: undefined } }), false);
});

test("a change that waits says so until it is in use", async () => {
  const device = writableNode(), session = await connected(device);
  const record = await session.write({ range_g: 16 }, 7), outcome = writeOutcome(record, session.node);
  assert.deepEqual([outcome.level, outcome.settled], ["ok", false]);
  assert.match(outcome.text, /Not in use yet: Measuring range. In use from the next capture/);
  await session.disconnect();
});

test("without a capture a waiting change names the capture, not the next window", async () => {
  const device = writableNode(), session = await connected(device), record = await session.write(CHANGES, 7);
  const text = (state) => writeOutcome(record, copy(session.node, ({ read, status }) => {
    read.pending = ["monitor.k"];
    read.activation.waiting = "nextWindow";
    status.acquisition.state = state;
  })).text;
  assert.match(text("recording"), /In use from the next 1 s window\./);
  assert.match(text("idle"), /In use as soon as a capture runs\./);
  await session.disconnect();
});

test("one write at a time, and no reading in between", async () => {
  const device = writableNode(), session = await connected(device), count = device.asked.length;
  const first = session.write(CHANGES, 7);
  assert.equal(session.writing, true);
  assert.equal(await session.write(CHANGES, 7), null);
  await session.refresh();
  await first;
  assert.equal(device.applies().length, 1);
  assert.equal(device.asked.length, count + 4);
  await session.disconnect();
});

test("numbers in single precision count as the same value", () => {
  const node = copy(MONITORING, ({ read }) => { read.fields["monitor.floor_rms"].set = 0.1234568; });
  assert.deepEqual(pruneDraft(node, { "monitor.floor_rms": 0.123456789 }), {});
  assert.deepEqual(pruneDraft(node, { "monitor.floor_rms": 0.12346 }), { "monitor.floor_rms": 0.12346 });
});

test("the check covers the whole write and keeps the data port apart", async () => {
  const draft = { range_g: 8, "monitor.pre_s": 3, "monitor.post_s": 10, "monitor.max_s": 120, "monitor.floor_rms": 0.75, "monitor.floor_kurtosis": 12, "monitor.learn_s": 604800, "monitor.horizon_s": 43200 };
  const port = { "data.output": "tcp" }, mixed = { ...draft, ...port };
  assert.deepEqual(splitDraft(mixed, noConnect(MONITORING)), { op: "apply", write: draft, next: {}, shell: port });
  // Two requests: the settings first, because they do not need a free data port.
  assert.deepEqual(splitDraft(mixed, MONITORING), { op: "apply", write: draft, next: port, shell: {} });
  assert.deepEqual(splitDraft(port, MONITORING), { op: "connection.apply", write: port, next: {}, shell: {} });
  assert.deepEqual(splitDraft(port, noConnect(MONITORING)), { op: "apply", write: {}, next: {}, shell: port });
  const device = writableNode(), session = await connected(device), ask = (message) => session.transport.request(message);
  assert.deepEqual(await checkDraft(ask, session.node, draft), { level: "ok", text: "The node accepts these values.", key: "", writable: true });
  const checks = () => device.asked.filter(({ op }) => op === "validate");
  assert.deepEqual([checks().length, checks()[0].changes, checks()[0].baseRev], [1, draft, 7]);
  // A capture runs: the output has to wait, the rest does not.
  const both = await checkDraft(ask, session.node, { ...draft, "data.output": "tcp" });
  assert.deepEqual([both.level, both.writable, both.key], ["warn", true, "data.output"]);
  const spi = await checkDraft(ask, session.node, { ...draft, "sensor.spi_burst": "poll" });
  assert.deepEqual([spi.level, spi.writable, spi.busy], ["warn", undefined, true]);
  assert.equal((await checkDraft(ask, session.node, { "monitor.pre_s": 11 })).writable, undefined);
  // The node has moved on since the reading.
  device.node.read.configRev = 8;
  const late = await checkDraft(ask, session.node, draft);
  assert.deepEqual([late.level, late.writable], ["warn", undefined]);
  assert.equal(device.applies().length, 0);
  await session.disconnect();
});

test("data format and output are written together by their own request", async () => {
  const changes = { "data.mode": "monitor", "data.output": "tcp" };
  const device = writableNode({ start: FIRST_START }), session = await connected(device), ask = (message) => session.transport.request(message);
  assert.deepEqual(await checkDraft(ask, session.node, changes), { level: "ok", text: "The node accepts these values.", key: "", writable: true });
  const { op, write } = splitDraft(changes, session.node), { configRev } = session.node.read;
  const record = await session.write(write, configRev, planRequest(session.node, write), op);
  const sent = device.asked.filter((message) => message.op === "connection.apply");
  assert.deepEqual([sent.length, sent[0].changes, sent[0].baseRev, device.applies().length], [1, changes, configRev, 0]);
  assert.deepEqual(outcomeOf(session, record), { level: "ok", title: "2 settings written and read back", settled: true });
  assert.deepEqual([session.node.status.data.mode, session.node.status.data.output], ["monitor", "tcp"]);
  // A program on the data port: nothing changes, and the text says what to do.
  device.simulator.dataPortOpen = true;
  const refused = await session.write({ "data.output": "usb" }, configRev + 1, { changes: { "data.output": "usb" } }, op);
  const { title, text } = writeOutcome(refused, session.node);
  assert.deepEqual([title, text], ["Nothing was written", "Data output cannot change while a program is connected to the data port. Close that program, then write again."]);
  assert.equal(session.node.read.fields["data.output"].set, "tcp");
  // The values it has already are no change, so nothing stands in the way.
  const same = await session.write(changes, configRev + 1, { changes }, op);
  assert.deepEqual([same.reply.ok, same.reply.effect, session.node.read.configRev], [true, null, configRev + 1]);
  // During a capture the check refuses it already.
  const busy = await connected(writableNode());
  const check = await checkDraft((message) => busy.transport.request(message), busy.node, changes);
  assert.deepEqual([check.level, check.writable, check.busy], ["warn", undefined, true]);
  for (const own of [session, busy]) await own.disconnect();
});

test("the simulated node follows the refusals of the protocol examples", async () => {
  for (const name of ["connection-apply", "connection-apply-port-open"]) {
    const { request, reply } = EXAMPLES[name], simulator = new SimulatedTransport(FIRST_START, { delayMs: 0 });
    simulator.dataPortOpen = name.endsWith("open");
    const got = await simulator.request(request);
    assert.deepEqual([got.ok, got.error, got.field, got.reason, got.configRev, got.effect], [reply.ok, reply.error, reply.field, reply.reason, reply.configRev, reply.effect], name);
  }

  for (const name of ["validate-out-of-range", "validate-not-allowed", "validate-wrong-type", "validate-unknown-field", "validate-read-only", "validate-busy", "apply-stale", "apply-during-capture", "connection-apply-busy"]) {
    const { request, reply } = EXAMPLES[name], simulator = new SimulatedTransport(MONITORING, { delayMs: 0 });
    const got = await simulator.request(request);
    assert.deepEqual([got.ok, got.error, got.field, got.configRev, got.effect], [reply.ok, reply.error, reply.field, reply.configRev, reply.effect], name);
  }
  const simulator = new SimulatedTransport(MONITORING, { delayMs: 0 });
  await simulator.request({ op: "apply", deviceId: MONITORING.describe.deviceId, baseRev: 7, changes: CHANGES });
  assert.equal(MONITORING.read.configRev, 7); // the example itself stays
});

/* Presets */
const BOGIE = MONITORING.describe.presets["rail-bogie"].values;
// What the node holds after the request, by the rule of the firmware: the preset, then the changes.
const resultOf = (node, { preset, changes = {} }) => ({
  ...Object.fromEntries(Object.entries(node.read.fields).map(([key, { set }]) => [key, set])), ...(preset ? node.describe.presets[preset].values : {}), ...changes,
});

test("a preset in the plan holds exactly the values the node does not have", () => {
  const { draft, problems } = presetPlan(MONITORING, "rail-bogie");
  assert.deepEqual(problems, []);
  for (const [key, value] of Object.entries(BOGIE)) assert.equal(draft[key] ?? MONITORING.read.fields[key].set, value, key);
  assert.ok(Object.entries(draft).every(([key, value]) => MONITORING.read.fields[key].set !== value));
  assert.deepEqual(presetPlan(FIRST_START, "machine").draft, {});
});

test("a preset that cannot be taken completely is not planned at all", () => {
  const blocked = presetPlan(NO_SENSOR, "rail-bogie");
  assert.equal(blocked.draft, null);
  assert.match(blocked.problems.join(" "), /Measuring range cannot be changed/);
  const old = copy(MONITORING, ({ describe }) => { delete describe.presets.machine.values; });
  assert.equal(presetPlan(old, "machine").draft, null);
});

test("the request gives the node exactly the reviewed values, whatever was changed or undone", () => {
  const { draft } = presetPlan(MONITORING, "rail-bogie"), { range_g: _, ...undone } = draft;
  assert.deepEqual(planRequest(MONITORING, draft, "rail-bogie"), { preset: "rail-bogie" });
  // An undone value has to be sent, or the preset would bring it in without a review.
  assert.deepEqual(planRequest(MONITORING, undone, "rail-bogie"), { preset: "rail-bogie", changes: { range_g: 4 } });
  const plans = [draft, undone, { ...draft, "monitor.k": 7 }, { ...undone, "acquisition.autostart": true, "monitor.pre_s": 9 }];
  for (const plan of plans) {
    const reviewed = { ...resultOf(MONITORING, {}), ...plan };
    assert.deepEqual(resultOf(MONITORING, planRequest(MONITORING, plan, "rail-bogie")), reviewed);
  }
  // Without any value of the preset the plan has nothing to do with it any more.
  assert.equal(plannedPreset(MONITORING, { "acquisition.autostart": true }, "rail-bogie"), null);
  assert.deepEqual(planRequest(MONITORING, { "acquisition.autostart": true }, "rail-bogie"), { changes: { "acquisition.autostart": true } });
  assert.deepEqual(planRequest(MONITORING, { "monitor.k": 5 }), { changes: { "monitor.k": 5 } });
});

test("own values for settings of a preset are not the preset", () => {
  const plan = { "monitor.k": 7 };
  assert.equal(plannedPreset(MONITORING, plan, "machine"), null);
  assert.deepEqual(planRequest(MONITORING, plan, "machine"), { changes: plan });
  assert.equal(plannedPreset(MONITORING, { ...plan, "monitor.pre_s": 2 }, "machine"), "machine");
});

test("shell commands never pass through a value that was undone", () => {
  const { "monitor.learn_s": a, "monitor.impact_z": b, ...draft } = presetPlan(MONITORING, "machine").draft;
  assert.ok(a && b);
  const review = reviewDraft(MONITORING, draft, "machine");
  assert.equal(review.relearns, false);
  assert.ok(!review.commands.some((line) => /^preset|trigger (learn|impact|mode)/.test(line)));
  assert.ok(review.notes.some(({ text }) => /Learning time \(2 h\); Recurring impacts \(Off\)/.test(text)));
});

test("a value the preset must not change, and its name, belong to the read-back", async () => {
  const device = writableNode(), session = await connected(device);
  const { range_g: _, ...draft } = presetPlan(session.node, "machine").draft;
  const record = await session.write(draft, 7, planRequest(session.node, draft, "machine"));
  assert.equal(writeOutcome(record, session.node).level, "ok");
  const other = (change) => { const { level, text } = writeOutcome(record, copy(session.node, ({ read }) => change(read))); return [level, text]; };
  assert.match(other((read) => { read.fields.range_g.set = 2; }).join(), /^bad,.*Measuring range/);
  assert.match(other((read) => { read.preset.lastApplied = "rail-bogie"; }).join(), /^bad,.*name of the preset/);
});

test("a written preset is named by the node, also with own values on top", async () => {
  for (const [own, now] of [[{}, "machine"], [{ range_g: 8 }, "Own settings"]]) {
    const device = writableNode(), session = await connected(device);
    const draft = { ...presetPlan(session.node, "machine").draft, ...own }, ask = (message) => session.transport.request(message);
    const check = await checkDraft(ask, session.node, draft, "machine");
    assert.deepEqual([check.level, check.writable], ["ok", true]);
    const record = await session.write(draft, 7, planRequest(session.node, draft, "machine"));
    const [apply] = device.applies(), checked = device.asked.find(({ op }) => op === "validate");
    assert.deepEqual([apply.preset, apply.changes], ["machine", Object.keys(own).length ? own : undefined]);
    assert.deepEqual([checked.preset, checked.changes], [apply.preset, apply.changes]); // written is what was checked
    assert.equal(outcomeOf(session, record).level, "ok");
    assert.deepEqual(pruneDraft(session.node, draft), {});
    assert.deepEqual([session.node.read.preset.lastApplied, presetView(session.node).now], ["machine", now]);
    await session.disconnect();
  }
});

test("a preset whose values did not all arrive is not reported as success", async () => {
  const device = writableNode({ before: ({ op }, node) => { if (op === "read" && node.read.configRev === 8) node.read.fields["monitor.post_s"].set = 7; } });
  const session = await connected(device), { draft } = presetPlan(session.node, "machine");
  const outcome = writeOutcome(await session.write(draft, 7, planRequest(session.node, draft, "machine")), session.node);
  assert.deepEqual([outcome.level, /Quiet time/.test(outcome.text)], ["bad", true]);
});

test("the review of a preset names it, its limit, own values and one shell command", () => {
  const { draft } = presetPlan(MONITORING, "rail-bogie"), review = reviewDraft(MONITORING, { ...draft, "monitor.pre_s": 9 }, "rail-bogie");
  assert.ok(review.notes.some(({ text }) => /preset rail-bogie, but with other values for: Before the trigger \(9 s\)\./.test(text)));
  assert.ok(review.notes.some(({ level, text }) => level === "warn" && /shocks can exceed/.test(text)));
  assert.deepEqual(review.commands, ["preset rail-bogie", "trigger pre 9"]);
  assert.equal(review.relearns, false); // the learning settings of both rail presets are the same
  assert.equal(reviewDraft(MONITORING, presetPlan(MONITORING, "machine").draft, "machine").relearns, true);
  const marks = presetView(MONITORING, "rail-bogie").list.map(({ mark, inUse }) => [mark, inUse]);
  assert.deepEqual(marks, [["", false], ["Applied, then changed", false], ["Planned", false], ["", false]]);
});

test("many waiting settings share one finding, with the moment they all wait for", () => {
  const node = (pending, waiting) => copy(QUIET, ({ read }) => { read.pending = pending; read.activation.waiting = waiting; });
  const [one, ...rest] = findings(node(["range_g", "monitor.k", "monitor.pre_s"], "nextCapture"));
  assert.deepEqual([one.title, rest.length], ["3 settings wait", 0]);
  assert.match(one.text, /Measuring range; Margin; Before the trigger\. In use from the next capture\.$/);
  assert.deepEqual(findings(node(["monitor.k"], "nextCapture")).map(({ title, text }) => [title, /from the next capture/.test(text)]), [["Margin waits", true]]);
  assert.match(findings(node(["monitor.k"], "nextWindow"))[0].text, /from the next 1 s window/);
  assert.match(rowsOf(node(["monitor.k"], "nextCapture"))["monitor.k"].note, /until the next capture/);
});

test("the review does not promise the old band when the learning starts anew", () => {
  const band = (draft) => reviewDraft(MONITORING, draft).notes.some(({ text }) => /learned band stays/.test(text));
  assert.deepEqual([band({ range_g: 8 }), band({ range_g: 8, "monitor.learn_s": 60 })], [true, false]);
});

test("the review says that one slow value holds back the others", () => {
  const waits = (node, draft) => reviewDraft(node, draft).notes.some(({ text }) => /waiting values together/.test(text));
  assert.deepEqual([waits(MONITORING, { range_g: 8, "monitor.k": 5 }), waits(MONITORING, { range_g: 8 }), waits(MONITORING, { "monitor.k": 5 }), waits(FIRST_START, { range_g: 8, "monitor.k": 5 })],
    [true, false, true, false]); // a range waits in this example
  assert.equal(waits(copy(QUIET, ({ read }) => { read.activation.waiting = null; }), { "monitor.k": 5 }), false);
});

test("the guide plans a preset where the page can write, and names what prevents it", () => {
  const choices = { ...GUIDE_START, preset: "rail-bogie" }, step = stepOf(LEARNING, choices, "preset");
  assert.deepEqual([step.plan, step.commands, step.confirm, step.done], [{ preset: "rail-bogie" }, [], false, false]);
  const blocked = copy(LEARNING, ({ describe }) => { describe.fields.range_g.blocked = "sensorFailed"; });
  const stuck = stepOf(blocked, choices, "preset");
  assert.deepEqual([stuck.plan, /Measuring range cannot be changed/.test(stuck.text)], [null, true]);
  assert.equal(stepOf(shellOnly(LEARNING), choices, "preset").plan, undefined);
  const unchecked = copy(LEARNING, ({ describe }) => { describe.operations.validate = false; });
  assert.equal(stepOf(unchecked, choices, "preset").plan, undefined);
});

test("the simulated node takes presets like the firmware", async () => {
  for (const name of ["validate-preset", "validate-unknown-sensor", "validate-unknown-preset"]) {
    const { request, reply } = EXAMPLES[name], node = [MONITORING, NO_SENSOR, FIRST_START].find((n) => n.describe.bootId === reply.bootId && (name !== "validate-unknown-sensor" || n === NO_SENSOR));
    const got = await new SimulatedTransport(node, { delayMs: 0 }).request(request);
    assert.deepEqual([got.ok, got.error, got.field], [reply.ok, reply.error, reply.field], name);
  }
});

/* Support file */
test("the support file holds the reading, but nothing that names the node or a network", () => {
  const { describe } = MONITORING, mac = describe.deviceId.slice(4);
  const node = copy(MONITORING, (next) => {
    next.at = Date.UTC(2026, 11, 29, 20, 0, 0);
    next.status.wifi = { ssid: "Factory", address: "192.0.2.7" }; // a member of some later firmware
    next.status.data.host = "192.0.2.8";
    next.status.acquisition.lastError = `no route to 192.0.2.9 for ${describe.deviceId} at 02:00:5e:10:00:01`;
    next.read.preset.lastApplied = `x${mac}`;
  });
  Object.assign(node.status, { preview: { state: "streaming", previewId: "p-private", token: "5f3e9a01" } });
  node.read.pending = [`at ${describe.bootId}`, "fe80::1:2:3:4 or 2001:db8:0:0:0:0:0:7"];
  node.status.acquisition.errorStops = 1; // brings lastError into the findings
  const file = supportFile(node), text = JSON.stringify(file);
  for (const secret of [describe.deviceId, mac, describe.bootId, "Factory", "192.0.2", "02:00:5e", "p-private", "5f3e9a01", "fe80", "2001:db8", "requestId", "deviceId", "bootId"]) assert.ok(!text.includes(secret), secret);
  assert.ok(file.findings.some((line) => line.includes("(removed)")));
  assert.equal(supportFile(node, { simulated: true }).simulated, true);
  assert.deepEqual([file.readAt, file.omitted, file.simulated], ["2026-12-29T20:00:00.000Z", ["status.wifi"], false]);
  assert.equal(file.status.acquisition.lastError, "no route to (removed) for (removed) at (removed)");
  // Everything else is there as it was read.
  assert.deepEqual(file.describe.fields, describe.fields);
  assert.deepEqual([file.read.fields, file.read.stored, file.read.configRev], [MONITORING.read.fields, MONITORING.read.stored, 7]);
  assert.deepEqual([file.status.trigger, file.status.losses, file.describe.firmware], [MONITORING.status.trigger, MONITORING.status.losses, describe.firmware]);
  assert.ok(file.findings.some((line) => line.startsWith("Event active.")));
  assert.equal(node.status.data.host, "192.0.2.8"); // the reading itself stays
});

test("no part of today's replies is left out of the support file", () => {
  for (const node of [MONITORING, FIRST_START, NO_SENSOR]) {
    const file = supportFile({ ...node, at: 0 });
    assert.deepEqual(file.omitted, []);
    const { deviceId, bootId, protocol, requestId, op, ok, ...describe } = node.describe;
    assert.deepEqual(file.describe, describe);
  }
});

/* Profile files */
const PLAN = { problems: [], notes: [] };
const asText = (change = () => {}, node = MONITORING) => JSON.stringify(copy(saveProfile(node), change));
const OTHER_NODE = copy(FIRST_START, ({ describe }) => { describe.deviceId = "esp-ffffffffffff"; });

test("a profile brings the settings of one node to the plan of another", () => {
  const { draft, problems, notes } = loadProfile(asText(), OTHER_NODE);
  assert.deepEqual([problems, notes], [[], []]);
  const keys = Object.keys(MONITORING.describe.fields).filter((key) => MONITORING.describe.fields[key].transferable);
  for (const key of keys) assert.equal(draft[key] ?? OTHER_NODE.read.fields[key].set, MONITORING.read.fields[key].set, key);
  assert.ok(Object.keys(draft).length > 5);
  assert.deepEqual(loadProfile(asText(), MONITORING), { draft: {}, ...PLAN }); // back into the same node
  assert.deepEqual(loadProfile(`\uFEFF${asText()}`, MONITORING), { draft: {}, ...PLAN });
});

test("a profile holds only what may go to another node", () => {
  const profile = saveProfile(MONITORING), text = JSON.stringify(profile), { describe } = MONITORING;
  assert.deepEqual(Object.keys(profile).sort(), ["firmware", "format", "formatVersion", "preset", "sensor", "settings"]);
  assert.ok(!text.includes(describe.deviceId) && !text.includes(describe.bootId) && !text.includes(describe.deviceId.slice(4)));
  assert.deepEqual(Object.keys(profile.settings).filter((key) => !describe.fields[key].transferable), []);
  assert.doesNotMatch(text, /data\.|spi|autostart|resampler/);
  assert.deepEqual(profile.settings.range_g, { value: 4, unit: "g" }); // set, not the ±8 g still in use
  assert.equal(saveProfile(NO_SENSOR), null);
});

test("a profile that does not fit is refused as a whole", () => {
  const cases = {
    "damaged": [asText().slice(0, -20), /damaged/],
    "empty": ["", /damaged/],
    "list": ["[]", /no profile/],
    "null": ["null", /no profile/],
    "other file": ['{"format":"something"}', /no profile/],
    "newer format": [asText((p) => { p.formatVersion = 2; }), /format version/],
    "other sensor": [asText((p) => { p.sensor = "ADXL1002"; }), /ADXL1002, this node has IIS3DWB/],
    "no settings": [asText((p) => { p.settings = {}; }), /no settings/],
    "unknown setting": [asText((p) => { p.settings["monitor.new"] = { value: 1, unit: null }; }), /monitor\.new is unknown/],
    "prototype": [asText((p) => { p.settings.constructor = { value: 1, unit: null }; }), /constructor is unknown/],
    "setting of one node": [asText((p) => { p.settings["data.output"] = { value: "tcp", unit: null }; }), /belongs to one node/],
    "outside the limits": [asText((p) => { p.settings["monitor.pre_s"].value = 11; }), /does not fit/],
    "text for a number": [asText((p) => { p.settings["monitor.k"].value = "4"; }), /does not fit/],
    "other unit": [asText((p) => { p.settings["monitor.pre_s"].unit = "ms"; }), /another unit/],
    "no value": [asText((p) => { delete p.settings["monitor.k"].value; }), /another unit or form/],
  };
  for (const [name, [text, message]] of Object.entries(cases)) {
    const { draft, problems } = loadProfile(text, OTHER_NODE);
    assert.equal(draft, null, name);
    assert.match(problems.join(" "), message, name);
  }
  const two = loadProfile(asText((p) => { p.settings["monitor.pre_s"].value = 11; p.settings["monitor.k"].value = 99; }), OTHER_NODE);
  assert.equal(two.problems.length, 2); // every problem at once
  assert.equal(loadProfile(asText(), NO_SENSOR).draft, null);
  const blocked = copy(OTHER_NODE, ({ describe }) => { describe.fields.range_g.blocked = "sensorFailed"; });
  assert.equal(loadProfile(asText(), blocked).draft, null);
});

test("a setting missing in the profile is named", () => {
  const { draft, notes } = loadProfile(asText((p) => { delete p.settings["monitor.k"]; }), OTHER_NODE);
  assert.ok(draft && !Object.hasOwn(draft, "monitor.k"));
  assert.match(notes[0], /keeps its value: Margin\./);
});

/* Page */
test("the page writes only from its button, for a change the node has checked", () => {
  const page = readFileSync(new URL("../tools/xyz-setup.template.html", import.meta.url), "utf8");
  assert.equal(page.match(/session\.write\(/g).length, 1);
  assert.equal(page.match(/writeDraft\(\)/g).length, 2); // the function and the button
  assert.match(page, /if \(act === "write"\) writeDraft\(\);/);
  assert.match(page, /const \{ node \} = session;\s+if \(!writable\(\)\) return;/);
  assert.doesNotMatch(page, /"apply"/);
  // What is checked and what is written come from the same function and the same plan.
  assert.match(page, /session\.write\(write, node\.read\.configRev, planRequest\(node, write, planned\), op\)/);
  assert.match(page, /checkDraft\(\(message\) => transport\.request\(message\), node, asked, planned\)/);
});

test("the built page holds the tested code and loads nothing from outside", () => {
  const page = readFileSync(new URL("../tools/xyz-setup.html", import.meta.url), "utf8");
  for (const file of ["xyz-setup-transport.js", "xyz-setup-model.js", "xyz-setup-drawings.js"]) {
    assert.ok(page.includes(readFileSync(new URL(`../tools/${file}`, import.meta.url), "utf8").trimEnd()), file);
  }
  assert.doesNotMatch(page, /<script[^>]*\ssrc=|<link[^>]*stylesheet|https?:\/\//);
});

test("preview confirms the serial identity and decodes split INFO, stream start and STATS", () => {
  const page = readFileSync(new URL("../tools/xyz-setup.html", import.meta.url), "utf8");
  const source = page.slice(page.indexOf("const PREFIX ="), page.indexOf("// Session and display values"));
  assert.ok(source.includes("class PreviewFrames") && source.includes("return frame;"));
  const { PreviewFrames, demoPreviewFrames } = new Function(
    source + "\nreturn { PreviewFrames, demoPreviewFrames };"
  )();
  const identity = { deviceId: MONITORING.describe.deviceId, bootId: MONITORING.describe.bootId, profile: "monitoring" };
  const bytes = demoPreviewFrames(identity.profile, identity);
  const frames = new PreviewFrames(identity);
  for (let i = 0; i < bytes.length; i += 7) frames.feed(bytes.subarray(i, i + 7));
  assert.equal(frames.epoch, 1);
  const started = { ...identity, ok: true, acquisition: { epoch: 1 },
    preview: { state: "streaming", profile: "monitoring" } };
  assert.equal(frames.isClaimed(started), true);
  assert.equal(frames.isClaimed({ ...started, preview: null }), false);
  assert.equal(frames.isClaimed({ ...started, acquisition: { epoch: 2 } }), false);
  assert.equal(frames.windows, 1);
  assert.deepEqual(frames.axes.map((axis) => axis[3].toFixed(2)), ["0.12", "0.18", "0.27"]);
  assert.throws(() => new PreviewFrames({ ...identity, bootId: "deadbeef" }).feed(bytes),
    /another node or boot/);
});

test("a refused preview says what stands in the way", () => {
  const reply = (name) => EXAMPLES[name].reply;
  assert.match(previewRefusal(reply("preview-busy")), /already measuring with the profile Monitoring\. Choose Monitoring/);
  assert.match(previewRefusal(reply("preview-unavailable")), /finds no sensor/);
  assert.match(previewRefusal({ error: "busy", owner: "classic", next: "wait" }), /Another program/);
  assert.match(previewRefusal({ error: "busy", owner: null, reason: "queueFull" }), /Try again in a moment/);
  assert.match(previewRefusal({ error: "busy", owner: "autonomous", next: "wait" }), /The node is busy/);
  for (const reason of ["restoring", "gsvmulti", "tcpOutput", "sensorNotReady", "sensorUnknown", "sensorNotDetected", "sensorInitialising", "sensorFailed"]) {
    assert.doesNotMatch(previewRefusal({ error: "unavailable", reason }), /refused/, reason);
  }
  assert.equal(previewRefusal({ error: "unknownOperation" }), "The node refused the preview: unknownOperation.");
});
