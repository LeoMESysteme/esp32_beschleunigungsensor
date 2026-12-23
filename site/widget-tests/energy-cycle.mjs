import assert from "node:assert/strict";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { model, source } from "./load.mjs";

const cycle = model("energy-cycle"), context = createContext({});
runInContext(source("tools/energy-calculator.html").match(/<script id="energy-model">([\s\S]*?)<\/script>/)[1], context);
const energy = context.EnergyModel, base = { radio: "wifi", tuned: false, axes: 1, minutes: 10, wait: false };
const days = (change) => Math.round(energy.runtimeDays(cycle.scenario(energy, { ...base, ...change }), 7000));
const page = source("docs/firmware/interval-energy-budget.md");
/* Last column of a row of a runtime table, in the part of the page after a heading. */
const row = (heading, radio, minutes) => +page.slice(page.indexOf(`### ${heading}`)).split("\n").find((l) => l.startsWith(`| ${radio} | ${minutes} min |`)).split("|").at(-2);

test("energy cycle: runtimes are those of the budget page", () => {
    for (const minutes of [10, 30, 60]) {
        assert.equal(days({ minutes }), row("Baseline", "Wi-Fi, 3 s connect", minutes));
        assert.equal(days({ minutes, wait: true }), row("Baseline", "Wi-Fi, 32 s CAN Edge wait", minutes));
        assert.equal(days({ minutes, radio: "lora" }), row("Baseline", "LoRa SF7, +22 dBm", minutes));
        assert.equal(days({ minutes, tuned: true }), row("Radio split and batched sending, tuned", "Wi-Fi only, 3 s connect", minutes));
        assert.equal(days({ minutes, tuned: true, radio: "batch" }), row("Radio split and batched sending, tuned", "Wi-Fi, batched every 6th", minutes));
        assert.equal(days({ minutes, tuned: true, radio: "lora" }), row("Radio split and batched sending, tuned", "LoRa SF7 only", minutes));
    }
});
test("energy cycle: the drawn phases carry the charge of a cycle that sends", () => {
    for (const change of [{}, { tuned: true, radio: "lora", axes: 3 }, { wait: true }]) {
        const state = { ...base, ...change }, drawn = cycle.phases(energy, state).reduce((q, [, , s, ma]) => q + s * ma / 3600, 0);
        assert.ok(Math.abs(drawn - energy.cycleMah(energy.cycle(cycle.scenario(energy, state)))) < 1e-12);
    }
});
test("energy cycle: every phase belongs to a group, and the shares add up to the usable charge", () => {
    for (const radio of ["wifi", "batch", "lora"]) for (const tuned of [false, true]) {
        const state = { ...base, radio, tuned, wait: radio !== "lora" }, sum = cycle.shares(energy, state, 7000).reduce((q, x) => q + x[2], 0);
        const intervals = energy.runtimeHours(cycle.scenario(energy, state), 7000) * 6;
        assert.ok(Math.abs(sum * intervals / 5950 - 1) < 1e-9);
    }
});
