import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const { PLACES, STATES, COUNTERS, FINDINGS, diagnose, possible, reply } = model("status-check");
const page = source("docs/glossar-fehlersuche.md"), shell = source("main/shell_commands.cpp"), capture = source("main/xyz_capture.cpp");
const plain = page.replace(/\\\|/g, "|").replace(/[`*]/g, "");

test("status check: states, counters and lines of the shell", () => {
    for (const state of STATES) assert.ok(shell.includes(`return "${state}";`), state);
    assert.match(shell, /fifo %" PRIu32 ", spi %" PRIu32 ", tag %" PRIu32\s*", dropped %"/);
    assert.deepEqual([...reply({ id: "0x7B", state: "idle", counter: "spi" })], ["  Sensor   id 0x7B, +/-2 g", "  State    idle", "  Errors   fifo 0, spi 1, tag 0, dropped 0"]);
    assert.match(capture, /FIFO_STALL_US = 100'000/);
    assert.match(capture, /FIFO_CAPACITY = 512/);
    assert.equal(Math.round(512 / 26667 * 1000), 19);
    for (const [name, i] of [["fault places", 0]]) assert.ok(PLACES.every((p) => source("scripts/generate_fault_places.py").includes(`("${p}"`)), name + i);
});
test("status check: every combination has a finding, and every finding a row in the page", () => {
    for (const id of ["0x7B", "0x00"]) for (const state of STATES) for (const counter of ["none", ...COUNTERS]) assert.ok(FINDINGS[diagnose({ id, state, counter })]);
    for (const { row } of Object.values(FINDINGS)) assert.ok(page.includes(`<a id="${row}"></a>`), row);
    assert.equal(possible({ state: "recording", counter: "dropped" }), false);
    assert.equal((capture.match(/\+\+run_result\.(fifo_overruns|spi_errors|tag_errors|dropped_blocks);\s*break;/g) ?? []).length > 4, true);      // a counter ends the recording
    assert.ok(449 * 8 / 1e6 > 64 / 26667 && 449 * 8 / 3e6 < 64 / 26667);                                                                     // why spi clock 3, not 1
    assert.equal(diagnose({ id: "0x00", state: "unavailable", counter: "none" }), "wires");
    assert.equal(diagnose({ id: "0x7B", state: "idle", counter: "tag" }), "tag");
});

/* The page has to name every message that the node and the recorder can report. A placeholder splits a message; the longest piece counts. */
const piece = (text) => text.split(/\{[^}]*\}|%[-+.\d]*(?:" PRI\w+ "?|[a-zA-Z%])|…/).map((s) => s.replace(/\\[nr]/g, "").trim()).sort((a, b) => b.length - a.length)[0];
const missing = (texts) => [...new Set(texts)].filter((t) => piece(t).length > 3 && !plain.includes(piece(t)));

test("troubleshooting: every error of the recorder is on the page", () => {
    const code = source("scripts/capture_xyz.py"), texts = [...code.matchAll(/CaptureError\(\s*f?"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]);
    assert.ok(texts.length > 50);
    texts.push(...[...code.matchAll(/\((?:fifo|spi|tag|dropped), "([^"]+)"\)/g)].map((m) => m[1]));
    assert.deepEqual(missing(texts), []);
});
test("troubleshooting: every busy and error reply of the node is on the page", () => {
    const code = shell + source("main/data_stream.cpp") + source("main/gsvmulti_stream.cpp");
    const texts = [...code.matchAll(/"((?:busy|error) [^"]+)"/g)].map((m) => m[1]);
    assert.ok(texts.length > 30);
    assert.deepEqual(missing(texts), []);
    for (const text of ["sensor unavailable", "sensor not ready"]) assert.ok(plain.includes(text), text);
});
test("troubleshooting: every diagnostic text and every log message is on the page", () => {
    const diagnostic = [...capture.matchAll(/diagnostic\.size\(\),\s*"([^"]+)"/g)].map((m) => m[1]);
    assert.equal(diagnostic.length, 5);
    assert.deepEqual(missing(diagnostic), []);
    const files = ["main.cpp", "iis3dwb.cpp", "node_store.cpp", "spectrum.cpp", "tcp_port.cpp", "xyz_capture.cpp"].map((f) => source(`main/${f}`)).join("\n") + source("components/wifi/wifi_station.cpp");
    const logs = [...files.matchAll(/ESP_LOG[EWI]\([^,]+,\s*"([^"]+)"/g)].map((m) => m[1]);
    assert.ok(logs.length > 20);
    assert.deepEqual(missing(logs), []);
});
