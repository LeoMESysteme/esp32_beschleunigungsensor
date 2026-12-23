import assert from "node:assert/strict";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { model, source } from "./load.mjs";

const target = model("energy-target"), context = createContext({});
runInContext(source("tools/energy-calculator.html").match(/<script id="energy-model">([\s\S]*?)<\/script>/)[1], context);
const energy = context.EnergyModel, all = { sleep: true, clock: true, radio: 6, boot: true, three: false, cores: false, revA: false, minutes: 10, mah: 7000 };
const last = (change) => { const state = { ...all, ...change }, [, , s, revA] = target.rows(energy, state).at(-1); return Math.round(target.days(energy, s, revA, state.mah)); };

test("energy target: every step as in the drawn figure", () => {
    const figure = source("docs/firmware/figures/interval-energy/path-to-target.svg").match(/<desc[^>]*>([\s\S]*?)<\/desc>/)[1];
    const printed = figure.split("interval. ")[1].split("; ").map((step) => step.match(/^(.+): ([\d.]+) mAh, (\d+) days/)).map((m) => [m[1], +m[2], +m[3]]), rows = target.rows(energy, { ...all, three: true, cores: true });
    assert.equal(printed.length, 7);
    printed.forEach(([name, mah, days], i) => {
        assert.equal(rows[i][0], name);
        assert.equal(Math.round(target.load(energy, rows[i][2], false) / 6 * 1000) / 1000, mah);
        assert.equal(Math.round(target.days(energy, rows[i][2], false, 7000)), days);
    });
    assert.match(figure, new RegExp(`allow ${(target.allowed(energy, rows[0][2], 7000) / 6).toFixed(3)} mAh`));
});
test("energy target: radios, axes and the supply of Rev A as in the table of the page", () => {
    const page = source("docs/firmware/interval-energy-explained.md");
    for (const [radio, name] of [[1, "Wi-Fi every cycle"], [6, "Wi-Fi, every 6th cycle"], [12, "Wi-Fi, every 12th cycle"], ["lora", "LoRa SF7 every cycle"]]) {
        const cells = page.split("\n").find((l) => l.startsWith(`| ${name} |`)).split("|").map((c) => +c.replaceAll("*", ""));
        assert.deepEqual([last({ radio }), last({ radio, three: true }), last({ radio, three: true, cores: true }), last({ radio, revA: true }), last({ radio, three: true, revA: true })], cells.slice(3, 8));
    }
});
test("energy target: a load at the limit lasts exactly the target", () => {
    const s = target.rows(energy, all)[0][2], k = target.rate(energy, s);
    assert.ok(Math.abs(Math.log1p(k * 5950 / target.allowed(energy, s, 7000)) / k / 24 - target.TARGET_DAYS) < 1e-9);
});
test("energy target: the constants of Rev A are those of target.py", () => {
    const python = source("tools/research/interval_energy/target.py"), code = source("site/theme/widgets/energy-target.js");
    assert.match(python, /REV_A_SLEEP_MA = 0\.025 \+ 0\.004 \* 3\.3 \/ V_BAT \+ V_BAT \/ 2000/);
    assert.match(code, /REV_A_SLEEP_MA = \(v\) => \.025 \+ \.004 \* 3\.3 \/ v \+ v \/ 2000/);
    assert.match(python, /REV_A_DIODE_V = 0\.17\n/);
    assert.match(code, /REV_A_DIODE_V = \.17,/);
});
