// node --test tests/test_xyz_setup.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  captureRows, checkDraft, checkRequests, duration, explainTrigger, findings, followNode, GUIDE_START, guideSteps, isFirstStart, learningLeft, NodeSession, parseValue, presetView, previewRefusal, pruneDraft, reviewDraft, settingGroups, storedRows, summary,
  UNKNOWN, valueError, windowRows, watching,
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

/* First start */
const doneOf = (node, choices) => guideSteps(node, choices).filter((step) => step.done).map((step) => step.id);
const stepOf = (node, choices, id) => guideSteps(node, choices).find((step) => step.id === id);

test("the guide opens by itself only on a node that never measured", () => {
  assert.deepEqual([FIRST_START, MONITORING, LEARNING].map(isFirstStart), [true, false, false]);
});

test("the guide leads from the first capture to the hand-over", () => {
  let choices = GUIDE_START;
  assert.deepEqual(doneOf(FIRST_START, choices), []);
  assert.deepEqual(stepOf(FIRST_START, choices, "signal").commands, ["acquisition start"]);
  assert.deepEqual(doneOf(LEARNING, choices), ["signal"]);
  // The default values equal a preset. The step still waits for a choice.
  choices = { ...choices, preset: "rail-bogie" };
  assert.deepEqual(stepOf(LEARNING, choices, "preset").commands, ["acquisition stop", "preset rail-bogie", "acquisition start"]);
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
  assert.deepEqual(hand.commands, ["acquisition autostart on"]);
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
  assert.deepEqual(signal(MONITORING).commands, ["acquisition stop", "acquisition start"]);
  // The shell cannot restart the capture of another program.
  const foreign = copy(MONITORING, (next) => { next.status.acquisition.owner = "classic"; });
  assert.deepEqual([signal(foreign).commands, /Another program/.test(signal(foreign).text)], [[], true]);
  const off = copy(LEARNING, (next) => { next.read.fields["monitor.enabled"].set = false; });
  assert.deepEqual(stepOf(off, GUIDE_START, "learn").commands, ["trigger on"]);
  const text = copy(FIRST_START, (next) => { next.read.fields["data.mode"].set = "gsvmulti"; });
  assert.deepEqual(signal(text).commands, ["mode monitor", "acquisition start"]);
  assert.deepEqual(stepOf(text, { ...GUIDE_START, preset: "rail-bogie" }, "preset").commands, ["preset rail-bogie", "mode monitor", "acquisition start"]);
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
  const confirm = (node, preset) => stepOf(node, { ...GUIDE_START, preset }, "preset").confirm;
  // The rail presets share the learning settings, machine has others.
  assert.deepEqual([confirm(QUIET, "rail-bogie"), confirm(QUIET, "machine"), confirm(LEARNING, "rail-bogie")], [false, true, true]);
});

test("the preview of the page is not another program", () => {
  const preview = copy(LEARNING, (next) => { next.status.acquisition.owner = "preview"; });
  const step = stepOf(preview, { ...GUIDE_START, preset: "rail-bogie" }, "preset");
  assert.deepEqual([step.commands, /Stop the preview first/.test(step.text)], [["preset rail-bogie", "acquisition start"], true]);
  assert.deepEqual(stepOf(preview, GUIDE_START, "learn").commands, ["acquisition start"]);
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
  assert.deepEqual([rows.range_g.shown, rows.range_g.note, rows["spectrum.interval_s"].shown], ["\u00b12 g", "Now \u00b18 g", "Off"]);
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
  // Every value the page shows can be typed again.
  for (const row of settingGroups(MONITORING).flatMap((g) => g.rows).filter((r) => r.editable && r.stops)) assert.equal(read(row.key, row.shown), row.value, row.key);
  const error = (key, value) => valueError(key, MONITORING.describe.fields[key], value);
  assert.deepEqual([error("monitor.pre_s", 11), error("monitor.pre_s", 2.5), error("monitor.k", null), error("range_g", 3), error("monitor.k", 5)],
    ["Allowed: 0 to 10 s", "Use a whole number", "Allowed: 0.5 to 20 spreads", "Allowed: \u00b12 g, \u00b14 g, \u00b18 g, \u00b116 g", ""]);
});

test("the review names consequences and the shell commands", () => {
  const review = reviewDraft(MONITORING, { "monitor.learn_s": 5400, "monitor.quantile": 0.998, "monitor.floor_kurtosis": 10, "monitor.drop": true, "sensor.spi_clock_hz": 2e6 });
  assert.deepEqual(review.commands, ["acquisition stop", "trigger learn 90m", "trigger drop on", "trigger quantile 99.8", "trigger floor kurt 10", "spi clock 2", "acquisition start"]);
  assert.deepEqual(review.changes[0], { key: "monitor.learn_s", label: "Learning time", from: "2 h", to: "90 min", when: "Next 1 s window", command: "trigger learn 90m" });
  assert.ok(review.notes.some(({ text }) => text.includes("reports no events for 90 min")));
  assert.ok(review.notes.some(({ text }) => text.includes("only without a capture")));
  const levels = (draft) => reviewDraft(MONITORING, draft).notes.map(({ key, level }) => [key, level]);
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
  const port = new FakePort({ answer: (line) => {
    const message = JSON.parse(line.replace(/^setup /, ""));
    return `${JSON.stringify({ ...EXAMPLES[message.changes["monitor.pre_s"] === 11 ? "validate-out-of-range" : "validate"].reply, requestId: message.requestId })}\r\n`;
  } });
  const transport = await UsbTransport.open(port);
  const ask = (message) => transport.request(message);
  assert.equal((await checkDraft(ask, MONITORING, draft)).level, "ok");
  assert.ok(port.lines.length > 1 && port.lines.every((line) => line.length <= 224 && line.includes('"op":"validate"')));
  assert.deepEqual(await checkDraft(ask, MONITORING, { "monitor.pre_s": 11 }), { level: "bad", text: "Before the trigger is outside the limits.", key: "monitor.pre_s" });
  await transport.close();
  assert.equal((await checkDraft(ask, MONITORING, draft)).level, "warn");
  const reply = (name) => checkDraft(async () => EXAMPLES[name].reply, MONITORING, { "sensor.spi_burst": "poll" });
  // This firmware supports every operation; an older one refuses validate as notSupported.
  const unsupported = await checkDraft(async () => ({ ...EXAMPLES["unknown-operation"].reply, op: "validate", error: "notSupported" }), MONITORING, { "sensor.spi_burst": "poll" });
  assert.deepEqual([(await reply("validate-busy")).level, (await reply("validate-conflict")).level, unsupported.level], ["warn", "bad", ""]);
});

/* Page */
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
