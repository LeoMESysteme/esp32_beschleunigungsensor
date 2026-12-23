import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const { SIGNALS, LEFT, RIGHT, header } = model("wiring"), plain = (v) => JSON.parse(JSON.stringify(v));
const generator = source("scripts/generate_wiring_diagrams.py"), driver = source("main/iis3dwb.cpp"), page = source("docs/hardware/verdrahtung.md");

test("wiring: pads and adapter pins of the generator", () => {
    const wires = [...generator.matchAll(/Connection\("(\w+)", "(\w+)", \(([\d, ]+)\)/g)].map(([, signal, pad, dil]) => [signal, pad, dil.split(",").filter((n) => n.trim()).map(Number)]);
    assert.equal(wires.length, 7);
    assert.deepEqual(plain(SIGNALS.map((s) => [s.id, s.pad, s.dil])).sort(), wires.sort());
    const side = (name) => generator.match(new RegExp(`${name} = \\(([^)]*)\\)`))[1].replaceAll('"', "").split(", ").reverse();
    assert.deepEqual(plain(LEFT), side("XIAO_RIGHT"));
    assert.deepEqual(plain(RIGHT), side("XIAO_LEFT"));
});
test("wiring: GPIO numbers and registers of the firmware", () => {
    for (const s of SIGNALS.filter((s) => s.gpio !== undefined)) assert.match(driver, new RegExp(`PIN_${s.id} = GPIO_NUM_${s.gpio};`));
    const text = SIGNALS.map((s) => s.carries).join(" "), register = (name) => parseInt(driver.match(new RegExp(`REG_${name} = (0x\\w+)`))[1]);
    assert.equal(register("WHO_AM_I") | 0x80, 0x8f);
    assert.equal(register("FIFO_DATA_OUT_TAG") | 0x80, 0xf8);
    for (const word of ["0x8F", "0xF8", "0x7B", "1 MHz", "5 MHz"]) assert.ok(text.includes(word), word);
    assert.match(driver, /PROBE_CLOCK_HZ = 1'000'000/);
    assert.match(source("main/iis3dwb.hpp"), /default_clock_hz = 5'000'000/);
    assert.match(driver, /write_reg\(REG_INT1_CTRL, 0x00\)/);
    assert.match(source("main/xyz_capture.cpp"), /FIFO_POLL_TICKS = pdMS_TO_TICKS\(4\)/);
});
test("wiring: adapter pins and ribbon contacts of the pin table", () => {
    const row = (name) => page.split("\n").find((line) => line.startsWith(`| ${name}`)).split("|").map((c) => c.replaceAll("`", "").trim());
    for (const s of SIGNALS) {
        const names = s.id === "3V3" ? ["VDD |", "VDDIO |"] : [s.id];
        names.forEach((name, i) => {
            const cells = row(name);
            assert.equal(cells[2], header(s.dil[i]), s.id);
            assert.equal(cells[3], String(s.j1[i]), s.id);
        });
    }
});
