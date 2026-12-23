// Compares the scripts of the finished site with their sources: data volume with section 4.1 of
// docs/research/detection-architecture-review.md, bearing orders and warnings with section 7.1 of
// docs/firmware/order-analysis-explained.md, the energy page with tools/energy-calculator.html, and what the search finds first.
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

test("search finds pages, parts and nets by name", () => {
    const context = load("site/dist/search-index.js", "site/dist/theme/search.js"), index = context.SEARCH, { find, extract, marker } = context.SiteSearch(index);
    for (const [query, name, url] of [["P2", "P2 Battery", "board.html#P2"], ["battery", "P2 Battery", "board.html#P2"], ["GND", "GND net", "board.html#net-GND"], ["net gnd", "GND net", "board.html#net-GND"],
        ["R15", "R15 82R", "board.html#part-R15"], ["U2", "U2 Port expander", "board.html#U2"], ["ADS1234", "U12 Bridge converter", "board.html#U12"], ["energy calculator", "Energy calculator", "energy.html"],
        ["tag_errors", "tag_errors", /datenpfad-und-verarbeitung.html#term-/], ["what does tag_errors mean", "tag_errors", /#term-/], ["WHO_AM_I", "WHO_AM_I", /#term-/], ["Abtastrate", "Sample rate", /#term-/],
        ["how do I flash", null, /quickstart/], ["how long does the battery last", null, /interval-energy/], ["Batterielaufzeit", null, /interval-energy/], ["Lagerdiagnose", "Bearing diagnosis", "bearing.html"], ["Akku", "P2 Battery", "board.html#P2"],
        ["copper layers", "Copper layers", "hardware/v1/layout.html"], ["board overview", "Board overview", "board.html"], ["learned set", "Learned set", "tools/hybrid-lernset.html"], ["project overview", "Project overview", "README.html"]]) {
        const [first] = find(query);
        if (name) assert.equal(`${first?.ref} ${first?.name}`.trim(), name, query);
        if (url instanceof RegExp) assert.match(first?.url ?? "nothing", url, query); else assert.equal(first?.url, url, query);
    }
    // Every word of the docs that stands for another one (config.SYNONYMS) finds a page that has all of it, and the reader sees what was searched.
    for (const [typed, word] of Object.entries(index.also)) {
        const hits = find(typed);
        assert.ok(hits.length && hits.some((h) => h.query === word), `${typed}: nothing for ${word}`);
        assert.equal(find(word).also, undefined, word);
    }
    assert.equal(find("Batterielaufzeit").also, "battery life");
    // The exact name of a term leads, also in a question and with other marks between its words.
    for (const query of ["what does tag_errors mean", "tag errors", "TAG_ERRORS?"]) assert.ok(find(query)[0].score >= 1095 && find(query)[0].name === "tag_errors", query);
    // A typed word that is frequent itself does not push out the word of the docs.
    for (const typed of ["cost", "interface", "last"]) if (index.also[typed]) assert.ok(find(typed).filter((h) => h.query === index.also[typed]).length >= Math.min(12, find(index.also[typed]).length), typed);
    assert.ok(find("battery flash gyroscope").length, "a word too many still finds the rest");
    const values = find("100n").map((h) => h.url);
    assert.ok(values[0].startsWith("board.html#part-C") && values.findIndex((u) => !u.startsWith("board.html")) <= 5, "100n: parts, then pages");
    // Plans and study files: after every page of the documentation, unless the page itself is named.
    const old = find("P2").filter((h) => h.page !== undefined).map((h) => index.pages[h.page][4]);
    assert.ok(old.includes(1) && old.indexOf(1) > old.lastIndexOf(0), "P2: archive below the documentation");
    assert.equal(find("architecture brief")[0].name, "Architecture brief");
    // Every place exists on its page, and the text below a result shows the word.
    const { BOARD, LAYERS } = load("site/dist/theme/board-data.js", "site/dist/theme/layers-data.js"), items = BOARD.items.map((i) => i.id);
    const nets = new Set(Object.values(BOARD.parts).flatMap((p) => p.pads.map((x) => x[1]))), copper = new Set(LAYERS.carrier.nets.map((n) => n[0]));
    for (const [kind, ref, , , url] of index.places) {
        const id = url.split("#")[1];
        assert.ok({ page: true, term: id?.startsWith("term-") && ref === "", item: items.includes(id), part: id === `part-${ref}` && ref in BOARD.parts, net: id === `net-${ref}` && nets.has(ref) && copper.has(ref) }[kind], url);
    }
    index.texts = {};
    for (const h of find("gravity").filter((h) => h.page !== undefined).slice(0, 5)) {
        if (!index.texts[h.page]) runInContext(read(`site/dist/search/${h.page}.js`), context);
        const text = index.texts[h.page][h.section];
        assert.ok(!marker("gravity").test(text) || extract(text, "gravity").slice(0, 60).toLowerCase().includes("gravity"), h.url);
    }
});

test("energy page uses the model of the calculator unchanged", () => {
    const block = read("tools/energy-calculator.html").match(/<script id="energy-model">([\s\S]*?)<\/script>/)[1];
    assert.ok(read("site/dist/theme/energy-model.js").includes(block.trim()));
});

test("energy page and full calculator give the same result for the same settings", () => {
    // The page hands its settings over in the address, the calculator reads them with fromAddress().
    const page = load("site/dist/theme/energy-model.js", "site/dist/theme/volume.js");
    const full = createContext({ URLSearchParams }), html = read("site/dist/tools/energy-calculator.html");
    page.URLSearchParams = URLSearchParams;
    for (const id of ["energy-model", "energy-address"]) runInContext(html.match(new RegExp(`<script id="${id}">([\\s\\S]*?)</script>`))[1], full);
    const { EnergyInputs, EnergyModel: M } = page;
    const both = (settings) => {
        const s = { ...EnergyInputs.withRadio(EnergyInputs.START, settings.radio ?? EnergyInputs.START.radio), ...settings }, inputs = EnergyInputs.scenario(s), address = EnergyInputs.address(s);
        const { scenario, page: own } = full.fromAddress(address), what = JSON.stringify(settings);
        assert.deepEqual({ ...scenario }, { ...inputs }, what);
        const here = [M.runtimeDays(inputs, s.mah), M.runtimeDays({ ...inputs, usable: s.cold / 100 }, s.mah)];
        const there = [full.EnergyModel.runtimeDays(scenario, own.capacity_ah * 1000), full.EnergyModel.runtimeDays({ ...scenario, usable: own.cold_usable }, own.capacity_ah * 1000)];
        here.forEach((v, i) => assert.ok(Math.abs(v - there[i]) < 1e-9 * v, `${what}: ${v} and ${there[i]} days`));
        return Math.round(here[0]);
    };
    const planned = { radio: "lora_wifi", firmware: "tuned" };
    assert.equal(both({}), 125);
    assert.equal(EnergyInputs.address(EnergyInputs.START), "", "the start of both pages is the same");
    assert.equal(both(planned), 364);
    for (const radio of ["wifi", "lora", "lora_wifi"]) for (const firmware of ["today", "tuned"]) for (const minutes of [2, 10, 90, 360]) for (const axes of [0, 1, 3]) both({ radio, firmware, minutes, axes });
    both({ ...planned, seconds: 0, mah: 2600, raw: .3, clips: 2, sf: 11, leak: 3.5, cold: 45, bytes: 120 });
    both({ wait: 32, seconds: 5, mah: 3450, clips: .5, leak: 0, cold: 75, bytes: 4096 });
    for (const bad of ["?radio=ble", "?interval_s=-5", "?interval_s=abc", "?usable=0", "?lora_dbm=17", "?toString=1", "?capacity_ah=0"]) assert.deepEqual({ ...full.fromAddress(bad).scenario }, { ...M.DEFAULTS }, bad);
});

test("bearing form names the wrong field and its limits", () => {
    const { BearingRules: R } = load("site/dist/theme/bearing-rules.js"), good = { balls: "9", ball_mm: "8", pitch_mm: "40", angle_deg: "0" };
    const read = (texts, last) => R.read({ ...good, ...texts }, last ?? Object.keys(texts)[0]);
    assert.equal(read({ ball_mm: "28,5", pitch_mm: "110" }).values.ball_mm, 28.5);
    for (const [texts, field, limits] of [[{ ball_mm: "999" }, "ball_mm", "1 to 13.68 mm"], [{ pitch_mm: "15" }, "pitch_mm", "23.4 to 400 mm"], [{ balls: "20" }, "balls", "4 to 15"], [{ balls: "9.5" }, "balls", "4 to 15"],
        [{ angle_deg: "75" }, "angle_deg", "0 to 60°"], [{ pitch_mm: "" }, "pitch_mm", "23.4 to 400 mm"], [{ ball_mm: "8 mm" }, "ball_mm", "1 to 13.68 mm"]]) {
        const found = read(texts);
        assert.equal(found.field, field);
        assert.ok(found.text.startsWith(R.fields[field].name) && found.text.includes(limits), found.text);
    }
    // The limits themselves are allowed values.
    for (const [, ...v] of R.examples) for (const field of ["balls", "ball_mm", "pitch_mm"]) {
        const g = Object.fromEntries(Object.keys(R.fields).map((k, i) => [k, v[i]]));
        for (const edge of R.range(field, g)) assert.ok(R.read(Object.fromEntries(Object.entries({ ...g, [field]: edge }).map(([k, x]) => [k, String(x)])), field).values, `${field} ${edge}`);
    }
});

test("labels of the orders chart touch no line and no other label", () => {
    const { DiagnosisData, BearingRules: R } = load("site/dist/tools/diagnosis-data.js", "site/dist/theme/bearing-rules.js");
    for (const [name, balls, ball_mm, pitch_mm, angle_deg] of R.examples) for (let width = 288; width <= 1640; width += 4) {
        const o = DiagnosisData.orders({ balls, ball_mm, pitch_mm, angle_deg }), most = Math.max(8, Math.ceil(Math.max(o.BPFI, 2 * o.BSF) + .6));
        const items = [["Outer", o.BPFO], ["Inner", o.BPFI], ["Ball", o.BSF], ["2 × ball", 2 * o.BSF], ["Cage", o.FTF]].sort((a, b) => a[1] - b[1]).map(([text, v]) => [16 + v / most * (width - 32), 7.2 * `${text} ${v.toFixed(2)}`.length]);
        const places = R.labels(items, 2, width - 2);
        const boxes = items.map(([x, w], i) => places[i][1] > 0 ? [x + 6, x + 6 + w] : places[i][1] ? [x - 6 - w, x - 6] : [x - w / 2, x + w / 2]);
        boxes.forEach(([a, b], i) => {
            assert.ok(a >= 0 && b <= width, `${name} at ${width} px leaves the chart`);
            boxes.forEach(([c, d], j) => {
                if (i === j) return;
                const [level, side] = places[j];
                assert.ok(level !== places[i][0] || a >= d || b <= c, `${name} at ${width} px: two labels meet`);
                assert.ok((side ? level : level - 1) < places[i][0] || items[j][0] < a - 2 || items[j][0] > b + 2, `${name} at ${width} px: a line crosses a label`);
            });
        });
    }
});

test("field of the board overview finds names, references, values and nets", () => {
    const { BOARD, BoardSearch } = load("site/dist/theme/board-data.js", "site/dist/theme/labels.js"), refs = (q) => BoardSearch(BOARD, q).refs.map((r) => r[0]);
    // Every text that the page shows for a part, a connection or a net leads to it.
    for (const i of BOARD.items) assert.ok(refs(i.name).includes(i.id) && refs(i.id).includes(i.id), i.id);
    for (const [ref, part] of Object.entries(BOARD.parts)) assert.equal(refs(ref)[0], BOARD.items.find((i) => i.with.includes(ref))?.id ?? ref, ref), assert.ok(BoardSearch(BOARD, part.value).refs.some((r) => r[2] === ref), part.value);
    for (const net of new Set(Object.values(BOARD.parts).flatMap((p) => p.pads.map((x) => x[1])).filter(Boolean))) assert.equal(BoardSearch(BOARD, net).nets[0], net);
    assert.deepEqual([refs("battery"), refs("converter")].map((r) => r.join()), ["P2,U3", "U3,U12"]);
    const sensor = BoardSearch(BOARD, "sensor");
    assert.ok(sensor.refs[0][0] === "P4" && !sensor.netFirst && sensor.nets.includes("SENSOR_1") && BoardSearch(BOARD, "gnd").netFirst);
});
