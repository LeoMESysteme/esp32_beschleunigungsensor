import assert from "node:assert/strict";
import { test } from "node:test";
import { model, source } from "./load.mjs";

const explorer = model("frame-explorer"), examples = JSON.parse(source("docs/assets/interfaces/example-frames.json")).frames;
const same = (value) => Array.isArray(value) ? value.map(same) : typeof value === "number" && !Number.isFinite(value) ? (Number.isNaN(value) ? "NaN" : value > 0 ? "inf" : "-inf") : value;
test("frame explorer: every field reads as the example file says", () => {
    assert.equal(explorer.frames.length, examples.length);
    for (const [i, frame] of explorer.frames.entries()) {
        const example = examples[i];
        assert.equal(Buffer.from(frame.bytes).toString("hex"), example.hex);
        assert.equal(JSON.stringify(frame.fields.map((f) => [f.name, f.type, f.offset, f.size])), JSON.stringify(example.fields.map((f) => [f.name, f.type, f.offset, f.size])));
        for (const [k, field] of frame.fields.entries()) assert.equal(JSON.stringify(same(explorer.value(frame, field))), JSON.stringify(example.fields[k].value), `${frame.id}, ${field.name}`);
    }
});
test("frame explorer: CRC", () => {
    assert.match(source("main/frames.hpp"), /crc_check_input\.size\(\)\) == 0x4B37/);
    assert.equal(explorer.crc(new TextEncoder().encode("123456789")), 0x4b37);
    for (const { bytes } of explorer.frames) {
        const sum = explorer.checksum(bytes), damaged = bytes.slice();
        assert.equal(sum.sent, sum.computed);
        damaged[20] ^= 1;
        assert.notEqual(explorer.checksum(damaged).computed, sum.sent);
    }
});
test("frame explorer: bits as in the firmware and on the page", () => {
    const code = source("main/frame_builder.cpp"), monitor = source("main/monitor.hpp"), page = source("docs/usb-schnittstellen.md");
    const word = (name, v, id = "band-header") => explorer.words(id, { part: "body", name }, v);
    for (const [name, text] of [["HOLDING", "thresholds held"], ["FIXED", "fixed mode"], ["DROP", "drops on"], ["RHYTHM", "rhythm mode"], ["RESTORED", "band restored"], ["HYBRID", "hybrid learned set"]])
        assert.equal(word("State", +code.match(new RegExp(`BAND_${name} = (\\d+)`))[1]), text);
    for (const [name, text] of [["above", "above the trigger"], ["below", "below the drop trigger"], ["outside", "outside the end lines"], ["learned", "learned"], ["ignored", "not finite"]])
        assert.equal(word("Verdict", +monitor.match(new RegExp(`verdict_${name} = (\\d+)`))[1]), text);
    for (const [name, text] of [["fast_path", "100 ms path"], ["max_length", "maximum length"], ["session_end", "session end"], ["rhythm_extra", "extra impact"], ["rhythm_missing", "missing impact"], ["rhythm_strength", "impact strength"], ["drop", "drop"]])
        assert.equal(word("Flags", +monitor.match(new RegExp(`flag_${name} = (\\d+)`))[1], "event-start"), text);
    assert.match(page, /\| 5 \| 32 \| The band was restored/);
});
test("frame explorer: the tables of the page have the offsets of the frames", () => {
    const page = source("docs/usb-schnittstellen.md");
    for (const id of ["info", "raw", "spectrum", "band-header", "band-channel", "event-start", "status", "error"])
        for (const f of examples.find((e) => e.id === id).fields.filter((f) => f.part === "body"))
            assert.ok(new RegExp(`^\\| ${f.offset} \\| [^|]+ \\| ${f.name.replace(/[.*+?^$()]/g, "\\$&")} \\| \`${f.type.split(" ")[0]}\``, "m").test(page), `${id}: ${f.offset} ${f.name}`);
});
