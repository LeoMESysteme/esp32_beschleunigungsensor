import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const compare = model("preset-compare");
test("preset comparer: values of main/presets.cpp and of the page", () => {
    const code = source("main/presets.cpp"), page = source("docs/firmware/einsatzprofile.md");
    assert.equal(compare.presets.length, 4);
    for (const p of compare.presets) {
        const row = code.slice(code.indexOf(`{"${p.name}",`)), [, range, values] = row.match(/(\d+),\s*\{(true, [^;]*?)\},\s*\d+\}/);
        const numbers = values.match(/[\d.]+/g).map(Number), z = numbers.pop();   // z of impact rule B stands last
        assert.equal(+range, p.range);
        assert.equal(JSON.stringify(numbers), JSON.stringify([p.k, ...p.floor, p.learn, p.pre, p.post, p.max, 0, p.horizon, p.quantile]));
        const line = page.split("\n").find((l) => l.startsWith(`| \`${p.name}\``) && l.includes("±"));
        assert.ok(line.includes(`±${p.range} g | ${p.k} | ${p.quantile} | ${z || "off"} |`) && line.includes(`${p.pre} / ${p.post} / ${p.max} s | ${p.spectrum} s`), line);
    }
});
test("preset comparer: formulas of update_thresholds()", () => {
    assert.match(source("main/monitor.cpp"), /float margin = k \* stats\.spread;\s*return impact::fit\(stats\.center, stats\.spread, std::max\(stats\.hi \+ margin, floor\),\s*std::max\(stats\.hi \+ 0\.5f \* margin, off_floor_ratio \* floor\), k,/);
    assert.match(source("main/monitor.cpp"), /void update_thresholds\(\)[^]*?lines_of\(entry, channel, active\.k, floor, active\.impact_z\);[^]*?entry\.on = lines\.on;\s*entry\.off = lines\.off;/);
    // Rule B keeps these stage A lines while the learned set holds no impact cluster.
    assert.match(source("main/impact_rule.cpp"), /Lines out\{stage_on, stage_off, [^}]*\};\s*if \(!\(z > 0\.0f\) \|\| cluster\.members == 0\) \{\s*return out;/);
    assert.match(source("main/monitor.hpp"), / off_floor_ratio = impact::end_floor_ratio;/);
    assert.match(source("main/impact_rule.hpp"), / end_floor_ratio = 0\.8f;/);
    const at = (name) => compare.trigger(compare.presets.find((p) => p.name === name), 1, 2, .1);
    assert.deepEqual(["machine", "rail-carbody", "rail-bogie", "rail-axlebox"].map((n) => +at(n).toFixed(6)), [2.6, 2.8, 10, 50]);   // the example of the page
    assert.equal(+compare.end(compare.presets[0], 1, .1, .1).toFixed(6), .4);
});
