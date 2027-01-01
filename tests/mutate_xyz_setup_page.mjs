// node tests/mutate_xyz_setup_page.mjs [part of a name]
// Checks the checks: builds one fault at a time into a copy of the setup page and runs
// test_xyz_setup_page.mjs against it. Every fault must make a test fail. The test that found a
// fault before runs first and alone; only when it passes do all tests decide. Each run ends at its
// first failure, and up to six run side by side.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { availableParallelism, tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { findBrowser } from "./xyz_setup_browser.mjs";

const here = (name) => fileURLToPath(new URL(name, import.meta.url));
const FAULTS = [ // what goes wrong, the code, the faulty code, part of the name of the test that found it
  // Preset name
  ["preset button plans the values without the name", "takePlan(name, presetPlan(session.node, name), name);", "takePlan(name, presetPlan(session.node, name));", "a preset goes"],
  ["plan forgets the name of the preset", "  setDraft(node, values, preset);", "  setDraft(node, values, null);", "a preset goes"],
  ["check does not name the preset", "node, asked, planned);", "node, asked);", "a preset goes"],
  ["write does not name the preset", "planRequest(node, write, planned), op);", "planRequest(node, write), op);", "a preset goes"],
  ["undo loses the name of the preset", "    setDraft(session.node, rest);", "    setDraft(session.node, rest, null);", "undo takes one"],
  ["undo does nothing", "    setDraft(session.node, rest);", "", "undo takes one"],
  ["own value loses the name of the preset", "setDraft(node, pruneDraft(node, { ...draft, [key]: value }));", "setDraft(node, pruneDraft(node, { ...draft, [key]: value }), null);", "a second press"],
  ["discard keeps the name of the preset", "function dropDraft() { planNote = null; planned = null;", "function dropDraft() { planNote = null;", "discard drops the"],
  ["discard keeps the note", "function dropDraft() { planNote = null; planned = null;", "function dropDraft() { planned = null;", "discard drops the"],
  ["discard keeps the values", "written = null; draft = {}; draftNode", "written = null; draftNode", "discard drops the"],
  ["second press on a preset drops own values", "if (planned === name) openReview(); else takePlan", "takePlan", "a second press"],
  ["a new preset does not say that it replaced a plan", "const replaced = Object.keys(draft).length > 0,", "const replaced = false,", "a second press"],
  // Data format and output
  ["data format goes with the wrong request", "planRequest(node, write, planned), op);", "planRequest(node, write, planned));", "data format and"],
  ["data format is written with the settings", "return Object.keys(settings).length ? {", "return false ? {", "data format and"],
  ["old firmware gets the new request", "  if (!canConnect(node)) return { op: \"apply\"", "  if (false) return { op: \"apply\"", "during a capture"],
  ["no word about the second request", "    : later ? ", "    : false ? ", "data format and"],
  ["open data port is called a capture", "(error === \"busy\" ? BUSY[reason] : null) ?? ", "", "data format and"],
  // Unconfirmed write
  ["new plan during an unconfirmed write", 'const mayPlan = () => session.state === "connected" && !session.writing && answered(outcome());', 'const mayPlan = () => session.state === "connected" && !session.writing;', "no new plan"],
  ["new plan without a connection", 'const mayPlan = () => session.state === "connected" &&', "const mayPlan = () =>", "a plan outlives"],
  ["profile file during an unconfirmed write", 'if (!answered(outcome())) result = { problems: ["The last write', 'if (false) result = { problems: ["The last write', "no new plan"],
  ["unconfirmed write can be closed", "`${result.level && answered(result) ?", "`${result.level ?", "no new plan"],
  ["result of the write is not kept", "  written = record;", "", "a preset goes"],
  // Check and confirmation
  ["write button is always on", '${writable() ? "" : " disabled"}', "", "a preset goes"],
  ["confirmation box has no effect", "healthy = e.target.checked ? reviewBasis(session.node) : null;", "healthy = null;", "a preset goes"],
  ["confirmation outlives a change of the node", "check = null; healthy = null; reviewing = false; }", "check = null; healthy = reviewed; reviewing = false; }", "a change by"],
  ["review stays open after a change of the node", "healthy = null; reviewing = false; }", "healthy = null; }", "a change by"],
  ["no word about a change of the node", "{ moved = reviewing; reviewed", "{ reviewed", "a change by"],
  ["review does not ask the node", 'renderChanges(session.node); if (reviewing) askNode(); }', "renderChanges(session.node); }", "a damaged answer"],
  ["refused write is not checked again", "  if (reviewing) askNode(); // refused", "  // refused", "a write that"],
  ["check is not repeated after a reconnect", 'if (node && reviewing && state === "connected" && shownState !== "connected") { check = null; renderChanges(node); askNode(); }', "", "a check that"],
  ["check without a node", "    if (!node) return; // connecting", "    // connecting", "a plan outlives"],
  ["check of an old plan counts", "    if (asked !== draft || !session.node) return;", "    if (!session.node) return;", "the answer to"],
  ["old check counts after a reconnect", "{ check = null; renderChanges(node); askNode(); }", "askNode();", "after a reconnect"],
  ["check of an older revision counts", "    if (checkBasis(node) !== checkBasis(session.node)) { if (reviewing) askNode(); return; }\n", "", "an answer about"],
  ["unanswered check stays", "if (reviewing && check?.open) askNode();", "", "a check without"],
  // Found missing by a review
  ["moving a control forgets an unconfirmed write", "  wrong.delete(key);\n  if (answered(outcome())) written = null;", "  wrong.delete(key);\n  written = null;", "no new plan"],
  ["review button forgets an unconfirmed write", "reviewing = !reviewing; moved = false; if (answered(outcome())) written = null;", "reviewing = !reviewing; moved = false; written = null;", "no new plan"],
  ["confirmation outlives another plan", "planned = null; healthy = null; moved", "planned = null; moved", "a confirmation belongs"],
  ["confirmation outlives a plan that needs none", "  if (!relearns) healthy = null;", "", "a confirmation belongs"],
  ["write record reaches another node", "moved = false; written = null; draft = {}", "moved = false; draft = {}", "nothing of one"],
  ["wrong value stays at another node", "reviewing = false; wrong.clear(); }", "reviewing = false; }", "nothing of one"],
  ["note stays at another node", "if (planNote && node && planNote.device !== node.describe.deviceId) planNote = null;", "", "nothing of one"],
  ["guide choices reach another node", "guide = { ...newGuide(), node: node.describe.deviceId, open: isFirstStart(node) };", "guide = { ...guide, node: node.describe.deviceId, open: isFirstStart(node) };", "nothing of one"],
  ["note outlives an emptied plan", "  if (!Object.keys(draft).length || (before && !planned)) planNote = null;", "", "notes about a"],
  ["note outlives the write", "check = healthy = planNote = null;", "check = healthy = null;", "a profile file"],
  ["profile note says the opposite", 'lines: Object.keys(draft).length ? ["Planned', 'lines: !Object.keys(draft).length ? ["Planned', "notes about a"],
  ["profile of any size", "file.size > PROFILE_BYTES", "false", "a profile file"],
  ["word about a change of the node stays", "openReview() {\n  reviewing = true; moved = false;", "openReview() {\n  reviewing = true;", "a change by"],
  ["another preset in the guide keeps the healthy run", "preset: pick, healthy: false,", "preset: pick,", "firmware without writing"],
  ["commands without the healthy run", '<button type="button" class="btn" data-act="copy"${blocked || (relearns && !isHealthy()) ? " disabled" : ""}>Copy commands</button></div>`}</div>`;', '<button type="button" class="btn" data-act="copy">Copy commands</button></div>`}</div>`;', "firmware without writing"],
  // Settings
  ["segment takes the wrong option", "options[Number(button.dataset.i)].value", "options[0].value", "discard drops the"],
  ["slider takes the wrong step", "stops[Number(e.target.value)]", "stops[0]", "segment, slider and"],
  ["wrong value reaches the plan", "  if (!message) { plan(key, value); return; }", "  plan(key, value); return;", "segment, slider and"],
  ["Escape keeps the wrong value", 'if (e.key === "Escape") { wrong.delete(e.target.dataset.set);', 'if (e.key === "Escape") {', "segment, slider and"],
  // Another node
  ["plan reaches another node", "if (node && draftNode && draftNode !== node.describe.deviceId) dropDraft();", "", "a plan outlives"],
  ["plan of the simulation reaches a real node", "  if (simulated) { dropDraft(); captured = null; }\n", "", "a plan for"],
  ["support file stays at another node", "if (support && support.device !== node?.describe.deviceId) support = null;", "", "the support file"],
  ["plan of an example stays for the next one", "  simulated = name;\n  dropDraft();", "  simulated = name;", "nothing of one example"],
  ["guide choices of an example stay for the next one", "  guide = newGuide(); // the examples", "  // the examples", "nothing of one example"],
  // Files
  ["support file is named after the wrong time", "xyz-support-${file.readAt.slice(0, 19)", "xyz-support-${new Date(0).toISOString().slice(0, 19)", "the support file"],
  ["support file is made again when it is saved", "saveFile(support.text, support.name)", "saveFile(takeSupport().text, support.name)", "the support file"],
  ["support file follows the newest reading", "${esc(support.text)}</pre>", "${esc(takeSupport().text)}</pre>", "the support file"],
  ["support file does not close", "support = support ? null : takeSupport();", "support = takeSupport();", "the support file"],
  ["damaged profile clears the plan", "  if (problems.length) {\n    planNote = { device", "  if (problems.length) {\n    draft = {};\n    planNote = { device", "no new plan"],
  // The node's own capture
  ["stop asks nothing", 'if (act === "captureStop" || act === "captureKeep") {', 'if (act === "captureStop") runCapture(["stop"]); else if (act === "captureKeep") {', "the page starts"],
  ["start button stops", 'if (act === "captureStart") runCapture(["start"]);', 'if (act === "captureStart") runCapture(["stop"]);', "the page starts"],
  ["question about the stop outlives the capture", 'if (stopping !== captureKey(node)) stopping = "";', "", "the page starts"],
  ["question about the stop reaches another node", "const captureKey = ({ describe, status: { acquisition } }) => `${describe.deviceId} ", "const captureKey = ({ describe, status: { acquisition } }) => `", "the question about"],
  ["double click stops the capture", 'act === "captureStopNow" && e.detail < 2', 'act === "captureStopNow"', "the page starts"],
  ["capture request during an unconfirmed write", "!session.error && answered(outcome()) && previewPhase", "previewPhase", "no capture request"],
  ["guide lets the node learn without a healthy run", "mayCapture(step.capture) && !(step.confirm && !guide.choices.healthy)", "mayCapture(step.capture)", "learning starts from"],
  ["result of a capture request outlives the capture", "if (state && state !== captured.state) captured = null; return;", "return;", "the page starts"],
  ["result of a capture request stays at another node", "if (captured && node && captured.record.deviceId !== node.describe.deviceId) captured = null;", "", "a lost answer"],
  ["capture request on an old reading", '!session.writing && !session.error && answered(outcome()) &&', "!session.writing && answered(outcome()) &&", "a lost answer"],
  ["guide starts instead of a new capture", "if (capture) runCapture(capture);", 'if (capture) runCapture(["start"]);', "the guide starts"],
  ["capture request claims to write", 'session.capturing ? "Waiting for the node" : ', "", "no capture request"],
  ["guide restarts a capture that the preview shares", ' && !(steps.length > 1 && previewPhase === "open")', "", "a new capture that"],
  ["capture request while the preview opens", ' && previewPhase !== "opening"', "", "the buttons of"],
  ["buttons ignore that the preview opens or ends", "    if (session.node) { renderGuide(session.node); renderSettings(session.node); } // the buttons", "    // the buttons", "the buttons of"],
  ["check outlives the start of a capture", "  if (reviewing && check && check.basis !== checkBasis(node)) { check = null; askNode(); }", "", "a capture that begins"],
  // First start
  ["guide plans no preset", "if (step.plan.preset) { planPreset(step.plan.preset); return; }", "if (step.plan.preset) return;", "the first start"],
  ["guide replaces the plan by its setting", "for (const [key, value] of Object.entries(step.plan.changes)) plan(key, value);", "draft = {}; for (const [key, value] of Object.entries(step.plan.changes)) plan(key, value);", "the first start"],
];

const page = readFileSync(here("../tools/xyz-setup.html"), "utf8").replaceAll("\r\n", "\n");
const wanted = FAULTS.filter(([name]) => name.includes(process.argv[2] ?? ""));
for (const [name, code] of FAULTS) {
  const found = page.split(code).length - 1;
  if (found !== 1) { console.error(`"${name}": its code occurs ${found} times in the page. Update the list.`); process.exit(1); }
}
if (!findBrowser()) { console.error("No Chrome or Edge found, set XYZ_BROWSER."); process.exit(1); }

const folder = mkdtempSync(join(tmpdir(), "xyz-setup-faults-"));
const start = (path, only, shard) => new Promise((resolve) => {
  const child = spawn(process.execPath, ["--test", "--test-reporter=tap", ...(only ? [`--test-name-pattern=${only}`] : []), here("test_xyz_setup_page.mjs")], { env: { ...process.env, XYZ_SETUP_PAGE: path, XYZ_BAIL: "1", XYZ_SHARD: shard }, stdio: ["ignore", "pipe", "inherit"] });
  let text = "";
  child.stdout.on("data", (data) => { text += data; });
  child.on("close", (code) => resolve({ code, failed: [...text.matchAll(/^not ok \d+ - (.*)$/gm)].map((match) => match[1]), text }));
});
// All tests in three parts side by side, or only one test.
const run = async (path, only) => {
  const results = await Promise.all((only ? ["1/1"] : ["1/3", "2/3", "3/3"]).map((shard) => start(path, only, shard)));
  return { code: Math.max(...results.map(({ code }) => code)), failed: results.flatMap(({ failed }) => failed), text: results.map(({ text }) => text).join("") };
};
const missed = [];
try {
  const good = join(folder, "good.html");
  writeFileSync(good, page);
  const queue = wanted.map((fault, i) => [i, ...fault]);
  const workers = Array.from({ length: Math.max(1, Math.min(6, Math.floor(availableParallelism() / 3))) }, async () => {
    for (let next; (next = queue.shift());) {
      const [i, name, code, faulty, first] = next, path = join(folder, `${i}.html`);
      writeFileSync(path, page.replace(code, () => faulty));
      let { failed: found } = await run(path, first);
      if (!found.length) ({ failed: found } = await run(path));
      if (!found.length) missed.push(name);
      console.log(`${found.length ? "found " : "MISSED"}  ${name}${found.length ? `  <- ${found[0]}` : ""}`);
    }
  });
  // The page without a fault runs beside them. If it fails, the results above mean nothing.
  const [{ failed, code, text }] = await Promise.all([run(good), ...workers]);
  if (failed.length || code) { console.error(`The page without a fault fails: ${failed.join("; ")}\n${text}`); process.exitCode = 1; } else {
    console.log(`${wanted.length - missed.length} of ${wanted.length} faults found`);
    if (missed.length) process.exitCode = 1;
  }
} finally { rmSync(folder, { recursive: true, force: true }); }
