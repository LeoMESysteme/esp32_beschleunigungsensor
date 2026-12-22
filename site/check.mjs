// Compares the scripts of the finished site with their sources: data volume with section 4.1 of
// docs/research/detection-architecture-review.md, bearing orders and warnings with section 7.1 of
// docs/firmware/order-analysis-explained.md, and the energy page with tools/energy-calculator.html.
// check.py starts it; alone: node --test site/check.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import { createContext, runInContext } from "node:vm";

const DIST = process.env.SITE_DIST ? pathToFileURL(`${process.env.SITE_DIST}/`) : new URL("dist/", import.meta.url);
const read = (path) => readFileSync(path.startsWith("site/dist/") ? new URL(path.slice(10), DIST) : new URL(`../${path}`, import.meta.url), "utf8");
function load(...files) {
    const context = createContext({});
    context.window = context.globalThis = context;
    for (const file of files) runInContext(read(file), context);
    return context;
}
const table = (text, heading) => text.slice(text.indexOf(heading)).match(/(?:^\|.*\n)+/m)[0].trim().split("\n").slice(2)
    .map((row) => row.replace(/^\||\|$/g, "").split("|").map((cell) => cell.replaceAll("*", "").trim()));

test("data volume equals the architecture review", () => {
    const { dataVolume } = load("site/dist/theme/volume.js"), MB = 1e6;
    const rows = Object.fromEntries(table(read("docs/research/detection-architecture-review.md"), "### 4.1 Yearly data volume"));
    const mb = (name) => parseFloat(rows[name]), digits = (value, printed) => assert.equal(Number(value.toPrecision(String(printed).replace(".", "").length)), printed);
    const year = (settings) => dataVolume({ interval_s: 600, perCycle: 0, ...settings }).total.year / MB;
    digits(year({ perCycle: 327 }), mb("Cycle results, 327 B every 10 min"));
    digits(year({ perCycle: 45 }), mb("LoRa status, 45 B every 10 min"));
    digits(year({ raw: 1 / 7 }), mb("Full raw clip once a week"));
    digits(year({ raw: 1 }), mb("Full raw clip once a day"));
    digits(year({ clips: 1 }), mb("Reduced envelope clip, 12 kB once a day"));
});

test("bearing orders and warnings equal the geometry study", () => {
    const { DiagnosisData, BearingRules } = load("site/dist/tools/diagnosis-data.js", "site/dist/theme/bearing-rules.js");
    const rows = table(read("docs/firmware/order-analysis-explained.md"), "### 7.1 Other geometries");
    let examples = 0;
    for (const [name, orders, warning] of rows) {
        const [balls, ball_mm, pitch_mm, angle_deg] = name.match(/\((.*)\)/)[1].match(/[\d.]+/g).map(Number);
        const o = DiagnosisData.orders({ balls, ball_mm, pitch_mm, angle_deg });
        orders.split(",").forEach((v, i) => assert.ok(Math.abs([o.BPFO, o.BPFI, o.BSF, o.FTF][i] - v) < 0.00051, `${name}: ${v}`));
        assert.equal([...new Set(BearingRules.warnings(o).map((w) => w.kind))].join(", ") || "none", warning, name);
        examples += BearingRules.examples.some(([, ...g]) => g.join() === [balls, ball_mm, pitch_mm, angle_deg].join());
    }
    assert.equal(examples, BearingRules.examples.length, "an example bearing is not in the study");
});

test("impacts of the drawing follow the orders", () => {
    // The spot on the outer race is hit when a ball passes it, on the inner race when it passes a ball.
    const { DiagnosisData } = load("site/dist/tools/diagnosis-data.js"), o = DiagnosisData.orders({ balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 });
    assert.ok(Math.abs(9 * o.FTF - o.BPFO) < 1e-12 && Math.abs(9 * (1 - o.FTF) - o.BPFI) < 1e-12);
});

test("energy page uses the model of the calculator unchanged", () => {
    const block = read("tools/energy-calculator.html").match(/<script id="energy-model">([\s\S]*?)<\/script>/)[1];
    assert.ok(read("site/dist/theme/energy-model.js").includes(block.trim()));
});
