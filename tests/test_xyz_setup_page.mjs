// node --test tests/test_xyz_setup_page.mjs
// The built page, operated like a person does it: from the button to the request at the node.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, afterEach, before, beforeEach, test as nodeTest } from "node:test";
import { Browser, FakeNode, findBrowser } from "./xyz_setup_browser.mjs";
import { MONITORING, scenario } from "./xyz_setup_fake_port.mjs";

const FIRST_START = scenario("describe", "read-first-start", "status-first-start");
const OTHER_NODE = { deviceId: "esp-00000000beef" };
const path = findBrowser();
const skip = path ? false : "no Chrome or Edge found, set XYZ_BROWSER";

// XYZ_BAIL: one failure is enough for mutate_xyz_setup_page.mjs, the tests after it are skipped.
let failed = false;
const done = () => failed && !!process.env.XYZ_BAIL;
// XYZ_SHARD=1/3 runs the first of three parts that do not depend on each other.
const [part, parts] = (process.env.XYZ_SHARD ?? "1/1").split("/").map(Number);
let count = 0;
const test = (name, options, body) => nodeTest(name, count++ % parts === part - 1 ? options : { skip: "in another shard" }, async (t) => {
  if (done()) { t.skip("a test before failed"); return; }
  try { await body(t); } catch (error) { failed = true; throw error; }
});

let browser, page;
before(async () => { if (path) browser = await Browser.start(path); });
after(() => browser?.close());
beforeEach(async () => { page = done() ? null : await browser?.open(); });
afterEach(async () => {
  const errors = page?.errors ?? [];
  await page?.close();
  assert.deepEqual(errors, [], "errors in the page");
});

// The button of the guide has the same text.
const EXAMPLE_FIRST_START = "#scenarios button:nth-child(2)";
const planPreset = async (name) => {
  if (!await page.has('[data-more="presets"][open]')) await page.click('[data-more="presets"] > summary');
  await page.click(`Plan the preset ${name}`);
};
const CHECKED = "The node accepts these values.";
const PLANNED = `[...document.querySelectorAll("#review tr[data-key]")].map((row) => row.dataset.key).sort()`;
const planned = () => page.run(PLANNED);
const sent = ({ preset, changes }) => ({ preset, changes }); // what an apply asks for
const write = async ({ confirm = false } = {}) => {
  await page.shows(CHECKED, "#review");
  if (confirm) await page.click('#changes [data-confirm="plan"]');
  await page.click('[data-act="write"]');
};
const BOGIE = Object.entries(FIRST_START.describe.presets["rail-bogie"].values)
  .filter(([key, value]) => FIRST_START.read.fields[key].set !== value).map(([key]) => key).sort();

/* Presets */
test("a preset goes from its button to the node with its name", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  assert.deepEqual(await planned(), BOGIE);
  await page.shows(CHECKED, "#review");
  assert.equal(node.requests.findLast(({ op }) => op === "validate").preset, "rail-bogie");
  // It starts the learning anew, so it needs the word of the person.
  assert.equal(await page.enabled('[data-act="write"]'), false);
  assert.equal(node.applies.length, 0);
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: "rail-bogie", changes: undefined }]);
  assert.equal(node.read.preset.lastApplied, "rail-bogie");
  assert.equal(await page.has("#review"), false);
  await page.shows("As applied", '[data-topic="Preset"]');
});

test("undo takes one value out of a preset and keeps its name", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.click('#review [data-undo="range_g"]');
  await page.until(`!document.querySelector('#review [data-key="range_g"]')`);
  assert.deepEqual(await planned(), BOGIE.filter((key) => key !== "range_g"));
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: "rail-bogie", changes: { range_g: 2 } }]);
});

test("discard drops the plan and the name of its preset", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows("rail-bogie is planned", '[data-key="planNote"]');
  await page.click('[data-act="review"]'); // close the review, Discard stands beside it
  await page.click('[data-act="discard"]');
  await page.shows("Try it out", "#changes");
  assert.equal(await page.text('[data-key="planNote"]'), "");
  assert.equal(await page.has('.plist [data-key="rail-bogie"] .tag'), false);
  // This value is part of the preset. It must go alone now.
  await page.click('[data-key="range_g"] [data-set][data-i="3"]');
  await page.click('[data-act="review"]');
  assert.deepEqual(await planned(), ["range_g"]);
  await write();
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: undefined, changes: { range_g: 16 } }]);
});

test("a second press on the planned preset keeps own values, another preset replaces the plan", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.click('[data-key="range_g"] [data-set][data-i="2"]');
  await page.shows("8 g", '#review [data-key="range_g"]');
  await page.click('[data-act="review"]');
  assert.equal(await page.has("#review"), false);
  await planPreset("rail-bogie");
  await page.shows("8 g", '#review [data-key="range_g"]');
  await page.shows(CHECKED, "#review");
  assert.deepEqual(node.requests.findLast(({ op }) => op === "validate").changes, { range_g: 8 });
  await planPreset("rail-carbody");
  await page.shows("The earlier plan was replaced.", '[data-key="planNote"]');
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: "rail-carbody", changes: undefined }]);
});

/* Writing */
test("no new plan while a write is not confirmed", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  const profile = await page.download(() => page.click('[data-act="saveProfile"]'));
  await page.click('[data-step="preset"]'); // the guide is open at a node like this
  await page.click('[data-pick="machine"]');
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  await page.click('#changes [data-confirm="plan"]');
  node.readable = false;
  await page.click('[data-act="write"]');
  await page.shows("Not confirmed", "#changes");
  const before = await planned();
  assert.deepEqual(before, BOGIE);
  for (const name of ["machine", "rail-carbody"]) assert.notEqual(await page.enabled(`Plan the preset ${name}`), true, name);
  assert.equal(await page.enabled('[data-act="write"]'), false);
  assert.equal(await page.has('[data-act="closeResult"]'), false);
  // Closing and opening the review and moving a control keep the open question.
  await page.click('[data-act="review"]');
  await page.click('[data-act="review"]');
  await page.click('[data-key="monitor.enabled"] [data-set][data-i="1"]');
  await page.click('[data-key="monitor.enabled"] [data-set][data-i="0"]');
  await page.shows("Not confirmed", "#changes");
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-axlebox"]');
  assert.equal(await page.enabled('[data-act="guidePlan"]'), false);
  await page.chooseFile(profile.path);
  await page.shows("The last write is not confirmed yet.", '[data-key="planNote"]');
  assert.deepEqual(await planned(), before);
  // The next reading settles it. Nothing is sent a second time.
  node.readable = true;
  await page.refresh();
  await page.shows("written and read back", "#changes");
  assert.equal(node.applies.length, 1);
  assert.equal(await page.enabled("Plan the preset rail-carbody"), true);
  assert.equal(await page.enabled('[data-act="guidePlan"]'), true);
});

test("a damaged answer to a write is settled by reading, not by a second write", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.garbled = "apply";
  await page.connect(node);
  await page.click('[data-key="range_g"] [data-set][data-i="1"]');
  await page.click('[data-act="review"]');
  await write();
  await page.shows("1 setting written and read back", "#changes");
  assert.equal(node.applies.length, 1);
  await page.click('[data-act="closeResult"]');
  await page.shows("Try it out", "#changes");
});

test("a write that never arrived can be repeated from the open review", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.dropped = "apply";
  await page.connect(node);
  await planPreset("rail-bogie");
  await write({ confirm: true });
  await page.shows("The changes did not reach the node.", "#changes");
  node.dropped = "";
  assert.deepEqual(await planned(), BOGIE);
  await write({ confirm: true }); // needs a new check and a new confirmation
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(({ preset }) => preset), ["rail-bogie", "rail-bogie"]);
});

test("the answer to an earlier plan does not count for the present one", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.slow = "validate";
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.holds();
  await page.click('#review [data-undo="range_g"]');
  await page.until(`!document.querySelector('#review [data-key="range_g"]')`);
  page.release();
  await page.holds(); // now the present plan is asked for, and the answer to the earlier one is in
  assert.ok(!(await page.text("#review")).includes(CHECKED));
  await page.shows("Asking the node.", "#review");
  page.release();
  await page.shows(CHECKED, "#review");
});

test("a change by another program closes the review and takes the confirmation back", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  await page.click('#changes [data-confirm="plan"]');
  await page.until(`!document.querySelector('[data-act="write"]').disabled`);
  node.set({ "monitor.max_s": 45 });
  await page.refresh();
  await page.shows("The settings of the node have changed. Review the changes again.", "#changes");
  assert.equal(await page.has("#review"), false);
  await page.click('[data-act="review"]');
  await page.shows(CHECKED, "#review");
  assert.equal(await page.run(`document.querySelector('#changes [data-confirm="plan"]').checked`), false);
  assert.equal(await page.enabled('[data-act="write"]'), false);
  assert.equal(node.applies.length, 0);
  // The button of the preset opens the review as well, and the notice has done its work.
  node.set({ "monitor.max_s": 50 });
  await page.refresh();
  await page.shows("Review the changes again.", "#changes");
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  assert.ok(!(await page.text("#changes")).includes("Review the changes again."));
});

test("an answer about an older revision does not count", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  node.set({ "monitor.max_s": 45 });
  node.slow = "status";
  await page.click("#btnRefresh");
  await page.holds();
  await planPreset("rail-bogie"); // its check waits behind the reading and still names the old revision
  await page.until(`document.querySelector("#review")`);
  await page.passes(400);
  node.slow = "";
  page.release();
  await page.arrives("validate", 1);
  await page.shows("The settings of the node have changed. Review the changes again.", "#changes");
  await page.refresh();
  node.slow = "validate";
  await page.click('[data-act="review"]');
  await page.holds();
  await page.shows("Asking the node.", "#review");
  page.release();
  await page.shows(CHECKED, "#review");
});

test("a write on an old revision is refused, and the same plan can be written after a new check", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  await page.click('#changes [data-confirm="plan"]');
  node.set({ "monitor.max_s": 45 });
  await page.click('[data-act="write"]');
  await page.shows("Nothing was written", "#changes");
  if (!await page.has("#review")) await page.click('[data-act="review"]');
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(({ preset }) => preset), ["rail-bogie", "rail-bogie"]);
  assert.equal(node.read.preset.matches, "rail-bogie");
});

/* Single settings */
test("segment, slider and field reach the plan, a wrong value does not", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  const field = '.num[data-set="monitor.k"]', slide = '.slide[data-set="monitor.k"]';
  await page.type(field, "0");
  await page.key("Enter");
  await page.until(`document.querySelector('[data-key="monitor.k"].err [role="alert"]')`, "a message at the field");
  await page.shows("Try it out", "#changes");
  await page.key("Escape");
  await page.until(`!document.querySelector('[data-key="monitor.k"].err')`);
  assert.equal(parseFloat(await page.value(field)), FIRST_START.read.fields["monitor.k"].set);
  await page.type(field, "4.5");
  await page.key("Enter");
  await page.shows("1 change planned", "#changes");
  await page.run(`document.querySelector('${slide}').focus()`);
  await page.key("ArrowRight");
  await page.until(`parseFloat(document.querySelector('${field}').value) > 4.5`, "a larger value after the slider");
  const value = parseFloat(await page.value(field));
  await page.click('[data-key="range_g"] [data-set][data-i="2"]');
  await page.click('[data-act="review"]');
  assert.deepEqual(await planned(), ["monitor.k", "range_g"]);
  await write();
  await page.shows("2 settings written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: undefined, changes: { "monitor.k": value, range_g: 8 } }]);
});

test("a plan outlives a lost cable, but never reaches another node", { skip }, async () => {
  const node = new FakeNode(FIRST_START), other = new FakeNode(FIRST_START, OTHER_NODE);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.unplug();
  await page.shows("Connection lost", "#status");
  assert.equal(await page.enabled('[data-act="write"]'), false);
  assert.notEqual(await page.enabled("Plan the preset rail-carbody"), true);
  await page.connect(node);
  await page.shows(`${BOGIE.length} changes planned`, "#changes");
  assert.deepEqual(await planned(), BOGIE);
  await page.disconnect();
  await page.connect(other);
  await page.shows("Try it out", "#changes");
  assert.equal(await page.text('[data-key="planNote"]'), "");
  assert.deepEqual([...node.applies, ...other.applies], []);
});

test("a check that a lost cable cut off comes again by itself", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  node.silent = "validate";
  await planPreset("rail-bogie");
  await page.arrives("validate", 1);
  await page.unplug();
  await page.shows("Not checked.", "#review");
  node.silent = "";
  await page.connect(node);
  await page.shows(CHECKED, "#review");
  // The other order: the check is due while the page is still connecting.
  await page.unplug();
  await page.shows("Connection lost", "#status");
  node.silent = "describe";
  const readings = node.count("describe");
  await page.click('#review [data-undo="range_g"]');
  await page.click("#btnConnect");
  await page.arrives("describe", readings + 1);
  await new Promise((resolve) => setTimeout(resolve, 400));
  await page.unplug();
  node.silent = "";
  await page.connect(node);
  await page.shows(CHECKED, "#review");
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.equal(node.applies.length, 1);
});

test("after a reconnect only a new check counts", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  await page.click('#changes [data-confirm="plan"]');
  await page.until(`!document.querySelector('[data-act="write"]').disabled`);
  await page.unplug();
  await page.shows("Connection lost", "#status");
  node.slow = "validate";
  await page.connect(node);
  await page.holds();
  await page.shows("Asking the node.", "#review");
  assert.equal(await page.enabled('[data-act="write"]'), false);
  page.release();
  await page.shows(CHECKED, "#review");
});

test("a check without an answer is asked again with the next reading", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.dropped = "validate";
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows("Not checked.", "#review");
  node.dropped = "";
  await page.refresh();
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
});

test("a confirmation belongs to the plan it was given for", { skip }, async () => {
  const node = new FakeNode(FIRST_START), box = `document.querySelector('#changes [data-confirm="plan"]')`;
  await page.connect(node);
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  await page.click('#changes [data-confirm="plan"]');
  await planPreset("rail-carbody");
  await page.shows(CHECKED, "#review");
  assert.equal(await page.run(`${box}.checked`), false);
  assert.equal(await page.enabled('[data-act="write"]'), false);
  // Nor does it outlive a plan that needs none.
  await page.click('#changes [data-confirm="plan"]');
  for (const key of ["monitor.learn_s", "monitor.mode", "monitor.impact_z"]) if (await page.has(`#review [data-undo="${key}"]`)) await page.click(`#review [data-undo="${key}"]`);
  await page.until(`!${box}`);
  await page.click('[data-key="monitor.mode"] [data-set][data-i="1"]');
  await page.until(box);
  assert.equal(await page.run(`${box}.checked`), false);
});

test("nothing of one node stays for another one", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-bogie"]');
  await page.type('.num[data-set="monitor.k"]', "0");
  await page.key("Enter");
  await page.until(`document.querySelector('[data-key="monitor.k"].err')`);
  await page.click('[data-key="range_g"] [data-set][data-i="1"]');
  await page.click('[data-act="review"]');
  await page.shows(CHECKED, "#review");
  node.readable = false;
  await page.click('[data-act="write"]');
  await page.shows("Not confirmed", "#changes");
  await page.disconnect();
  await page.connect(new FakeNode(FIRST_START, OTHER_NODE));
  await page.shows("Try it out", "#changes");
  assert.equal(await page.has('[data-key="monitor.k"].err'), false);
  await page.click('[data-step="preset"]');
  assert.equal(await page.has('[data-pick]:checked'), false);
  // A note about a file stays at its node as well.
  await page.click('[data-act="saveProfile"]');
  await page.shows("Profile saved as a file", '[data-key="planNote"]');
  await page.disconnect();
  await page.connect(new FakeNode(FIRST_START));
  assert.equal(await page.text('[data-key="planNote"]'), "");
});

test("notes about a plan go with it", { skip }, async () => {
  const node = new FakeNode(FIRST_START), note = '[data-key="planNote"]';
  await page.connect(node);
  await planPreset("rail-carbody");
  for (const key of await planned()) await page.click(`#review [data-undo="${key}"]`);
  await page.shows("Try it out", "#changes");
  assert.equal(await page.text(note), "");
  await page.click('[data-act="saveProfile"]');
  await page.shows("Profile saved as a file", note);
  assert.ok(!(await page.text(note)).includes("Planned changes are not in it."));
  await page.click('[data-key="range_g"] [data-set][data-i="1"]');
  await page.click('[data-act="saveProfile"]');
  await page.shows("Planned changes are not in it.", note);
  await planPreset("rail-carbody");
  node.set({ "monitor.max_s": 45 });
  await page.refresh();
  await page.shows("Review the changes again.", "#changes");
  await page.click('[data-act="review"]');
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.equal(await page.text(note), "");
  await page.click('[data-key="range_g"] [data-set][data-i="1"]');
  await page.shows("Not in the node yet.", "#changes");
});

test("firmware without writing gets commands, and they wait for the healthy run", { skip }, async () => {
  const old = structuredClone(FIRST_START);
  old.describe.operations.apply = false;
  await page.connect(new FakeNode(old));
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-bogie"]');
  assert.equal(await page.enabled('[data-act="copyGuide"]'), false);
  await page.click('#guide [data-confirm="guide"]');
  await page.until(`!document.querySelector('[data-act="copyGuide"]').disabled`);
  await page.click('[data-pick="rail-carbody"]');
  assert.equal(await page.enabled('[data-act="copyGuide"]'), false);
  await planPreset("rail-bogie");
  await page.shows(CHECKED, "#review");
  assert.equal(await page.has('[data-act="write"]'), false);
  assert.equal(await page.text("#commands"), "preset rail-bogie");
  assert.equal(await page.enabled('#changes [data-act="copy"]'), false);
  await page.click('#changes [data-confirm="plan"]');
  await page.until(`!document.querySelector('#changes [data-act="copy"]').disabled`);
});

/* Files */
test("the support file is saved exactly as it was shown and closes at another node", { skip }, async () => {
  const node = new FakeNode(MONITORING);
  await page.connect(node);
  await page.click('[data-act="support"]');
  const shown = await page.text('[data-key="support"] pre');
  assert.equal(JSON.parse(shown).simulated, false);
  assert.ok(!shown.includes(MONITORING.describe.deviceId.slice(4)));
  // A newer reading must not slip into the file.
  node.status.acquisition.samples += 12345;
  await page.refresh();
  assert.equal(await page.text('[data-key="support"] pre'), shown);
  const file = await page.download(() => page.click('[data-act="saveSupport"]'));
  assert.equal(file.text, shown);
  const [day, time] = JSON.parse(shown).readAt.split("T"); // the name says when the node was read
  assert.equal(file.name, `xyz-support-${day}T${time.slice(0, 8).replaceAll(":", "")}.json`);
  await page.disconnect();
  await page.connect(new FakeNode(MONITORING, OTHER_NODE));
  assert.equal(await page.has('[data-key="support"] pre'), false);
  await page.click('[data-act="support"]');
  assert.notEqual(await page.text('[data-key="support"] pre'), shown);
  await page.click('[data-act="support"]');
  await page.until(`!document.querySelector('[data-key="support"] pre')`);
});

test("a profile file carries the settings to another node, and a damaged one changes nothing", { skip }, async () => {
  await page.connect(new FakeNode(MONITORING));
  const file = await page.download(() => page.click('[data-act="saveProfile"]'));
  assert.ok(!file.text.includes(MONITORING.describe.deviceId.slice(4)));
  await page.disconnect();
  const node = new FakeNode(FIRST_START, OTHER_NODE);
  await page.connect(node);
  await page.chooseFile(file.path);
  await page.shows(`${file.name} is planned`, '[data-key="planNote"]');
  const before = await planned();
  assert.ok(before.includes("range_g"));
  const damaged = join(browser.downloads, "damaged.json");
  writeFileSync(damaged, file.text.slice(0, -20));
  await page.chooseFile(damaged);
  await page.shows("Nothing was taken from damaged.json", '[data-key="planNote"]');
  const large = join(browser.downloads, "large.json");
  writeFileSync(large, file.text + " ".repeat(200000));
  await page.chooseFile(large);
  await page.shows("The file is too large for a profile.", '[data-key="planNote"]');
  assert.deepEqual(await planned(), before);
  // The data output needs a request of its own, so it stays planned after the write. The note goes.
  await page.click('[data-key="data.output"] [data-set][aria-pressed="false"]');
  await page.until(`document.querySelector('#review [data-key="data.output"]')`);
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.equal(node.applies.length, 1);
  assert.equal(node.applies[0].preset, undefined);
  assert.equal(await page.text('[data-key="planNote"]'), "");
  await page.click('[data-act="review"]'); // it closed with the write
  assert.deepEqual(await planned(), ["data.output"]);
  for (const key of before) assert.equal(node.read.fields[key].set, MONITORING.read.fields[key].set, key);
});

// The data format is a list. A list of the system cannot be clicked from outside.
const chooseFormat = (name) => page.run(`(() => {
  const list = document.querySelector('select[data-set="data.mode"]');
  list.value = ${FIRST_START.describe.fields["data.mode"].options.indexOf(name)};
  list.dispatchEvent(new Event("change", { bubbles: true }));
})()`);
test("data format and output are written in one request once the settings are in", { skip }, async () => {
  const node = new FakeNode(FIRST_START), connects = () => node.requests.filter(({ op }) => op === "connection.apply");
  await page.connect(node);
  await chooseFormat("monitor");
  await page.click('[data-key="data.output"] [data-set][aria-pressed="false"]');
  await page.click('[data-key="range_g"] [data-set][data-i="2"]');
  await page.click("Review changes");
  await page.shows("They stay planned and can be written after these changes.", "#review");
  await page.shows("Wi-Fi has to be set up", "#review");
  await page.click("Write 1 change to the node");
  await page.shows("written and read back", "#changes");
  assert.deepEqual([node.applies.map(({ changes }) => changes), connects().length], [[{ range_g: 8 }], 0]);
  // A program holds the data port: nothing is written, and it can be tried again.
  node.simulated.dataPortOpen = true;
  await page.click("Review changes");
  assert.deepEqual(await planned(), ["data.mode", "data.output"]);
  await page.click("Write 2 changes to the node");
  await page.shows("Close that program, then write again.", "#changes");
  assert.equal(node.read.fields["data.mode"].set, "raw");
  node.simulated.dataPortOpen = false;
  await page.click("Write 2 changes to the node");
  await page.shows("2 settings written and read back", "#changes");
  assert.deepEqual(connects().at(-1).changes, { "data.mode": "monitor", "data.output": "tcp" });
  assert.deepEqual([connects().length, node.applies.length, node.status.data.output], [2, 1, "tcp"]);
});

test("during a capture the page names the way to change the data format", { skip }, async () => {
  const node = new FakeNode(MONITORING);
  await page.connect(node);
  await chooseFormat("raw");
  await page.click("Review changes");
  await page.shows("Select Stop capture under Capture and memory, then write them here.", "#review");
  assert.equal(await page.enabled("Write 1 change to the node"), false);
  await page.click("Stop capture");
  await page.click("Stop now");
  await page.shows(CHECKED, "#review");
  await page.click("Write 1 change to the node");
  await page.shows("1 setting written and read back", "#changes");
  assert.equal(node.read.fields["data.mode"].set, "raw");
  // Firmware without the request gets commands.
  const old = structuredClone(FIRST_START);
  delete old.describe.operations["connection.apply"];
  await page.disconnect();
  await page.connect(new FakeNode(old, OTHER_NODE));
  await page.click('[data-key="data.output"] [data-set][aria-pressed="false"]');
  await page.click("Review changes");
  await page.shows("this firmware takes them only as shell commands", "#review");
  assert.equal(await page.text("#commands"), "output tcp");
});

/* First start */
test("the first start guide plans the chosen preset and adds a single setting to a plan", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-axlebox"]');
  await page.click('[data-act="guidePlan"]');
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.applies.map(sent), [{ preset: "rail-axlebox", changes: undefined }]);
  await page.click('[data-key="range_g"] [data-set][data-i="2"]');
  await page.click('[data-step="hand"]');
  await page.click('[data-act="guidePlan"]');
  assert.deepEqual(await planned(), ["acquisition.autostart", "range_g"]);
  await write();
  await page.shows("2 settings written and read back", "#changes");
  assert.deepEqual(sent(node.applies[1]).changes, { "acquisition.autostart": true, range_g: 8 });
});

/* The node's own capture */
test("the page starts a capture, and stops it only after a second click", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-act="captureStart"]');
  await page.shows("The node measures.", "#rest");
  await page.shows("Recording", "#summary");
  assert.deepEqual(node.captures, ["start"]);
  await page.click('[data-act="captureStop"]');
  await page.shows("The node then watches nothing until the next start.", "#rest");
  await page.click('[data-act="captureKeep"]');
  await page.until(`!document.querySelector('[data-act="captureStopNow"]')`);
  assert.deepEqual(node.captures, ["start"]);
  await page.click('[data-act="captureStop"]');
  await page.click('[data-act="captureStopNow"]');
  await page.shows("The capture has ended.", "#rest");
  await page.until(`document.querySelector('[data-act="captureStart"]')`);
  assert.deepEqual(node.captures, ["start", "stop"]);
  // The note goes when another client changes the capture.
  node.simulated.control("acquisition.start");
  await page.refresh();
  await page.until(`document.querySelector('[data-act="captureStop"]')`);
  assert.equal(await page.text('#rest [data-key="captureNote"]'), "");
  // The second half of a double click is no answer, even when it lands on the new button.
  await page.click('[data-act="captureStop"]');
  await page.click('[data-act="captureStopNow"]', 2);
  await page.refresh();
  assert.deepEqual(node.captures, ["start", "stop"]);
  await page.click('[data-act="captureKeep"]');
  // The question belongs to this capture.
  await page.click('[data-act="captureStop"]');
  node.simulated.control("acquisition.stop");
  node.simulated.control("acquisition.start");
  await page.refresh();
  assert.equal(await page.has('[data-act="captureStopNow"]'), false);
});

test("a lost answer to a capture request is not repeated", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.garbled = "acquisition.start";
  await page.connect(node);
  await page.click('[data-act="captureStart"]');
  await page.shows("The request is not repeated. The node measures now.", "#rest");
  assert.deepEqual(node.captures, ["start"]);
  // While the node cannot be read, nothing can be started or stopped.
  node.readable = false;
  await page.click("#btnRefresh");
  await page.until(`document.querySelector("#sheet").classList.contains("stale")`);
  assert.equal(await page.enabled('[data-act="captureStop"]'), false);
  await page.disconnect();
  const other = new FakeNode(FIRST_START, OTHER_NODE);
  other.simulated.control("acquisition.start"); // the same state as the first node
  await page.connect(other);
  assert.equal(await page.text('#rest [data-key="captureNote"]'), "");
  // Neither does a result that no reading has judged yet.
  other.garbled = "acquisition.stop";
  await page.click('[data-act="captureStop"]');
  await page.until(`document.querySelector('[data-act="captureStopNow"]')`);
  other.readable = false;
  await page.click('[data-act="captureStopNow"]');
  await page.shows("Connect again if the connection is lost.", "#rest");
  await page.disconnect();
  await page.connect(new FakeNode(FIRST_START));
  assert.equal(await page.text('#rest [data-key="captureNote"]'), "");
});

test("the question about a stop does not reach another node", { skip }, async () => {
  const nodes = [new FakeNode(FIRST_START), new FakeNode(FIRST_START, OTHER_NODE)];
  for (const node of nodes) node.simulated.control("acquisition.start");
  await page.connect(nodes[0]);
  await page.click('[data-act="captureStop"]');
  await page.until(`document.querySelector('[data-act="captureStopNow"]')`);
  await page.disconnect();
  await page.connect(nodes[1]);
  assert.equal(await page.has('[data-act="captureStopNow"]'), false);
  assert.equal(await page.enabled('[data-act="captureStop"]'), true);
});

test("no capture request while another request is open", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  node.slow = "acquisition.start";
  await page.connect(node);
  await page.click('[data-act="captureStart"]');
  await page.holds();
  await page.shows("Waiting for the node", "#changes");
  assert.equal(await page.run(`document.querySelector('[data-act="captureStart"]').disabled || document.querySelector("#rest").inert`), true);
  await page.run(`document.querySelector('[data-act="captureStart"]').click()`); // even past the lock
  node.slow = "";
  page.release();
  await page.shows("The node measures.", "#rest");
  assert.deepEqual(node.captures, ["start"]);
  // A write that is not confirmed has to be settled first.
  await page.click('[data-key="monitor.k"] .slide');
  await page.click('[data-act="review"]');
  await page.shows(CHECKED, "#review");
  node.readable = false;
  await page.click('[data-act="write"]');
  await page.shows("Not confirmed", "#changes");
  assert.equal(await page.enabled('[data-act="captureStop"]'), false);
});

test("learning starts from the guide only with a healthy machine", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-step="learn"]');
  assert.equal(await page.enabled('[data-act="guideCapture"]'), false);
  await page.click('#guide [data-confirm="guide"]');
  await page.click('[data-act="guideCapture"]');
  await page.shows("The node measures.", "#rest");
  assert.deepEqual(node.captures, ["start"]);
});

test("the guide starts a capture, and a new one for a range that waits", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-act="guideCapture"]');
  await page.shows("The node measures.", "#guide");
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-carbody"]');
  await page.click('[data-act="guidePlan"]');
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  assert.deepEqual(node.read.pending.includes("range_g"), true);
  await page.click('[data-step="preset"]');
  await page.click("Start a new capture");
  await page.until(`document.querySelector('[data-step="preset"]').closest("li") && !document.querySelector('[data-act="guideCapture"]')`);
  assert.deepEqual([node.captures, node.read.pending, node.status.acquisition.epoch], [["start", "stop", "start"], [], 2]);
});

test("a new capture that another program prevents is named, and none is asked for beside a preview", { skip }, async () => {
  const waits = structuredClone(MONITORING); // a new range waits for the next capture
  waits.read.pending = ["range_g"];
  const node = new FakeNode(waits), hint = "Stop the USB preview first.";
  await page.connect(node);
  await page.click("#btnGuide");
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-carbody"]');
  await page.until(`document.querySelector('[data-act="guideCapture"]')`);
  node.simulated.joined = "classic";
  await page.click("Start a new capture");
  await page.shows("No new capture started", "#rest");
  await page.shows("Close that program, then start the capture again.", "#rest");
  assert.deepEqual(node.captures, ["stop"]);
  await page.disconnect();
  // The preview of the page itself, with a simulated node.
  await page.click("#btnSim");
  await page.click(EXAMPLE_FIRST_START);
  await page.click('[data-act="captureStart"]');
  await page.shows("The node measures.", "#rest");
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-bogie"]');
  await planPreset("rail-bogie");
  await write({ confirm: true });
  await page.shows("written and read back", "#changes");
  await page.click('[data-step="preset"]');
  await page.until(`document.querySelector('[data-act="guideCapture"]')?.disabled === false`);
  assert.ok(!(await page.text("#guide")).includes(hint));
  await page.click("#previewStart");
  await page.shows(hint, "#guide");
  assert.equal(await page.enabled('[data-act="guideCapture"]'), false);
  assert.equal(await page.enabled('[data-act="captureStop"]'), true); // the capture itself can end
  await page.click("#previewStop");
  await page.until(`document.querySelector('[data-act="guideCapture"]')?.disabled === false`);
  assert.ok(!(await page.text("#guide")).includes(hint));
});

test("the buttons of the capture are locked while the preview opens", { skip }, async () => {
  const node = new FakeNode(MONITORING);
  await page.connect(node);
  assert.equal(await page.enabled('[data-act="captureStop"]'), true);
  await page.run(`navigator.serial.requestPort = () => new Promise((resolve, reject) => { window.__cancelPort = () => reject(new DOMException("", "NotFoundError")); }), 0`);
  await page.click("#previewStart");
  // At once, not only with the next reading.
  await page.until(`document.querySelector("#previewStart").disabled`);
  assert.equal(await page.enabled('[data-act="captureStop"]'), false);
  await page.run("__cancelPort()");
  await page.shows("No data port selected.", "#previewState");
  assert.equal(await page.enabled('[data-act="captureStop"]'), true);
});

test("a capture that begins during the review makes the page ask again", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.connect(node);
  await page.click('[data-more="expert"] > summary');
  await page.click('[data-key="sensor.spi_burst"] [data-set][data-i="0"]');
  await page.click('[data-act="review"]');
  await page.shows(CHECKED, "#review");
  await page.until(`!document.querySelector('[data-act="write"]')?.disabled`);
  await page.click('[data-act="captureStart"]');
  await page.shows("The node measures.", "#rest");
  await page.shows("cannot change while a capture runs", "#review");
  assert.ok(!(await page.text("#review")).includes(CHECKED));
  assert.equal(await page.enabled('[data-act="write"]'), false);
  await page.click('[data-act="captureStop"]');
  await page.click('[data-act="captureStopNow"]');
  await page.shows(CHECKED, "#review");
});

test("the page leaves the capture of another program alone, and old firmware gets commands", { skip }, async () => {
  const foreign = structuredClone(MONITORING);
  foreign.status.acquisition.owner = "classic";
  await page.connect(new FakeNode(foreign));
  await page.shows("Another program runs this capture.", "#rest");
  assert.equal(await page.has('[data-act^="capture"]'), false);
  await page.disconnect();
  const old = structuredClone(FIRST_START);
  for (const step of ["start", "stop"]) delete old.describe.operations[`acquisition.${step}`];
  await page.connect(new FakeNode(old));
  assert.equal(await page.has('[data-act^="capture"], [data-act="guideCapture"]'), false);
  await page.click("#btnGuide");
  assert.equal(await page.text("#guideCommands"), "acquisition start");
});

/* Simulated node */
test("nothing of one example stays for the next one", { skip }, async () => {
  await page.click("#btnSim");
  await page.shows("Example values from the protocol", "#notice");
  await page.click(EXAMPLE_FIRST_START);
  await planPreset("rail-bogie");
  await page.shows("rail-bogie is planned", '[data-key="planNote"]');
  await page.click('[data-step="preset"]');
  await page.click('[data-pick="rail-bogie"]');
  await page.click('#scenarios button:nth-child(1)');
  await page.shows("Try it out", "#changes");
  assert.equal(await page.text('[data-key="planNote"]'), "");
  await page.click(EXAMPLE_FIRST_START);
  await page.until(`document.querySelector("[data-step]")`);
  await page.click('[data-step="preset"]');
  assert.equal(await page.has('[data-pick]:checked'), false);
});

test("a plan for a simulated node never reaches a real one", { skip }, async () => {
  const node = new FakeNode(FIRST_START);
  await page.click("#btnSim");
  await page.shows("Example values from the protocol", "#notice");
  await page.click(EXAMPLE_FIRST_START);
  await page.shows("preset", "#rest");
  await page.click('[data-key="range_g"] [data-set][data-i="3"]');
  await page.shows("1 change planned", "#changes");
  await page.disconnect();
  await page.connect(node); // the examples have the same name as this node
  await page.shows("Connected by USB", "#status");
  await page.shows("Try it out", "#changes");
});
