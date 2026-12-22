import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const data = model("bearing-records"), folder = "tools/research/";
const csv = (path) => {                                                          // cells may be quoted
    const [head, ...rows] = source(folder + path).trim().split("\n").map((l) => [...l.matchAll(/("(?:[^"]|"")*"|[^,]*)(?:,|$)/g)].map((m) => m[1].replace(/^"|"$/g, "")));
    return rows.map((r) => Object.fromEntries(head.map((k, i) => [k, r[i]])));
};
const count = (evaluation, set, fault, limit = 16) => data.count(data.records(evaluation, set).filter((r) => r.fault === fault), limit);

test("recordings: every row of explorer.csv, with the same parts named at 16 dB", () => {
    const rows = csv("order_analysis/real_data/explorer.csv");
    let seen = 0;
    for (const set of data.SETS) for (const evaluation of data.evaluations(set)) {
        const wanted = new Map(rows.filter((r) => r.dataset === set && r.evaluation === evaluation).map((r) => [`${r.record} ${r.fault}`, r])), have = data.records(evaluation, set);
        assert.equal(have.length, wanted.size);
        for (const r of have) {
            const w = wanted.get(`${r.record} ${r.fault}`);
            assert.equal(data.named(r, 16).join(" "), w.suspects, `${evaluation} ${r.record}`);
            if (r.valid) data.KEYS.forEach((k, i) => assert.ok(Math.abs(r.db[i] - w[k]) < .0101, `${r.record} ${k}`));
            seen++;
        }
    }
    assert.equal(seen, rows.length);
});
test("recordings: totals of the page real-bearing-data.md", () => {
    const page = source("docs/research/real-bearing-data.md");
    assert.match(page, /outer ring 79 of 80, inner ring 74 of 80/);
    assert.deepEqual(["outer", "inner", "healthy"].map((f) => count("study", "Paderborn", f).hit), [79, 74, 40]);
    assert.deepEqual(["outer", "inner", "ball", "combined", "healthy"].map((f) => count("study", "Ottawa", f).hit), [0, 12, 0, 12, 1]);
    assert.deepEqual(["outer", "inner", "ball", "cage", "healthy"].map((f) => count("study", "UORED", f).hit), [7, 10, 7, 0, 19]);
    assert.deepEqual(["outer", "inner", "combined"].map((f) => count("mean", "Ottawa", f).hit), [0, 0, 0]);
    assert.equal(count("removed", "Paderborn", "healthy").hit, 0);
    assert.deepEqual(["outer", "inner", "healthy"].map((f) => count("corrected", "UORED", f).hit), [8, 1, 20]);
});
test("recordings: a higher limit never names more", () => {
    for (const set of data.SETS) for (const r of data.records("study", set)) assert.ok(data.named(r, 25).length <= data.named(r, 16).length);
});
