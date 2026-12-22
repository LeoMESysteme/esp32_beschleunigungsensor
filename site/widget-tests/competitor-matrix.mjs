import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const matrix = model("competitor-matrix"), tables = [];
let inside = false;
for (const line of source("docs/competitor-comparison.md").split("\n")) {
    const cells = line.replace(/^\|\s*|\s*\|$/g, "").split("|").map((c) => c.trim());
    if (line.startsWith("| Capability |")) { inside = true; tables.push([cells]); } else if (!line.startsWith("|")) inside = false;
    else if (inside && !line.startsWith("| ---")) tables.at(-1).push(cells);
}
const { products, rows } = matrix.matrix(tables), row = (name) => rows.findIndex((r) => r.name.startsWith(name));

test("competitor matrix: both tables have the same products, and only the price has no judgement", () => {
    assert.equal(tables.length, 2);
    assert.deepEqual(tables[0][0], tables[1][0]);
    assert.equal(products[0], "Us");
    const judged = new Set(rows.map((r) => r.name));
    assert.deepEqual(tables.flatMap((t) => t.slice(1)).map((r) => r[0]).filter((name) => !judged.has(name)), ["Price"]);
    for (const r of rows) assert.equal(r.states.length, products.length);
});
test("competitor matrix: the drawn figure shows the same states", () => {
    const figure = source("docs/assets/competitors/matrix.svg").match(/<desc[^>]*>([\s\S]*?)<\/desc>/)[1];
    for (const r of rows) assert.ok(figure.includes(`${r.name}: ${products.map((p, i) => `${p} ${r.states[i]}`).join(", ")}`), r.name);
});
test("competitor matrix: choosing criteria", () => {
    const offers = (names, how) => products.filter((_, p) => matrix.offers(rows, new Set(names.map(row)), p, { partly: false, plans: false, ...how }));
    assert.deepEqual(offers(["Physical speed input"]), ["Wired: ifm VSE, SKF IMx-8"]);
    assert.ok(offers(["Physical speed input"], { plans: true }).includes("Us"));
    assert.equal(offers([]).length, products.length);
    assert.ok(!offers(["Product on sale"], { partly: true, plans: true }).includes("Us"));
});
