import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const rate = model("data-rate"), size = Object.fromEntries(JSON.parse(source("docs/assets/interfaces/example-frames.json")).frames.map((f) => [f.id, f.bytes]));
const near = (a, b, share) => assert.ok(Math.abs(a / b - 1) < share, `${a} against ${b}`);
test("data rate: sizes of the example frames", () => {
    near(rate.data.RAW, 80000 / 3 / 64 * size.raw, 1e-6);
    assert.equal(rate.data.STATS, size.stats);
    assert.equal(rate.data["Band group"], size["band-header"] + 9 * size["band-channel"]);
    assert.equal(rate.data.SPECTRUM, 9 * (size.spectrum - 49 * 4) + 3 * 2049 * 4);
    assert.equal(rate.data.EVENT, size["event-start"] + size["event-end"]);
    near(rate.data["Event raw, live"], 1e4 / 24 * size["raw-event"], 1e-6);
});
test("data rate: agrees with the measurements in docs/wifi-tcp.md", () => {
    const page = source("docs/wifi-tcp.md");
    near(rate.rate("monitoring", 0, 10, 1), +page.match(/USB \(COM14\).*\*\*([\d,]+) B\/s\*\*/)[1].replace(",", ""), .01);
    near(rate.rate("full", 0, 10, 1), Math.max(...[...page.matchAll(/\| 0 \| ([\d.]+) KiB\/s/g)].map((m) => +m[1])) * 1024, .01);
    assert.match(source("main/monitor.cpp"), /3600, 2, 2, 30, 0\.0f/);                // default: 2 s before the trigger
});
