import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const speed = model("speed-levels"), number = (t) => +t.replace("−", "-");
test("speed levels: thresholds of the part selection and the fitted divider of the parts list", () => {
    const parts = source("docs/todo/modular-sensor-pcb-v1.1-parts.md"), bom = source("hardware/v1/carrier/bom.csv");
    const rise = +parts.match(/\| VT\+ \| \d\.\d+–(\d\.\d+) V/)[1], fall = +parts.match(/\| VT− \| (\d\.\d+)–/)[1];
    const { low, high } = speed.limits([0, 1]);
    assert.ok(Math.abs(high - rise) < 1e-9 && Math.abs(low - fall) < 1e-9);
    assert.deepEqual([...speed.dividers.fitted], ["R16", "R18"].map((r) => +bom.match(new RegExp(`^${r},(\\d+)k`, "m"))[1]));
});
test("speed levels: margins as in the table of the verification page, assumed levels as on the SPICE page", () => {
    const page = source("hardware/v1/verification/README.md"), spice = source("hardware/v1/verification/spice.md");
    const rows = { v3: "3.3 V push-pull", v5: "5 V push-pull", oc: "Open collector, pulled up to USB 5 V (R20 to R22, D8, D9 added)", htl: "24 V HTL" };
    for (const [key, name] of Object.entries(rows)) {
        const cells = page.split("\n").find((l) => l.startsWith(`| ${name} |`)).split("|").slice(2, 5);
        ["low", "fitted", "htl"].forEach((d, i) => {
            const divider = speed.dividers[d], { low, high } = speed.limits(divider), [top, bottom] = speed.encoders[key];
            const [up, down] = cells[i].match(/[+−][\d.]+/g).map(number);
            assert.ok(Math.abs((top ?? speed.pulled(divider)) - high - up) < .006, `${name}, ${d}, high`);
            assert.ok(Math.abs(low - bottom - down) < .006, `${name}, ${d}, low`);
        });
    }
    assert.match(spice, /3\.3 V push-pull [^|]*\| High ≥ 2\.9 V, low ≤ 0\.4 V/);
    assert.match(spice, /5 V push-pull \| High ≥ 4\.0 V, low ≤ 0\.5 V/);
    assert.match(spice, /24 V HTL push-pull \| High ≥ 20 V, low ≤ 2\.0 V/);
});
