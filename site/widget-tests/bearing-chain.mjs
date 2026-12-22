import assert from "node:assert/strict";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { model, source } from "./load.mjs";

const chain = model("bearing-chain"), context = createContext({});
runInContext(source("tools/diagnosis-data.js"), context);
const rules = context.DiagnosisData;
const csv = (path) => { const [head, ...rows] = source(path).trim().split("\n").map((l) => l.split(",")); return rows.map((r) => Object.fromEntries(head.map((k, i) => [k, r[i]]))); };
const run = (settings, pulses = true) => { const { rev, lines } = chain.spectrum(chain.envelope(chain.signal(settings)), settings, pulses); return { rev, lines, found: rules.scoreComponents(lines, 1 / rev, chain.ORDERS, 0) }; };
const suspects = ({ found }) => Object.keys(found).filter((k) => found[k].suspect).join(" ");

test("signal chain: simulator constants of signals.py, orders of the study bearing", () => {
    const code = source("tools/research/order_analysis/signals.py");
    assert.match(code, /np\.exp\(-delay \/ 0\.0007\) \* np\.cos\(2 \* np\.pi \* 3000 \* delay\)/);
    assert.match(code, /shaft_g=0\.02/);
    const bearing = rules.orders({ balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 });
    for (const [k, v] of Object.entries(chain.ORDERS)) assert.ok(Math.abs(bearing[k] - v) < 1e-9, k);
});
test("signal chain: scores within 2.5 dB of the medians of trials.csv, 10.65 s", () => {
    const rows = csv("tools/research/order_analysis/trials.csv").filter((r) => r.seconds === "10.6496" && +r.amplitude_g >= .02);
    assert.equal(rows.length, 6);
    for (const r of rows) for (const [part, column] of [["BPFO", "db_outer"], ["BPFI", "db_inner"], ["FTF", "db_cage"]]) {
        if (part === "FTF" && +r.amplitude_g < .08) continue;                     // below the limit it is noise
        const got = run({ part, rpm: 1500, peak: +r.amplitude_g, ramp: r.ramp_rpm / 1500 }).found[part].score_db;
        assert.ok(Math.abs(got - r[column]) < 2.5, `${part} ${r.amplitude_g} g, ramp ${r.ramp_rpm}: ${got} against ${r[column]} dB`);
    }
});
test("signal chain: ball with hits 1 : 0.5 as in signatures.csv", () => {
    for (const r of csv("tools/research/order_analysis/signatures.csv").filter((r) => r.seeds === "held_out" && r.case === "ball with hits 1 : 0.5")) {
        const got = run({ part: "BSF", rpm: 1500, peak: +r.amplitude_g, ramp: .6 });
        assert.equal(suspects(got), "BSF");
        assert.ok(Math.abs(got.found.BSF.score_db - r.db_ball) < 2.5, `${got.found.BSF.score_db} against ${r.db_ball}`);
    }
});
test("signal chain: names each damaged part, none without damage, none without pulses at a changing speed", () => {
    for (const rpm of [600, 1500, 3000]) assert.equal(suspects(run({ part: "", rpm, peak: .05 })), "", `healthy at ${rpm}`);
    for (const part of Object.keys(chain.ORDERS)) assert.equal(suspects(run({ part, rpm: 1500, peak: .1 })), part);
    assert.equal(suspects(run({ part: "BPFO", rpm: 1500, peak: .02, ramp: .6 })), "BPFO");
    assert.equal(suspects(run({ part: "BPFO", rpm: 1500, peak: .02, ramp: .6 }, false)), "");
});
