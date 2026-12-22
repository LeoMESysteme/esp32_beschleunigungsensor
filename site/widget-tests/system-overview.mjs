import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const { BLOCKS, rate, SPI, RAW } = model("system-overview"), main = (file) => source(`main/${file}`);
const near = (a, b, part) => assert.ok(Math.abs(a / b - 1) < part, `${a} is not within ${part * 100} % of ${b}`);

test("system overview: data rates against the frame sizes of the recorder and the measured rates", () => {
    const recorder = source("scripts/capture_xyz.py"), widths = { B: 1, H: 2, I: 4, Q: 8, f: 4, x: 1 };
    const bytes = (name) => [...recorder.match(new RegExp(`^${name} = struct\\.Struct\\(">([^"]+)"\\)`, "m"))[1].matchAll(/(\d*)(\w)/g)].reduce((sum, [, n, c]) => sum + (+n || 1) * widths[c], 0);
    const frame = bytes("ENVELOPE") + 3 + bytes("COMMON");
    const values = frame + bytes("STATS_HEAD") + bytes("STATS_VALUES") + frame + bytes("BAND_HEADER_BODY") + 9 * (frame + bytes("BAND_CHANNEL_BODY"));
    assert.equal(rate("monitoring", false), values);
    near(RAW, 26667 / 64 * (frame + bytes("RAW_HEAD") + 384), 1e-9);
    const spectra = 3 * (3 * (frame + bytes("SPECTRUM_HEAD")) + 4 * 2049);
    near(rate("full", false), RAW + spectra + values, 1e-9);
    const wifi = source("docs/wifi-tcp.md");                           // measured on 2026-12-13 and 2026-12-16
    near(rate("monitoring", false), +wifi.match(/\*\*([\d,]+) B\/s\*\*/)[1].replace(",", ""), .01);
    near(rate("full", false), +wifi.match(/12 min \| before \| 0 \| ([\d.]+) KiB/)[1] * 1024, .01);
    near(rate("monitoring", true) - rate("monitoring", false), 1e4 / 24 * (frame + bytes("RAW_HEAD") + 6 * 24), .001);
    assert.match(main("monitor.cpp"), /std::min<uint64_t>\(end - send_pos, raw_chunk_samples\)/);                 // a live frame carries what has arrived: 64 × 3 / 8 samples
    assert.match(main("gsvmulti_stream.cpp"), /TICK_US = 100'000/);
    assert.equal(rate("gsvmulti", false), 10 * +source("docs/usb-schnittstellen.md").match(/fixed length of (\d+) characters/)[1]);
    assert.equal(SPI, 26667 * 7);
});
test("system overview: numbers in the texts are those of the firmware", () => {
    const capture = main("xyz_capture.hpp"), code = main("xyz_capture.cpp"), processing = main("processing.hpp");
    for (const [text, pattern] of [[capture, /nominal_rate_hz = 26667/], [capture, /samples_per_block = 64/], [capture, /ring_blocks = 128/], [code, /pdMS_TO_TICKS\(4\)/], [code, /FIFO_CAPACITY = 512/],
        [processing, /output_rate_hz = 10000/], [processing, /window_samples = 10000/], [processing, /fft_size = 4096/], [main("tcp_port.hpp"), /5001/], [main("monitor.cpp"), /RAW_RING = 1U << 18/], [main("iis3dwb.hpp"), /default_clock_hz = 5'000'000/]]) assert.match(text, pattern);
    assert.equal(Math.floor(2 ** 18 / 1e4), 26);
    assert.equal(Math.round(128 * 64 / 26667 * 1000), 307);
});
test("system overview: every link leads to a page and a heading", () => {
    for (const { page } of Object.values(BLOCKS)) {
        const [file, anchor] = page.split("#");
        assert.ok(existsSync(new URL(`../../${file}`, import.meta.url)), file);
        if (!anchor) continue;
        const slugs = [...source(file).matchAll(/^#+ (.+)$/gm)].map(([, t]) => t.toLowerCase().replace(/[^\w\- ]/g, "").replaceAll(" ", "-"));
        assert.ok(slugs.includes(anchor), page);
    }
});
