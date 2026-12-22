import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const compare = model("preset-compare");
test("preset comparer: values of main/presets.cpp and of the page", () => {
    const code = source("main/presets.cpp"), page = source("docs/firmware/einsatzprofile.md");
    assert.equal(compare.presets.length, 4);
    for (const p of compare.presets) {
        const row = code.slice(code.indexOf(`{"${p.name}",`)), [, range, values] = row.match(/(\d+),\s*\{(true, [^;]*?)\},\s*\d+\}/);
        const numbers = values.match(/[\d.]+/g).map(Number);
        assert.equal(+range, p.range);
        assert.equal(JSON.stringify(numbers), JSON.stringify([p.k, ...p.floor, p.learn, p.pre, p.post, p.max, 0, p.horizon, p.quantile]));
        const line = page.split("\n").find((l) => l.startsWith(`| \`${p.name}\``) && l.includes("±"));
        assert.ok(line.includes(`±${p.range} g | ${p.k} | ${p.quantile} |`) && line.includes(`${p.pre} / ${p.post} / ${p.max} s | ${p.spectrum} s`), line);
    }
});
test("preset comparer: formulas of update_thresholds()", () => {
    assert.match(source("main/monitor.cpp"), /entry\.on = std::max\(entry\.hi \+ margin, floor\);\s*entry\.off = std::max\(entry\.hi \+ 0\.5f \* margin, off_floor_ratio \* floor\);/);
    assert.match(source("main/monitor.hpp"), /off_floor_ratio = 0\.8f/);
    const at = (name) => compare.trigger(compare.presets.find((p) => p.name === name), 1, 2, .1);
    assert.deepEqual(["machine", "rail-carbody", "rail-bogie", "rail-axlebox"].map((n) => +at(n).toFixed(6)), [2.6, 2.8, 10, 50]);   // the example of the page
    assert.equal(+compare.end(compare.presets[0], 1, .1, .1).toFixed(6), .4);
});
