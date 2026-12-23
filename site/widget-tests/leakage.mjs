import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const w = model("leakage");
test("leakage: sizes and scaling of the firmware", () => {
    const head = source("main/processing.hpp"), code = source("main/spectrum.cpp");
    assert.equal(w.N, +/fft_size = (\d+)/.exec(head)[1]);
    assert.match(head, /fft_hop = fft_size \/ 2/);
    assert.equal(w.RATE, +/output_rate_hz = (\d+)/.exec(head)[1]);
    assert.match(code, /0\.5 - 0\.5 \* std::cos\(phase\)/);
    assert.match(code, /std::sqrt\(power\[axis\]\[bin\] \* inverse_segments\) \* scale \* edge/);
});
test("leakage: a sine on a bin reads its amplitude, with and without window", () => {
    for (const window of [true, false]) assert.ok(Math.abs(w.at(w.spectrum({ offset: 0, weak: 0, window, noisy: false }), w.STRONG) - 1) < 1e-6);
});
test("leakage: same as a direct transform of the samples", () => {
    const f = w.STRONG + .3, x = Array.from({ length: w.N }, (_, i) => (.5 - .5 * Math.cos(2 * Math.PI * i / w.N)) * Math.sin(2 * Math.PI * f * i / w.N));
    const values = w.spectrum({ offset: .3, weak: 0, noisy: false });
    for (const b of [w.STRONG - 6, w.STRONG, w.STRONG + 1, w.STRONG + 20]) {
        let re = 0, im = 0;
        x.forEach((v, i) => { re += v * Math.cos(2 * Math.PI * b * i / w.N); im -= v * Math.sin(2 * Math.PI * b * i / w.N); });
        assert.ok(Math.abs(w.at(values, b) - 2 * Math.hypot(re, im) / (w.N / 2)) < 1e-5, `bin ${b}`);
    }
});
test("leakage: the window uncovers the weak line, averaging calms the floor", () => {
    const beside = (o) => w.at(w.spectrum({ weak: 0, noisy: false, ...o }), w.WEAK);
    assert.ok(beside({ window: false }) > .01 && beside({ window: true }) < 1e-3);
    const spread = (count) => { const v = w.spectrum({ offset: 0, weak: 0, count }).slice(55), m = v.reduce((a, b) => a + b) / v.length; return Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / v.length) / m; };
    assert.ok(spread(w.MOST) < spread(1) / 3);
});
