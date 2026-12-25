import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";
import api from "../tools/diagnosis-data.js";

function frame() {
    return {
        schema: "bearing/1", cycle_number: 1, config_id: 0xffffffff, speed_rpm: 1500,
        quality: { state: "ok", reason: "", repaired: 0 },
        geometry: { balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 },
        components: {
            BPFO: { order: 3.6, hz: 90, score_db: 23, confidence: 0.8, suspect: true },
            BPFI: { order: 5.4, hz: 135, score_db: 6, confidence: 0, suspect: false },
            BSF: { order: 2.4, hz: 60, score_db: 7, confidence: 0, suspect: false },
            FTF: { order: 0.4, hz: 10, score_db: 4, confidence: 0, suspect: false },
        },
        spectrum: { step: 0.1, envelope_g: [0, 0.01], raw_g: [0, 0.001] },
    };
}

function invalidCycle() {
    const f = frame();
    f.quality = { state: "invalid", reason: "Missing edge train", repaired: 0 };
    f.speed_rpm = f.spectrum = null;
    for (const c of Object.values(f.components)) {
        c.hz = c.score_db = c.confidence = c.suspect = null;
    }
    return f;
}

test("single cycle, pretty-printed array and CRLF serial replay preserve all quality states", () => {
    const first = frame();
    const repaired = frame();
    repaired.quality = { state: "degraded", reason: "", repaired: 1 };
    repaired.load_zone_deg = [0, 120];
    const frames = [first, repaired, invalidCycle()];
    assert.deepEqual(api.parse(JSON.stringify(first, null, 2)), [first]);
    assert.deepEqual(api.parse(JSON.stringify(frames, null, 2)), frames);
    const lines = frames.map(f => JSON.stringify(f)).join("\r\n");
    assert.deepEqual(api.parse("\uFEFF" + lines + "\r\n"), frames);
});

test("classic browser script has no module dependencies", () => {
    const context = {};
    runInNewContext(readFileSync(new URL("../tools/diagnosis-data.js", import.meta.url), "utf8"), context);
    const data = context.DiagnosisData.parse(JSON.stringify(frame()));
    assert.equal(data[0].components.BPFO.hz, 90);
});

test("empty, malformed and partially corrupt replays fail as a whole", () => {
    const one = JSON.stringify(frame());
    for (const bad of [null, "", "  ", "null", "[]", "{}", "[[]]", "true", one + "\n{",
                      one + "\n[]", one + "\nnull", one.replace("1500", "1e999")]) {
        assert.throws(() => api.parse(bad));
    }
});

test("bad metadata, units, geometry, spectra and component data never reach the display", () => {
    for (const change of [
        f => f.schema = "bearing/2", f => f.config_id = -1, f => f.cycle_number = 2 ** 32,
        f => f.speed_rpm = "1500", f => f.speed_rpm = 0, f => f.quality.state = "lost",
        f => delete f.quality.reason, f => f.quality.repaired = -1,
        f => f.geometry.balls = 2.5, f => f.geometry.angle_deg = 90,
        f => f.geometry.ball_mm = 20, f => f.geometry.pitch_mm = null,
        f => f.load_zone_deg = [60, 60], f => f.load_zone_deg = [0, 360],
        f => f.spectrum.step = 0, f => f.spectrum.raw_g.pop(), f => f.spectrum.raw_g[0] = -1,
        f => f.spectrum.envelope_g[1] = "0.1", f => f.spectrum.raw_g = f.spectrum.envelope_g = [],
        f => delete f.components.BSF, f => f.components.FTF.confidence = 1.1,
        f => f.components.BPFO.hz = 60, f => f.components.BPFI.order = 0,
        f => f.components.BPFO.suspect = 1, f => f.components.BSF.score_db = null,
    ]) {
        const bad = frame();
        change(bad);
        assert.throws(() => api.parse(JSON.stringify([frame(), bad])), /2/, String(change));
    }
});

test("invalid quality requires a reason and explicit nulls, never stale signals", () => {
    for (const change of [
        f => f.quality.reason = " ", f => f.speed_rpm = 1200, f => f.spectrum = frame().spectrum,
        f => f.components.BPFO.suspect = false, f => delete f.components.BPFI.confidence,
    ]) {
        const bad = invalidCycle();
        change(bad);
        assert.throws(() => api.parse(JSON.stringify(bad)), undefined, String(change));
    }
});

const EXAMPLES = ["healthy", "BPFO", "BPFI", "BSF", "FTF", "degraded", "load_zone", "invalid"];
const example = (name) => readFileSync(new URL(`../tools/diagnosis-examples/${name}.json`, import.meta.url), "utf8");

test("more malformed input is rejected with the record or line that broke it", () => {
    const one = JSON.stringify(frame());
    for (const [bad, where] of [
        [one + "\nnot json", /Line 2/], [one + "\r\n" + one + "\r\n{\"schema\":", /Line 3/],
        ["[" + one + ",1]", /Record 2/], ["[" + one + ",{}]", /Record 2/],
    ]) {
        assert.throws(() => api.parse(bad), where);
    }
    for (const change of [
        f => f.components.XYZ = f.components.BPFO, f => f.components.BPFO = null,
        f => f.quality.repaired = 2, f => { f.quality.state = "degraded"; f.quality.repaired = 0; },
        f => f.components.BPFO.order = 3.7, f => f.components.BPFO.hz = 90.1,
        f => f.spectrum = null, f => f.spectrum.envelope_g[0] = null, f => f.speed_rpm = null,
        f => f.components.BPFI.confidence = null, f => f.schema = undefined, f => f.geometry.balls = 1,
    ]) {
        const bad = frame();
        change(bad);
        assert.throws(() => api.parse(JSON.stringify(bad)), undefined, String(change));
    }
});

test("hz tolerates rounding of the transmitted values", () => {
    const f = frame();
    f.speed_rpm = 1499.97;
    for (const c of Object.values(f.components)) c.hz = Math.round(c.order * f.speed_rpm / 60 * 100) / 100;
    assert.equal(api.parse(JSON.stringify(f)).length, 1);
});

test("load zone is optional and must be a range in housing degrees", () => {
    for (const zone of [[0, 359.5], [350, 10], [300, 60], [20, 10], [0, 0.5], [135.5, 224.5]]) {
        const f = frame();
        f.load_zone_deg = zone;
        assert.deepEqual(api.parse(JSON.stringify(f))[0].load_zone_deg, zone);
        const inv = invalidCycle();
        inv.load_zone_deg = zone;
        assert.deepEqual(api.parse(JSON.stringify(inv))[0].load_zone_deg, zone, "invalid cycles keep the configured zone");
    }
    for (const zone of [null, [], [10], [0, 10, 20], [-1, 10], [10, 10], [0, 0], [0, 360], [350, 360], [360, 10], [0, 361], ["0", 10], [0, Infinity], {}]) {
        const f = frame();
        f.load_zone_deg = zone;
        assert.throws(() => api.parse(JSON.stringify(f)), /load_zone_deg/, JSON.stringify(zone));
    }
    assert.equal("load_zone_deg" in api.parse(JSON.stringify(frame()))[0], false);
    // start > end wraps through 0°.
    assert.equal(api.loadZoneSpan([300, 60]), 120);
    assert.equal(api.loadZoneSpan([135, 225]), 90);
    assert.equal(api.loadZoneSpan([20, 10]), 350);
    assert.equal(api.loadZoneSpan([0, 0.5]), 0.5);
});

test("the package 1 examples parse and keep every quality state", () => {
    const all = EXAMPLES.map(n => api.parse(example(n))[0]);
    assert.deepEqual(all.map(f => f.quality.state), ["ok", "ok", "ok", "ok", "ok", "degraded", "ok", "invalid"]);
    assert.deepEqual(all.map(f => Object.keys(f.components).filter(k => f.components[k].suspect)),
                     [[], ["BPFO"], ["BPFI"], ["BSF"], ["FTF"], ["BPFO"], ["BPFO"], []]);
    // The load zone example wraps through 0°.
    assert.deepEqual(all[6].load_zone_deg, [300, 60]);
    assert.equal(api.loadZoneSpan(all[6].load_zone_deg), 120);
    // The FTF example: BSF and BPFO lines belong to the cage comb, so they keep a score but no suspect.
    const ftf = all[4].components;
    assert.ok(ftf.BSF.score_db >= 16 && ftf.BSF.confidence === 0 && ftf.BSF.suspect === false);
    // The same examples as a replay array and as serial lines with a degraded cycle in between.
    const degraded = frame();
    degraded.quality = { state: "degraded", reason: "", repaired: 2 };
    const replay = [...all.slice(0, 3), degraded, ...all.slice(3)];
    assert.deepEqual(api.parse(JSON.stringify(replay)).map(f => f.quality.state),
                     ["ok", "ok", "ok", "degraded", "ok", "ok", "degraded", "ok", "invalid"]);
    assert.equal(api.parse(replay.map(f => JSON.stringify(f)).join("\r\n")).length, 9);
});

test("JS scoring reproduces all examples exactly", () => {
    for (const name of EXAMPLES.filter(n => n !== "invalid")) {
        const f = JSON.parse(example(name));
        const orders = Object.fromEntries(api.COMPONENTS.map(k => [k, f.components[k].order]));
        assert.deepEqual(api.orders(f.geometry), orders, `${name}: orders from geometry`);
        const scores = api.scoreComponents(f.spectrum.envelope_g, f.spectrum.step, orders, f.quality.repaired);
        for (const key of api.COMPONENTS) {
            const c = f.components[key], s = scores[key];
            // Same tolerance as package 1's test_contract.py.
            assert.ok(Math.abs(s.score_db - c.score_db) <= 0.001, `${name} ${key} ${s.score_db} vs ${c.score_db}`);
            assert.ok(Math.abs(s.confidence - c.confidence) <= 0.001, `${name} ${key} ${s.confidence} vs ${c.confidence}`);
            assert.equal(s.suspect, c.suspect, `${name} ${key}`);
        }
    }
    // Which rule owns what: the cage comb takes the outer-race and ball lines in the FTF example.
    const f = JSON.parse(example("FTF"));
    const owners = api.scoreComponents(f.spectrum.envelope_g, f.spectrum.step, api.orders(f.geometry), 0);
    assert.equal(owners.FTF.owner, null);
    assert.equal(owners.BSF.owner, "FTF");
});

test("an owner chain gives the score to its top, members keep their raw score", () => {
    // As test_contract.py: BPFO -> FTF -> BSF.
    const got = api.resolveScores({ BPFO: 30, BPFI: 12, BSF: 20, FTF: 18 }, { BPFO: "FTF", FTF: "BSF" }, 0);
    assert.deepEqual(got.BSF, { score_db: 30, confidence: 1, suspect: true, owner: null });
    assert.deepEqual(got.FTF, { score_db: 18, confidence: 0, suspect: false, owner: "BSF" });
    assert.deepEqual(got.BPFO, { score_db: 30, confidence: 0, suspect: false, owner: "FTF" });
    assert.deepEqual(got.BPFI, { score_db: 12, confidence: 0.125, suspect: false, owner: null });
    // Independent of the order in which the owner table was filled, and degraded cycles scale by 0.75.
    const other = api.resolveScores({ BPFO: 30, BPFI: 12, BSF: 20, FTF: 18 }, { FTF: "BSF", BPFO: "FTF" }, 1);
    assert.equal(other.BSF.score_db, 30);
    assert.equal(other.BSF.confidence, 0.75);
});

test("BSF scores the larger of its 1x and 2x lines but reports the 1x order", () => {
    const f = JSON.parse(example("healthy"));
    const ord = api.orders(f.geometry), env = f.spectrum.envelope_g.slice(), rev = Math.round(1 / f.spectrum.step);
    const bin = Math.round(2 * ord.BSF * rev);
    env[bin] = 50 * env[bin] + 1e-3;
    const s = api.scoreComponents(env, f.spectrum.step, ord, 0);
    assert.ok(s.BSF.score_db >= 16 && s.BSF.suspect, JSON.stringify(s.BSF));
    assert.ok(s.BPFO.score_db < 16 && s.BPFI.score_db < 16);
});

test("serial line reader joins split chunks, skips bad lines and keeps streaming", () => {
    const reader = new api.LineReader();
    const good = JSON.stringify(frame());
    const bad = frame();
    bad.speed_rpm = -1;
    const stream = "I (123) boot: log text\r\n" + good + "\r\n" + JSON.stringify(bad) + "\r\n{broken\r\n\r\n" + good + "\r\n";
    const frames = [], errors = [];
    for (let i = 0; i < stream.length; i += 7) {
        const r = reader.push(stream.slice(i, i + 7));
        frames.push(...r.frames);
        errors.push(...r.errors);
    }
    assert.equal(frames.length, 2);
    assert.equal(errors.length, 3);
    assert.match(errors[1], /Line 3: speed_rpm/);
    assert.deepEqual([reader.good, reader.bad, reader.foreign], [2, 2, 1]);
    const small = new api.LineReader(64);
    assert.equal(small.push("x".repeat(100)).errors.length, 1);
    assert.equal(small.push("\n" + good + "\n").frames.length, 1);
});

test("demo generator plays a growing outer-race defect that passes the parser", () => {
    const series = api.demoSeries(24);
    assert.equal(api.parse(JSON.stringify(series)).length, 24);
    assert.equal(api.parse(series.map(f => JSON.stringify(f)).join("\n")).length, 24);
    const states = series.map(f => f.quality.state);
    assert.equal(states.filter(s => s === "invalid").length, 1);
    assert.equal(states.filter(s => s === "degraded").length, 1);
    const valid = series.filter(f => f.quality.state !== "invalid");
    assert.ok(valid.every(f => !f.components.BPFI.suspect && !f.components.BSF.suspect && !f.components.FTF.suspect));
    assert.equal(valid[0].components.BPFO.suspect, false, "starts without a suspect");
    assert.equal(valid.at(-1).components.BPFO.suspect, true, "ends with an outer-race suspect");
    assert.ok(valid.at(-1).components.BPFO.confidence > valid[0].components.BPFO.confidence);
    const firstSuspect = valid.findIndex(f => f.components.BPFO.suspect);
    assert.ok(firstSuspect > 3 && valid.slice(firstSuspect).every(f => f.components.BPFO.suspect), "grows monotonically past the threshold");
    assert.ok(series.every(f => f.config_id === 0 && f.load_zone_deg[0] === 135));
    assert.equal("load_zone_deg" in api.demoCycle(1, 24, { loadZone: null }), false);
    // The scores are the reference rule applied to the generated spectrum.
    const last = series.at(-1);
    const orders = api.orders(last.geometry);
    const s = api.scoreComponents(last.spectrum.envelope_g, last.spectrum.step, orders, 0);
    assert.deepEqual(Object.fromEntries(api.COMPONENTS.map(k => [k, last.components[k].score_db])),
                     Object.fromEntries(api.COMPONENTS.map(k => [k, s[k].score_db])));
    assert.deepEqual(api.demoSeries(24), series, "deterministic");
});

test("bundled examples match the JSON files and the page stays offline", async () => {
    const { bundleText } = await import("../tools/diagnosis-examples/bundle.mjs");
    const bundled = readFileSync(new URL("../tools/diagnosis-examples.js", import.meta.url), "utf8");
    assert.equal(bundled, bundleText(), "run node tools/diagnosis-examples/bundle.mjs");
    const context = {};
    runInNewContext(bundled, context);
    assert.deepEqual(Array.from(context.DiagnosisExamples, e => e.name), EXAMPLES);
    for (const e of context.DiagnosisExamples) assert.equal(api.parse(e.text).length, 1);
    const page = readFileSync(new URL("../tools/diagnosis-demo.html", import.meta.url), "utf8");
    assert.doesNotMatch(page, /\b(src|href)\s*=\s*["']?(https?:)?\/\//i, "no external scripts, styles or fonts");
    assert.doesNotMatch(page, /@import|url\(\s*["']?https?:/i);
    for (const [, src] of page.matchAll(/<script src="([^"]+)"/g)) {
        assert.ok(readFileSync(new URL(`../tools/${src}`, import.meta.url)), src);
    }
});

test("hz accepts the rounding a node may send at odd speeds, but not a wrong frequency", () => {
    for (const [rpm, decimals] of [[1487.3, 2], [62.37, 3], [3000, 1]]) {
        const f = frame();
        f.speed_rpm = rpm;
        for (const c of Object.values(f.components)) c.hz = Number((c.order * rpm / 60).toFixed(decimals));
        assert.equal(api.parse(JSON.stringify(f)).length, 1, `${rpm} rpm, ${decimals} decimals`);
    }
    const f = frame();
    f.components.FTF.hz = 10.02;    // 0.2 % off at 10 Hz: more than 0.01 Hz and 0.1 %
    assert.throws(() => api.parse(JSON.stringify(f)), /FTF\.hz/);
});

test("geometry warnings equal the Python study, as in tests/bearing_test.cpp", () => {
    const text = readFileSync(new URL("fixtures/bearing/geometry_warnings.csv", import.meta.url), "utf8");
    const rows = text.trim().split(/\r?\n/).slice(1).map(line => line.split(",").map(Number));
    let warned = 0;
    for (const [balls, ball_mm, pitch_mm, angle_deg, count, ...rest] of rows) {
        const got = api.geometryWarnings(api.orders({ balls, ball_mm, pitch_mm, angle_deg }));
        const name = [balls, ball_mm, pitch_mm, angle_deg].join(" x ");
        assert.equal(got.length, count, name);
        got.forEach((w, i) => {
            const [kind, component, doubled, order, near] = rest.slice(5 * i, 5 * i + 5);
            assert.equal(w.kind, ["whole", "races"][kind], name);
            assert.equal(w.component, doubled ? "2xBSF" : api.COMPONENTS[component], name);
            assert.ok(Math.abs(w.order - order) < 3e-6 && Math.abs(w.near - near) < 3e-6, name);
        });
        warned += count > 0;
    }
    assert.ok(rows.length >= 300 && warned >= 50 && rows.length - warned >= 50);
});

test("demo generator accepts another geometry and names a reason the reference emits", () => {
    const geometry = { balls: 13, ball_mm: 12.7, pitch_mm: 65, angle_deg: 25 };
    const series = api.demoSeries(12, { geometry });
    assert.equal(api.parse(JSON.stringify(series)).length, 12);
    assert.ok(series.every(f => f.geometry.balls === 13 && f.components.BPFO.order === api.orders(geometry).BPFO));
    const invalid = series.find(f => f.quality.state === "invalid");
    assert.equal(invalid.quality.reason, "Speed range too wide for angular filter");
});

test("the next step is short and honest for every state", () => {
    const all = EXAMPLES.map(n => api.parse(example(n))[0]);
    const texts = all.map(f => api.nextStep(f));
    for (const t of texts) {
        assert.ok(t.length > 20 && t.length < 160, t);
        assert.doesNotMatch(t, /healthy|located|position|at \d+°/i, t);
    }
    assert.match(api.nextStep(all[EXAMPLES.indexOf("invalid")]), /no result/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("healthy")]), /proves nothing/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("BPFO")]), /outer race stays suspect/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("BSF")]), /rolling elements stay suspect/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("degraded")]), /without repaired gaps/);
    assert.equal(api.nextStep(null), "");
});

test("the outer-race label avoids the load zone where it can", () => {
    assert.equal(api.outerRaceAnchorDeg(undefined), 0, "no zone");
    assert.equal(api.outerRaceAnchorDeg([135, 225]), 0, "zone below the shaft");
    assert.equal(api.outerRaceAnchorDeg([300, 60]), 90, "zone through 0°: use the other cut face");
    assert.equal(api.outerRaceAnchorDeg([0, 45]), 90, "boundary at 0° counts as inside");
    assert.equal(api.outerRaceAnchorDeg([300, 120]), 0, "both cut faces in the zone: keep 0°");
    assert.equal(api.outerRaceAnchorDeg([60, 120]), 0, "only 90° in the zone");
    assert.ok(api.angleInZone(350, [300, 60]) && api.angleInZone(60, [300, 60]) && !api.angleInZone(61, [300, 60]));
});

test("bearing setup derives plausible proportions and marks the type from the contact angle", () => {
    // 6205: 9 balls of 7.94 mm on a 38.5 mm pitch circle, d 25, D 52, B 15.
    const s = api.bearingSetup({ balls: 9, ball_mm: 7.94, pitch_mm: 38.5, angle_deg: 0 });
    assert.equal(s.type, "deep-groove");
    assert.ok(Math.abs(s.d - 25) < 1.5 && Math.abs(s.D - 52) < 1.5 && Math.abs(s.B - 15) < 1.5, JSON.stringify(s));
    assert.equal(s.shaft.d, s.d, "shaft fits the bore");
    assert.equal(api.bearingSetup({ balls: 13, ball_mm: 12.7, pitch_mm: 65, angle_deg: 25 }).type, "angular-contact");
    assert.equal(api.bearingSetup({ balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 4.9 }).type, "deep-groove");
});

test("bearing setup stays ordered for any geometry the parser accepts", () => {
    const random = (() => { let s = 7; return () => (s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 4294967296; })();
    const cases = [{ balls: 2, ball_mm: 39.9, pitch_mm: 40, angle_deg: 0 }, { balls: 64, ball_mm: 0.9, pitch_mm: 20, angle_deg: 89 },
                   { balls: 20, ball_mm: 30, pitch_mm: 300, angle_deg: 40 }, { balls: 7, ball_mm: 2, pitch_mm: 10, angle_deg: 0 }];
    for (let i = 0; i < 200; i++) {
        const balls = 2 + Math.floor(random() * 63), pitch = 5 + random() * 500;
        cases.push({ balls, pitch_mm: pitch, ball_mm: pitch * Math.sin(Math.PI / balls) * (0.2 + 0.8 * random()), angle_deg: random() * 89 });
    }
    for (const g of cases) {
        const f = frame();
        f.geometry = g;
        const o = api.orders(g);
        for (const k of api.COMPONENTS) { f.components[k].order = o[k]; f.components[k].hz = o[k] * f.speed_rpm / 60; }
        assert.equal(api.parse(JSON.stringify(f)).length, 1, JSON.stringify(g));
        const s = api.bearingSetup(g);
        const label = JSON.stringify(g);
        assert.ok(s.d > 0 && s.d < 2 * s.raceIn && 2 * s.raceIn < 2 * s.raceOut && 2 * s.raceOut < s.D, label);
        assert.ok(s.B > g.ball_mm && s.D < 2 * s.housing.Rh && s.housing.hw > s.B, label);
        assert.ok(s.housing.centre > s.housing.foot && s.housing.length > 2 * s.housing.Rh, label);
        assert.ok(s.shaft.front > s.housing.hw / 2 && s.shaft.back > s.housing.hw / 2, label);
        assert.ok(Object.values(s).every(v => typeof v !== "number" || Number.isFinite(v)), label);
    }
    assert.equal(api.bearingSetup(cases[0]).clamped, true, "two large balls clamp the inner ring wall");
});

test("the German next step uses the right terms and stays as honest as the English one", () => {
    const all = EXAMPLES.map(n => api.parse(example(n))[0]);
    for (const f of all) {
        const t = api.nextStep(f, "de");
        assert.ok(t.length > 20 && t.length < 190, t);
        assert.doesNotMatch(t, /gesund|Position|Stelle|bei \d+°/i, t);
        assert.notEqual(t, api.nextStep(f), "German differs from English");
    }
    assert.match(api.nextStep(all[EXAMPLES.indexOf("invalid")], "de"), /kein Ergebnis/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("healthy")], "de"), /beweist nichts/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("BPFO")], "de"), /der Außenring in den nächsten Zyklen verdächtig bleibt/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("BPFI")], "de"), /der Innenring/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("BSF")], "de"), /die Wälzkörper in den nächsten Zyklen verdächtig bleiben/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("FTF")], "de"), /der Käfig/);
    assert.match(api.nextStep(all[EXAMPLES.indexOf("degraded")], "de"), /ohne reparierte Lücken/);
    assert.equal(api.nextStep(null, "de"), "");
    // An unknown language falls back to English.
    assert.equal(api.nextStep(all[1], "fr"), api.nextStep(all[1]));
});

test("the guided tour goes healthy, growing outer-race fault, verdict", () => {
    const tour = api.storySeries();
    const { frames, steps } = tour;
    assert.equal(frames.length, 24);
    assert.deepEqual(steps.map(s => s.key), ["healthy", "growth", "verdict"]);
    for (const s of steps) assert.ok(s.from >= 0 && s.from <= s.to && s.to < frames.length, s.key);
    const sus = (i, k = "BPFO") => frames[i].components[k].suspect;
    // Step 1: a quiet cycle. Step 2 starts below the threshold and ends with the outer race suspect.
    assert.equal(api.COMPONENTS.some(k => sus(steps[0].to, k)), false);
    assert.equal(sus(steps[1].from), false);
    assert.equal(sus(steps[1].to), true);
    assert.ok(tour.firstSuspect > steps[1].from && tour.firstSuspect <= steps[1].to);
    // Step 3 stays on the outer race, with confidence not falling below the end of step 2.
    for (let i = steps[2].from; i <= steps[2].to; i++) assert.equal(sus(i), true, `cycle ${i + 1}`);
    assert.ok(frames.at(-1).components.BPFO.confidence >= frames[steps[1].to].components.BPFO.confidence);
    // Clean data: no invalid or degraded cycle, no load zone, demo config, only the outer race suspect.
    for (const f of frames) {
        assert.equal(f.quality.state, "ok");
        assert.equal(f.load_zone_deg, undefined);
        assert.equal(f.config_id, 0);
        for (const k of ["BPFI", "BSF", "FTF"]) assert.equal(f.components[k].suspect, false, k);
    }
    // The page draws the tour's spectra on one fixed scale.
    const peak = Math.max(...frames.flatMap(f => f.spectrum.envelope_g.slice(1)));
    assert.equal(tour.envelopeMax, peak);
    assert.ok(peak > 0);
    // Deterministic and valid bearing/1.
    assert.deepEqual(api.storySeries(), tour);
    assert.equal(api.parse(JSON.stringify(frames)).length, frames.length);
});

test("the page offers both languages and the embed mode", () => {
    const html = readFileSync(new URL("../tools/diagnosis-demo.html", import.meta.url), "utf8");
    for (const s of ['data-lang="de"', 'data-lang="en"', 'data-mode="story"', 'data-mode="expert"', 'params.get("embed")', 'params.get("lang")', "storySeries", "prefers-reduced-motion"]) {
        assert.ok(html.includes(s), s);
    }
    assert.doesNotMatch(html, /\r\n/, "LF line endings");
});

test("JS scoring follows the package R rules on other geometries", () => {
    // Written by `python study.py --only rule_cases` in tools/research/order_analysis.
    const cases = JSON.parse(readFileSync(new URL("../tools/research/order_analysis/rule_cases.json", import.meta.url), "utf8"));
    assert.equal(cases.length, 5);
    const seen = new Set();
    for (const c of cases) {
        const scores = api.scoreComponents(c.envelope_g, c.step, api.orders(c.geometry), 0);
        for (const key of api.COMPONENTS) {
            const want = c.components[key], got = scores[key];
            assert.ok(Math.abs(got.score_db - want.score_db) <= 0.001, `${c.name} ${key} ${got.score_db} vs ${want.score_db}`);
            assert.ok(Math.abs(got.confidence - want.confidence) <= 0.001, `${c.name} ${key}`);
            assert.equal(got.suspect, want.suspect, `${c.name} ${key}`);
            assert.equal(got.owner, c.owners[key] || null, `${c.name} ${key} owner`);
            if (got.owner) seen.add(`${key}->${got.owner}`);
        }
    }
    // Each new rule must decide somewhere: the outer race as a sideband head, the shaft comb,
    // and harmonic carriers of the rolling element.
    for (const pair of ["BPFI->BPFO", "BPFI->shaft", "BPFI->BSF"]) assert.ok(seen.has(pair), pair);
});

test("the modulation rule uses only the 1x and 2x ball carriers, as test_contract.py", () => {
    // Cage sidebands only around three times the spin order: the cage stays a suspect.
    const rev = 20, env = new Array(12 * rev + 1).fill(1e-3);
    for (const [o, a] of [[0.4, 0.05], [2.4, 0.01], [7.2, 0.01], [6.8, 0.004], [7.6, 0.004]]) env[Math.round(o * rev)] = a;
    const s = api.scoreComponents(env, 1 / rev, api.orders({ balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 }), 0);
    assert.equal(s.FTF.owner, null);
    assert.equal(s.FTF.suspect, true);
});
