import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const m = model("impact-trade-off"), RULES = { A: "stage_a", B: "cluster_z4_run_v2", C: "cluster_z3_run", D: "q999_k10" }, PERIODS = ["3", "5", "8", "3.1", "5.3", "8.4"];
const [head, ...lines] = source("tools/research/impact_threshold/validation_detail.csv").trim().split("\n").map((l) => l.split(","));
const rows = lines.map((l) => Object.fromEntries(head.map((name, i) => [name, l[i]])));
const plain = (v) => JSON.parse(JSON.stringify(v));

test("impact trade-off: every number of the result file", () => {
    for (const learn of [3600, 120]) for (const [option, rule] of Object.entries(RULES)) for (const spread of [33, 50, 65]) {
        const found = rows.filter((r) => r.rule === rule && r.mode === `cont${learn}` && ["regular", "jitter"].includes(r.case) && Math.round(r.cv * 100) === spread).sort((a, b) => PERIODS.indexOf(a.period) - PERIODS.indexOf(b.period));
        assert.equal(found.length, 6);
        assert.equal(found.reduce((n, r) => n + +r.windows, 0) / 3600, m.HOURS);
        assert.deepEqual(plain(m.DATA[learn][option][spread]), [found.reduce((n, r) => n + +r.events, 0), ...found.map((r) => +r.min95)], `${learn} ${option} ${spread}`);
    }
});
test("impact trade-off: option C' from the check run", () => {
    const block = source("tools/research/impact_threshold/figures.py").match(/OPTION_C_V2 = (\{[\s\S]*?\n\})/)[1];
    for (const learn of [3600, 120]) {
        const part = block.split(`"cont${learn}"`)[1].split('"cont')[0], events = [...part.matchAll(/": \((\d+), \d+\)/g)].map((e) => +e[1]);
        assert.equal(m.DATA[learn]["C'"].all, events[0] + events[1]);
        for (const [cv, spread] of [["0.33", 33], ["0.5", 50], ["0.65", 65]])
            assert.deepEqual(plain(m.DATA[learn]["C'"][spread]).slice(1), part.match(new RegExp(`"${cv}": \\[([^\\]]*)`))[1].split(",").map(Number));
    }
});
test("impact trade-off: quiet machine and the choice within a limit", () => {
    for (const rule of Object.values(RULES)) assert.equal(+rows.find((r) => r.rule === rule && r.case === "steady" && r.mode === "cont120" && r.level === "1").min95, m.QUIET);
    assert.equal(m.best(3600, "all", .1), "B");
    assert.equal(m.best(3600, "all", 10), "C'");
    assert.equal(m.best(3600, 65, 10), "D");
    assert.equal(m.best(3600, "all", 100), "A");
    assert.equal(m.best(3600, "all", .001), null);
    assert.equal(m.best(120, "all", 2), "C'");
});
