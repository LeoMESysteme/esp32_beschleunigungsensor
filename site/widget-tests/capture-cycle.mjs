import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const cycle = model("capture-cycle"), number = (text, pattern) => +pattern.exec(text)[1].replaceAll("'", "").replaceAll(",", "");
test("capture cycle: constants of the firmware", () => {
    const capture = source("main/xyz_capture.cpp"), head = source("main/xyz_capture.hpp"), driver = source("main/iis3dwb.hpp"), processing = source("main/processing.hpp");
    assert.equal(cycle.CAPACITY, number(capture, /FIFO_CAPACITY = (\d+)/));
    assert.equal(cycle.POLL, number(capture, /FIFO_POLL_TICKS = pdMS_TO_TICKS\((\d+)\)/));
    assert.equal(cycle.SAMPLES, number(head, /samples_per_block = (\d+)/));
    assert.equal(cycle.ENTRY, number(driver, /fifo_entry_bytes = (\d+)/));
    assert.equal(number(driver, /default_clock_hz = ([\d']+)/), 5e6);
    assert.equal(cycle.FFT_SIZE, number(processing, /fft_size = (\d+)/));
});
test("capture cycle: agrees with the measured hour and with the drawn figure", () => {
    const run = cycle.run({}), log = source("docs/diagnostics/spi-fifo-debugging.md"), drawn = source("docs/assets/chain-cycle.svg");
    const [, wakes, blocks] = /FIFO wake-ups \| [\d,]+: (\d+) per second, ([\d.]+) blocks per wake/.exec(log);
    assert.ok(Math.abs(run.wakesPerSecond / wakes - 1) < .03, `${run.wakesPerSecond} wakes per second`);
    assert.ok(Math.abs(run.perWake / blocks - 1) < .03, `${run.perWake} blocks per wake`);
    assert.equal(run.highest, number(drawn, /highest FIFO level is (\d+)/));
    assert.equal(run.wakesPerSecond.toFixed(0), /gives (\d+) wakes/.exec(drawn)[1]);
    assert.ok(Math.abs(cycle.RATE * 3600.18e3 - number(log, /\| Samples \| ([\d,]+)/)) < 1);
});
test("capture cycle: what stops a recording", () => {
    const { from, before, after } = cycle.view(), window = { from, to: from + 40, end: from + 80 }, stops = (stall, stallAt) => cycle.run({ ...window, stall, stallAt }).overrun !== null;
    assert.equal(cycle.run({ ...window }).overrun, null);
    assert.equal(cycle.run({ ...window }).highest, cycle.run({}).highest);      // the picture holds the worst case of the minute
    assert.ok(!stops(6, after) && stops(6.5, after));                           // the pages say 6 ms
    assert.ok(!stops(10, before) && stops(20, before));
    assert.notEqual(cycle.run({ clock: 1 }).overrun, null);                     // a burst takes longer than a block needs to arrive
    assert.equal(cycle.run({ clock: 2.5 }).overrun, null);
    assert.ok(cycle.run({ dma: false }).busy - cycle.run({}).busy > 25);        // measured on 2026-12-04: 27.9 points
});
