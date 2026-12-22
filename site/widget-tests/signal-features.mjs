import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const m = model("signal-features"), of = (...signal) => m.features(m.window(...signal));
test("signal features: the numbers of the drawn figure", () => {
    const printed = [...source("docs/assets/signal-features.svg").match(/<desc[^>]*>([^<]*)/)[1].matchAll(/(?:m\/s²\. |; )([^:;]+): RMS ([\d.]+), peak ([\d.]+), crest factor ([\d.]+), kurtosis ([\d.]+\d)/g)];
    assert.equal(printed.length, m.SIGNALS.length);
    for (const [i, [name, ...signal]] of m.SIGNALS.entries()) {
        const f = of(...signal), [, title, ...values] = printed[i];
        assert.equal(title, name);
        assert.deepEqual([f.rms.toFixed(2), f.peak.toFixed(2), f.crest.toFixed(1), f.kurtosis.toFixed(1)], values);
    }
});
test("signal features: known values and the claims of the texts", () => {
    const sine = of(1, 0, 0, 0), [few, some, many] = [10, 50, 500].map((rate) => of(0, .5, 4, rate));
    assert.ok(Math.abs(sine.rms - Math.SQRT1_2) < 1e-6 && Math.abs(sine.kurtosis - 1.5) < 1e-6 && Math.abs(sine.peak - 1) < 1e-6);
    assert.ok(Math.abs(of(0, 1, 0, 0).kurtosis - 3) < .15);
    assert.ok(few.rms < some.rms && some.rms < many.rms && few.kurtosis < some.kurtosis && many.kurtosis < few.kurtosis && many.kurtosis < 4.5);
    assert.ok(Number.isNaN(of(0, 0, 0, 0).kurtosis));
});
test("signal features: formulas and floors of the firmware", () => {
    const code = source("main/processing.cpp");
    assert.match(code, /m4 \/ \(m2 \* m2\)/);
    assert.match(code, /std::max\(max - mean, mean - min\)/);
    const floors = source("main/presets.cpp").match(/"machine",[\s\S]*?\{true, [\d.]+f, \{([\d.]+)f, ([\d.]+)f, ([\d.]+)f\}/).slice(1).map(Number);
    assert.deepEqual([m.FLOORS.rms, m.FLOORS.peak, m.FLOORS.kurtosis], floors);
});
