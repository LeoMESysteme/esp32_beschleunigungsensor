import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const r = model("resampler");
test("resampler: the taps are those of the firmware", () => {
    const listed = source("main/resampler_taps.hpp").split("resampler_taps{")[1].match(/-?\d[\d.]*(?:e-?\d+)?(?=f)/g).map(Number);
    assert.equal(listed.length, r.taps.length);
    listed.forEach((v, i) => assert.ok(Math.abs(v - r.taps[i]) < 2e-8, `tap ${i}: ${v} and ${r.taps[i]}`));
});
test("resampler: ratio and phases of the firmware", () => {
    const code = source("main/resampler.hpp") + source("main/processing.hpp");
    assert.equal(+/interp = (\d+)/.exec(code)[1] / +/decim = (\d+)/.exec(code)[1], r.OUT / r.IN);
    assert.equal(+/output_rate_hz = (\d+)/.exec(code)[1], r.OUT);
});
test("resampler: passes, halves and removes", () => {
    assert.ok(Math.abs(r.gain(4500) - 1) < 2e-3);
    assert.ok(Math.abs(r.gain(5000) - .5) < 2e-3);
    for (let hz = 5500; hz < 13300; hz += 37) assert.ok(r.gain(hz) < 1.1e-4, `${hz} Hz`);
    assert.equal(r.lands(7000), 3000);
    assert.equal(r.lands(12000), 2000);
});
test("resampler: the polyphase output is the delayed input", () => {
    const wave = (t) => Math.sin(2 * Math.PI * 1200 * t);
    for (let n = 60; n < 90; n++) assert.ok(Math.abs(r.output(n, (k) => wave(k / r.IN)) - wave(n / r.OUT - r.DELAY / 1e3)) < 2e-3);
});
