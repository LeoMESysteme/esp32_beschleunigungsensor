import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const ring = model("capture-ring");
test("capture ring: constants of the firmware and the page", () => {
    const code = source("main/xyz_capture.hpp"), page = source("docs/firmware/datenpfad-und-verarbeitung.md");
    assert.match(page, /A block of 64 samples is 384 bytes/);
    assert.equal(ring.bytes(2048) / 1024, 768);
    assert.equal((ring.holds(2048) / 1000).toFixed(1), "4.9");
    assert.equal(Math.round(ring.holds(128)), 307);
    assert.match(code, /ring_blocks = 2048;/);
    assert.match(source("main/tcp_port.cpp"), /SEND_DEADLINE_US = 4'000'000;/);
});
test("capture ring: fills, stops when full, drains", () => {
    assert.equal(ring.level(128, 400, 2, 350), null);
    assert.ok(Math.abs(ring.level(128, 240, 2, 240) - 100) < .1);
    assert.equal(ring.level(128, 200, 2, 400), 0);
    assert.equal(ring.recovers(200, 3), 100);
});
test("capture ring: the measured levels stand on the page", () => {
    const page = source("docs/firmware/datenpfad-und-verarbeitung.md");
    for (const [level, name] of ring.SEEN) assert.match(page, new RegExp(`\\| ${name.split(",")[0]}, full rate.*\\| ${level} of 128 \\|`));
});
