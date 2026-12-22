import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const m = model("bearing-tolerance"), near = (a, b, by = 1e-3) => assert.ok(Math.abs(a - b) <= by, `${a} against ${b}`);
const csv = (path) => { const [head, ...rows] = source(`tools/research/detection_improvements/results/${path}`).trim().split("\n").map((l) => l.split(",")); return rows.map((r) => Object.fromEntries(head.map((k, i) => [k, r[i]]))); };

test("tolerance: window of the rules, orders of the pages", () => {
    assert.match(source("tools/research/order_analysis/analysis.py"), /half = max\(\.025\*order, \.65\/rev\)/);
    assert.equal(m.TOLERANCE, .025);
    const er = m.orders(m.BEARINGS.ER16K), page = source("docs/research/real-bearing-data.md").match(/ER16K \(Ottawa\)\*{0,2} \|.*\| ([\d., ]+) \| none \|/)[1].split(", ").map(Number);
    [er.BPFO, er.BPFI, er.BSF, er.FTF].forEach((v, i) => near(v, page[i]));
    near(m.orders(m.BEARINGS["6203"]).BSF, 1.994);
});
test("tolerance: a speed set too high makes every order too low", () => {
    for (const v of Object.values(m.lines("study", { speed: .02 }))) { near(v.off, 1 / 1.02 - 1, 1e-9); assert.ok(v.inside); }
    assert.ok(Object.values(m.lines("study", { speed: .03 })).every((v) => !v.inside));
    assert.ok(Object.values(m.lines("study", {})).every((v) => Math.abs(v.off) < 1e-9));
});
test("tolerance: a slower cage passes fewer balls over the outer race and more over the inner one", () => {
    const { BPFO, BPFI, FTF, BSF } = m.lines("ER16K", { slip: -.04 });
    near(BPFO.off, -.04, 1e-9);
    near(FTF.off, -.04, 1e-9);
    near(BPFO.seen + BPFI.seen, 9, 1e-9);
    assert.ok(BPFI.off > 0 && Math.abs(BSF.off) < 1e-9);
    const sorted = Object.values(m.ottawa).sort((a, b) => a - b);
    near(sorted[sorted.length >> 1] / m.orders(m.BEARINGS.ER16K).BPFO - 1, -.0435, 5e-4);
});
test("tolerance: every Ottawa outer race line lies outside the window", () => {
    const rows = csv("speed_ottawa_slip.csv").filter((r) => r.bearing === "O"), kinematic = m.orders(m.BEARINGS.ER16K).BPFO;
    assert.deepEqual(Object.values(m.ottawa), rows.map((r) => +r.carrier));
    for (const order of Object.values(m.ottawa)) assert.ok(order / kinematic - 1 < -m.TOLERANCE);
});
test("tolerance: curve of speed_tolerance_summary.csv, held-out Paderborn recordings", () => {
    const rows = csv("speed_tolerance_summary.csv").filter((r) => r.split === "test" && r.kind === "const" && r.dataset === "Paderborn");
    assert.equal(m.curve.length, new Set(rows.map((r) => +r.error_pct)).size);
    for (const [error, named, masked, of, accused, quieter, healthy] of m.curve) {
        const at = (types, key) => rows.filter((r) => +r.error_pct === error && types.includes(r.fault_type)).reduce((s, r) => s + +r[key], 0), races = ["outer", "inner"];
        assert.deepEqual([named, masked, of, accused, quieter, healthy], [at(races, "found"), at(races, "notch_found"), at(races, "n"), at(["healthy"], "false"), at(["healthy"], "notch_false"), at(["healthy"], "n")]);
    }
});
