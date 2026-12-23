import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const cable = model("sensor-cable"), sweep = JSON.parse(source("hardware/v1/verification/si/out/cable-sweep.json")), near = (a, b, d = .001) => assert.ok(Math.abs(a - b) <= d, `${a} and ${b}`);
test("sensor cable: every simulated value of the sweep", () => {
    assert.deepEqual([...cable.LENGTHS], sweep.lengths_mm);
    assert.deepEqual([...cable.OHMS], sweep.resistors_ohm);
    assert.deepEqual([cable.SENSOR, cable.WORST, cable.LIMIT], [sweep.sensor_output_ns, sweep.controller_worst_ns, sweep.overshoot_limit_V]);
    for (const g of sweep.grid) {
        const back = sweep.miso_ns[sweep.lengths_mm.indexOf(g.length_mm)];
        near(cable.used(g.length_mm, g.ohm, false), g.sck_ns + back + 50, .002);
        near(cable.over(g.length_mm, g.ohm, true), Math.max(0, g.overshoot_fast_V));
        near(cable.over(g.length_mm, g.ohm, false), Math.max(0, g.overshoot_nom_V));
    }
});
test("sensor cable: margins of the Rev A model and of the page", () => {
    const { timing } = JSON.parse(source("hardware/v1/verification/si/out/rev-a.json")), page = source("hardware/v1/verification/README.md");
    for (const r of timing.master_read) near(cable.margin(300, 82, r.f_MHz, r.case === "worst"), r.margin_ns, .02);
    near(cable.clock(300, 82, true), timing.fmax_MHz.worst, .01);
    assert.match(page, /\| 5 MHz \| \+7\.80 ns \|/);
});
