import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const m = model("learned-band"), near = (a, b) => assert.ok(Math.abs(a - b) < 5e-4, `${a} is not ${b}`);
test("learned band: constants of the firmware", () => {
    const head = source("main/monitor.hpp"), of = (name) => Number(head.match(new RegExp(` ${name} = ([\\d.]+)`))[1]);
    assert.deepEqual([m.SIGMA, m.MIN_LEARNED, m.EVERY, m.DELAY], [of("sigma_per_mad"), of("min_learned"), of("recompute_every"), of("apply_delay")]);
    assert.match(head, / off_floor_ratio = impact::end_floor_ratio;/);
    assert.match(source("main/impact_rule.hpp"), / end_floor_ratio = 0\.8f;/);
    const machine = source("main/presets.cpp").match(/"machine",[\s\S]*?\{true, ([\d.]+)f, \{([\d.]+)f,[^}]*\}, (\d+), (\d+), (\d+), (\d+), [\d.]+f, true, false, (\d+), ([\d.]+)f, [\d.]+f\}/).slice(1).map(Number);
    assert.deepEqual([3, m.FLOOR, 3600, 2, m.POST, m.MAX, m.HORIZON, m.Q], machine);
});
test("learned band: the example of the design note and of the drawn figure", () => {
    const l = m.lines({ centre: .326, spread: .018, lo: .29, hi: .36 }, 3), page = source("docs/firmware/baseline-v2-design.md");
    near(l.on, .414); near(l.off, .387); near(l.dropOff, .263); near(l.dropOn, .236);
    assert.match(page, /trigger 0\.414, end 0\.387, drop end 0\.263, drop 0\.236/);
});
test("learned band: what the texts say", () => {
    const events = (what, size, options) => m.run(m.level(what, size), { learn: 120, k: 3, fixed: false, ...options }).events;
    assert.equal(events("growth", .4).length, 0);
    assert.ok(events("growth", .4, { fixed: true }).length > 0);
    assert.ok(events("step", .5).filter((e) => e.long).length > 3);
    assert.ok(events("stop", .6).every((e) => e.drop));
    assert.equal(events("knock", 0).length, 0);
    assert.ok(events("knock", 0, { k: .5, learn: 30 }).length > 0);
});
