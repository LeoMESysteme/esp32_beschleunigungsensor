// Compares the rebuilt tool pages with the pages they replace: every piece of copper and every stroke of the copper layers
// with hardware/v1/layout.html, every reading of the learned set with docs/research/hybrid-lernset.html, and the pages from
// tools/ with their sources, which may only differ in header, colours and the words of site/tool_edits.json.
// check.py starts it; alone: node --test site/check_tools.mjs
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { pathToFileURL } from "node:url";
import { createContext, runInContext } from "node:vm";

const DIST = process.env.SITE_DIST ? pathToFileURL(`${process.env.SITE_DIST}/`) : new URL("dist/", import.meta.url);
const built = (path) => readFileSync(new URL(path, DIST), "utf8"), source = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const near = (v) => Math.floor(+(v * 100).toFixed(3) + .5);
const LAYERS = JSON.parse(built("theme/layers-data.js").replace(/^LAYERS=/, ""));

/* Strokes of path data as "width: x y x y" with the lower end first, so that direction and grouping do not matter. */
const key = (width, a, b) => `${width}: ${[a, b].map((p) => p.join(" ")).sort().join(" ")}`;
function strokes(width, d, into) {
    let x = 0, y = 0, start = [0, 0];
    for (const [, kind, rest] of d.matchAll(/([MLAlhvaz])([^A-Za-z]*)/g)) {
        const n = (rest.match(/-?\d+/g) ?? []).map(Number), from = [x, y];
        if (kind === "M") { [x, y] = start = n; continue; }
        if (kind === "z") [x, y] = start;
        else if (kind === "a") { x += n[5]; y += n[6]; } else { x += kind === "v" ? 0 : n[0]; y += kind === "v" ? n[0] : kind === "h" ? 0 : n[1]; }
        if (x !== from[0] || y !== from[1]) into.add(key(width, from, [x, y]));
    }
}
/* Tracks, circles and filled shapes of one layer of the old page. */
function plotted(board, layer) {
    const svg = source("hardware/v1/layout.html").match(new RegExp(`<svg id="${board}"[\\s\\S]*?</svg>`))[0];
    const part = svg.split(/(?=<g data-layer=")/).find((g) => g.startsWith(`<g data-layer="${layer}"`));
    const out = { lines: new Set(), copper: new Set(), holes: new Set(), boxes: new Set(), large: 0 };
    let width = 0, ground = false;
    for (const m of part.matchAll(/<g style="([^"]*)"|<circle cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"|<path (?:style="([^"]*)"\s+)?d="([^"]*)"/g)) {
        if (m[1]) { const w = m[1].match(/stroke-width:([\d.]+)/); width = w && m[1].includes("fill:none") ? near(w[1]) : 0; ground = m[1].includes("#14232e"); continue; }
        if (m[2] && width) { const [x, y, r] = [near(m[2]), near(m[3]), near(m[4])]; out.lines.add(key(width, [x - r, y], [x + r, y])); continue; }
        if (m[2]) { (ground ? out.holes : out.copper).add([near(m[2]), near(m[3]), near(m[4])].join()); continue; }
        const pen = m[5]?.includes("stroke:none") ? 0 : width;        // a filled shape between strokes
        const points = [...m[6].matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map((p) => [near(p[1]), near(p[2])]);
        if (m[6].includes("A")) { const n = m[6].match(/-?[\d.]+/g).map(Number); out.lines.add(key(pen, [near(n[0]), near(n[1])], [near(n[7]), near(n[8])])); }
        else if (pen && points.length === 2) { if (points[0].join() !== points[1].join()) out.lines.add(key(pen, ...points)); }
        else if (pen) points.forEach((p, i) => { const q = points[i + 1] ?? (m[6].includes("Z") ? points[0] : p); if (p.join() !== q.join()) out.lines.add(key(pen, p, q)); });
        else if (m[6].includes("Z") && points.length === 4) { const [xs, ys] = [0, 1].map((i) => points.map((p) => p[i])); out.boxes.add([Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)].join()); }
        else out.large++;
    }
    return out;
}
const missing = (a, b) => [...a].filter((x) => !b.has(x));
/* Sets of boxes agree within one hundredth of a millimetre, the rounding of the data. */
const close = (a, b) => [...a].filter((x) => { const p = x.split(",").map(Number); return ![...b].some((y) => y.split(",").every((v, i) => Math.abs(v - p[i]) <= 1)); });

for (const board of ["carrier", "vibration"]) test(`copper of the ${board} equals the old layer page`, () => {
    const data = LAYERS[board];
    let tracks = 0;
    for (const layer of [0, 1, 2, 3]) {
        const old = plotted(board, layer), lines = new Set(), round = new Set(), boxes = new Set();
        for (const [, byLayer] of data.nets) for (const [width, d] of byLayer[layer] ?? []) strokes(width, d, lines);
        assert.deepEqual([missing(old.lines, lines), missing(lines, old.lines)], [[], []], `tracks on layer ${layer}`);
        tracks += lines.size;
        for (const [, , , at, x, y, w, h] of data.pads) if (at === layer || at < 0) h ? boxes.add([x - w / 2, y - h / 2, x + w / 2, y + h / 2].join()) : round.add([x, y, w / 2].join());
        for (const [, x, y, w, h] of (data.free[layer] ?? "").matchAll(/M(\d+) (\d+)h(\d+)v(\d+)/g)) boxes.add([+x, +y, +x + +w, +y + +h].join());
        assert.deepEqual([close(old.boxes, boxes), close(boxes, old.boxes)], [[], []], `square pads on layer ${layer}`);
        assert.deepEqual([close(old.copper, round), close(round, old.copper)], [[], []], `round pads on layer ${layer}`);
        const vias = new Set(data.nets.flatMap(([, , v]) => v.flatMap((x, i) => i % 2 ? [] : [`${x},${v[i + 1]},30`])));
        assert.deepEqual(missing(vias, old.holes), [], `vias on layer ${layer}`);
        assert.equal([...old.holes].filter((h) => h.endsWith(",30")).length, vias.size, `number of vias on layer ${layer}`);
        assert.equal(old.large, data.nets.filter(([, , , planes]) => planes[layer]).length, `planes on layer ${layer}`);
    }
    assert.ok(tracks > (board === "carrier" ? 700 : 60), `${tracks} tracks`);
    assert.ok(data.pads.every(([, , net]) => net >= -1 && net < data.nets.length));
});

test("letters and outlines equal the old layer page", () => {
    let count = 0;
    for (const board of ["carrier", "vibration"]) for (const layer of [4, 5, 6, 7]) {
        const old = plotted(board, layer), lines = new Set();
        for (const [width, d] of LAYERS[board].art[layer]) if (width) strokes(width, d, lines);
        assert.deepEqual([missing(old.lines, lines), missing(lines, old.lines)], [[], []], `${board}, layer ${layer}`);
        count += old.lines.size;
    }
    assert.ok(count > 3000, `${count} strokes`);
});

test("nets on the pads equal the board overview", () => {
    const { parts } = JSON.parse(built("theme/board-data.js").replace(/^BOARD=/, "")), { pads, nets } = LAYERS.carrier;
    let count = 0;
    for (const [ref, number, net] of pads) if (parts[ref]) {
        assert.ok(parts[ref].pads.some(([n, name]) => n === number && name === (net < 0 ? "" : nets[net][0])), `${ref} ${number}`);
        count++;
    }
    assert.ok(count > 200, `${count} pads`);
});

test("learned set shows the numbers of its source", () => {
    const page = source("docs/research/hybrid-lernset.html"), script = page.match(/<script>([\s\S]*?)<\/script>/)[1];
    const elements = {}, listeners = {}, make = () => ({ style: {}, className: "" });
    const element = (id) => elements[id] ??= { value: "", textContent: "", children: [], replaceChildren(...c) { this.children = c; }, addEventListener: (_, f) => { listeners[id] = f; } };
    let view = "hybrid";
    Object.assign(element("magnitude"), { valueAsNumber: -2 });
    Object.assign(element("hours"), { valueAsNumber: 6 });
    runInContext(script, createContext({ document: { getElementById: element, createElement: make, querySelector: () => ({ value: view }) } }));
    const context = createContext({});
    context.window = context;
    runInContext(built("theme/learned-model.js"), context);
    const L = context.LearnedSet, same = (a, b, what) => assert.equal(JSON.stringify(a), JSON.stringify(b), what);
    let count = 0;
    for (let i = 0; i <= 320; i++) {
        elements.magnitude.valueAsNumber = +(-6 + i * .025).toFixed(3);
        listeners.magnitude();
        same(L.bin(elements.magnitude.valueAsNumber).texts, { value: elements.value.value, width: elements.width.value, relative: elements.relative.value }, `value ${i}`);
        count++;
    }
    for (view of ["original", "middle", "hybrid"]) {
        listeners.positions();
        same(L.positions[view].map(([x, y]) => [`${x}%`, `${y}%`]), elements.bin.children.map((d) => [d.style.left, d.style.top]), view);
        assert.equal(L.info[view], elements["positions-info"].textContent);
    }
    for (let h = 1; h <= 24; h++) {
        elements.hours.valueAsNumber = h;
        listeners.hours();
        const p = L.progress(h);
        same(p.texts, { hours: elements["hour-count"].value, learned: elements.learned.value, older: elements.older.value }, `${h} hours`);
        same(p.blocks, elements["hour-blocks"].children.map((b) => b.className), `${h} hours`);
    }
    for (const edge of L.edges) assert.ok(page.includes(`<span>${edge}</span>`));
    const doc = source("docs/research/hybrid-lernset.md");
    assert.ok(doc.includes(`at most ${L.HISTOGRAM_BYTES.toLocaleString("en-GB")} bytes`) && doc.includes(`need ${L.EXACT_BYTES.toLocaleString("en-GB")} bytes`));
    // Limits of the sliders and the sentences below the figures.
    const now = built("tools/hybrid-lernset.html"), plain = (t) => t.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    for (const id of ["magnitude", "hours"]) for (const a of ["min", "max", "step", "value"]) {
        const value = (t) => t.match(new RegExp(`<input[^>]*id="${id}"[^>]*>`))[0].match(new RegExp(`\\b${a}="([^"]*)"`))[1];
        assert.equal(value(now), value(page), `${id} ${a}`);
    }
    for (const [, text] of page.matchAll(/<p>([\s\S]*?)<\/p>/g)) assert.ok(plain(now).includes(plain(text).trim()), text);
    assert.equal(count, 321);
});

test("pages from tools/ keep their markup and scripts", () => {
    // Colours, links to pages of the site and the title are translated, and the words of site/tool_edits.json are replaced once each;
    // everything else has to be the same.
    const edits = JSON.parse(readFileSync(new URL("tool_edits.json", import.meta.url), "utf8"));
    const level = (t) => t.replace(/light-dark\((#[0-9a-f]{6}), #[0-9a-f]{6}\)/g, "#").replace(/#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b/g, "#").replace(/\.py\.html(?=["'])/g, ".py")
        .replace(/((?:href=)?["'])[\w./-]*\/([\w.-]+)\.(?:md|py|html)((?:#[\w-]*)?["'])/g, "$1$2$3").replace('document.title = tr("title");', "").replace('<main id="main"', "<main").replace('<div id="main" class="sheet"', '<div class="sheet"');
    const plain = (t) => t.replace(/\r\n/g, "\n");
    for (const [path, pairs] of Object.entries(edits)) if (path.endsWith(".js")) assert.equal(plain(built(path)), plain(pairs.reduce((t, [from, to]) => t.replace(from, () => to), source(path))), path);
    for (const name of ["energy-calculator", "firmware-tour", "xyz-live", "diagnosis-demo"]) {
        let old = source(`tools/${name}.html`);
        const now = built(`tools/${name}.html`);
        for (const [from, to] of edits[`tools/${name}.html`]) {
            assert.equal(old.split(from).length, 2, `${name}: ${from}`);
            old = old.replace(from, () => to);
        }
        const body = (t) => t.slice(t.indexOf("</style>", t.lastIndexOf("@scope") > 0 ? t.lastIndexOf("@scope") : 0) + 8);
        const [a, b] = [level(body(old)), level(body(now).replace(/^[\s\S]*?<\/script>\s*<script src="[^"]*theme\/site\.js[^"]*" defer blocking="render"><\/script>/, "").replace("<i id=\"drawn\" hidden></i>\n", "").replace(new RegExp(` data-root="[^"]*" data-tool="${name}">\\s*<div class="site-chrome">[\\s\\S]*?</dialog>\\s*</div>`), ">"))];
        const at = [...a].findIndex((c, i) => c !== b[i]);
        assert.ok(at < 0 && a.length === b.length, `${name} differs: ${JSON.stringify(a.slice(at - 60, at + 60))} / ${JSON.stringify(b.slice(at - 60, at + 60))}`);
        assert.ok(now.includes('<header class="bar">') && now.includes(" · Vibration sensor node</title>"), name);
        for (const [, url] of now.matchAll(/(?:src|href)="(\.\.\/theme\/[^"?]+)/g)) assert.ok(existsSync(new URL(url, new URL("tools/", DIST))), url);
    }
});
