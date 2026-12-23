// Checks that the battery runtime calculator (tools/energy-calculator.html) computes exactly what
// tools/research/interval_energy/budget.py computes.
//
//   node --test tests/test_energy_calculator.mjs
//
// The model block of the page runs in a VM context. Reference values come from budget.py itself:
// the test starts Python (PYTHON, else "python" on the PATH; budget.py needs only the standard
// library) and compares every case to a relative tolerance of 1e-6. scenarios.csv is checked
// row by row to its printed rounding.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const PAGE = new URL("../tools/energy-calculator.html", import.meta.url);
const MODEL_DIR = fileURLToPath(new URL("../tools/research/interval_energy/", import.meta.url));
const CSV = new URL("../tools/research/interval_energy/scenarios.csv", import.meta.url);
const REL = 1e-6;

function loadModel() {
    const html = readFileSync(PAGE, "utf8");
    const block = html.match(/<script id="energy-model">([\s\S]*?)<\/script>/);
    assert.ok(block, "model block <script id=\"energy-model\"> not found");
    const context = {};
    runInNewContext(block[1], context);
    return context.EnergyModel;
}
const M = loadModel();

let worst = 0, compared = 0;   // largest relative difference seen, for the report
function close(actual, expected, what) {
    const tol = REL * Math.max(Math.abs(expected), 1e-12);
    if (expected !== 0) worst = Math.max(worst, Math.abs(actual - expected) / Math.abs(expected));
    compared++;
    assert.ok(Math.abs(actual - expected) <= tol,
        `${what}: JS ${actual} vs budget.py ${expected} (rel. ${Math.abs(actual - expected) / Math.abs(expected)})`);
}

// Cases: the scenarios.csv grid (with the radio split and batched modes), the levers, the
// self-discharge table, the cold case and edge inputs. Each is a set of Scenario keyword
// arguments, sent to Python as JSON.
function cases(py) {
    const out = [];
    for (const [name, radio] of Object.entries({ ...py.RADIOS, ...py.RADIO_SPLIT })) {
        for (const [fw, extra] of [["baseline", {}], ["tuned", py.TUNED]]) {
            for (const measure of [2, 5, py.CONSTANTS.CYCLE_WINDOW_S, 30]) {
                for (const interval of py.INTERVALS) {
                    out.push({ label: `${name} ${fw} ${measure} s ${interval} s`, kw: { interval_s: interval, measure_s: measure, ...radio, ...extra } });
                }
            }
        }
    }
    for (const interval of [600, 3600]) {
        for (const [label, without, with_] of py.LEVERS) {
            out.push({ label: `lever without: ${label} @${interval}`, kw: { interval_s: interval, ...without } });
            out.push({ label: `lever with: ${label} @${interval}`, kw: { interval_s: interval, ...with_ } });
        }
        for (const extra of [{}, { radio: "lora", ...py.TUNED }]) {
            for (const sd of [{ self_discharge_pct_month: 0 }, { self_discharge_pct_month: 1 }, { self_discharge_pct_month: 3 }, { self_discharge: "linear" }, { usable: 0.6 }]) {
                out.push({ label: `self-discharge/cold ${JSON.stringify(sd)} @${interval}`, kw: { interval_s: interval, ...extra, ...sd } });
            }
        }
    }
    const edge = [
        { radio: "none", sleep: "light" }, { clips_per_day: 4 }, { radio: "lora", clips_per_day: 2, lora_sf: 11 },
        { radio: "lora", clips_per_day: 1, clip_bytes: 1600000, interval_s: 3600, esp_sleeps_on_air: true },
        { radio: "none", clips_per_day: 3 }, { encoder_w: 0.25, encoder_eff: 0.7 }, { record_mhz: 160, compute_mhz: 80 },
        { record_light_sleep: true, record_awake: 0.3, record_mhz: 160 }, { compute_factor: 2.64, compute_speedup: 2, compute_bound: 0.4 },
        { compute_cores: 2 }, { compute_cores: 2, compute_mhz: 80, compute_factor: 1.5615 }, { compute_cores: 2, compute_mhz: 160 }, { compute_cores: 3 },
        { radio: "lora", lora_sf: 9, lora_payload: 222, lora_dbm: 14, lora_rx_s: 0.3, lora_wait_s: 1, send_every: 3 },
        { radio: "lora", lora_sf: 12, lora_payload: 1 }, { radio: "lora", lora_sf: 10, lora_payload: 17 },
        { wifi_connect_s: 1, wifi_wait_s: 12, wifi_wait_ps: true, wifi_send_s: 0.5, send_every: 6 },
        { sensor_gated: true, led_in_sleep: true, sleep: "light", interval_s: 86400 },
        { interval_s: 60, measure_s: 1 }, { interval_s: 17, measure_s: 0.5, radio: "none" },
        { boot_s: 0, save_s: 0, measure_s: 0, radio: "none" }, { usable: 1, self_discharge_pct_month: 10, interval_s: 7200 },
        { self_discharge: "linear", self_discharge_pct_month: 0.5, interval_s: 43200 },
        { interval_s: 10 }, { send_every: 0 },
        // Radio split: LoRa every cycle, Wi-Fi on demand.
        { radio: "lora_wifi", wifi_raw_per_day: 0, wifi_suspicion_per_day: 0 },
        { radio: "lora_wifi", wifi_raw_per_day: 4, wifi_suspicion_per_day: 0.5, wifi_config_per_day: 1 / 7, interval_s: 3600 },
        { radio: "lora_wifi", wifi_raw_bytes: 8000, wifi_wait_s: 32, wifi_wait_ps: true, lora_sf: 12, esp_sleeps_on_air: true },
        { radio: "lora_wifi", send_every: 6, alarms_per_day: 2, clips_per_day: 1, interval_s: 1800 },
        { radio: "lora_wifi", wifi_raw_per_day: 0, wifi_suspicion_per_day: 0, wifi_config_per_day: 1, wifi_connect_s: 1 },
        { radio: "lora_wifi", wifi_raw_per_day: 24, wifi_raw_bytes: 16000000, interval_s: 86400 },
        // Batched sending with alarms sent at once.
        { send_every: 12, alarms_per_day: 0.1 }, { send_every: 6, alarms_per_day: 24, interval_s: 3600 },
        { send_every: 1, alarms_per_day: 5 }, { radio: "lora", send_every: 4, alarms_per_day: 1 },
        { radio: "none", send_every: 3, alarms_per_day: 1 },
        { radio: "lora_wifi", wifi_raw_per_day: -1 }, { alarms_per_day: -0.1 },
    ];
    edge.forEach((kw, k) => out.push({ label: `edge ${k} ${JSON.stringify(kw)}`, kw }));
    return out;
}

// Python side: dumps budget.py's presets and constants, then evaluates the cases.
const PY = String.raw`
import json, sys
import budget as b
from dataclasses import fields
req = json.load(sys.stdin)
info = {
    "RADIOS": b.RADIOS, "RADIO_SPLIT": b.RADIO_SPLIT, "TUNED": b.TUNED, "INTERVALS": list(b.INTERVALS), "BATTERIES": list(b.BATTERIES),
    "LEVERS": [[l, w, x] for l, w, x in b.LEVERS],
    "DEFAULTS": {f.name: getattr(b.Scenario(), f.name) for f in fields(b.Scenario)},
    "CONSTANTS": {k: getattr(b, k) for k in req["constants"]},
    "airtime": [[pl, sf, b.lora_airtime_s(pl, sf)] for pl in (1, 17, 50, 222) for sf in range(7, 13)],
    "factor": [[n, k, b.order_compute_factor(n, k)] for n in range(4) for k in (1, 3)],
}
res = []
for kw in req.get("cases", []):
    s = b.Scenario(**kw)
    try:
        p = b.cycle(s)
    except ValueError as e:
        res.append({"error": str(e)}); continue
    res.append({
        "phases": [[k, t, i] for k, (t, i) in p.items()],
        "cycle_mah": b.cycle_mah(p), "mean_ma": b.mean_ma(p), "compute_s": b.compute_s(s),
        "clip_mah": b.clip_mah(s),
        "days": {str(c): b.runtime_days(s, c) for c in b.BATTERIES},
        "self_discharge_ma": b.self_discharge_ma(s, 7000), "mah_per_year": b.mah_per_year(s, 7000),
    })
info["results"] = res
sys.stdout.write(json.dumps(info))
`;

function python(request) {
    const exe = process.env.PYTHON || "python";
    const run = spawnSync(exe, ["-B", "-c", PY], { cwd: MODEL_DIR, input: JSON.stringify(request), encoding: "utf8", maxBuffer: 64 << 20 });
    assert.ok(!run.error, `cannot start ${exe} (set PYTHON to a Python 3 interpreter): ${run.error}`);
    assert.equal(run.status, 0, `budget.py reference failed:\n${run.stderr}`);
    return JSON.parse(run.stdout);
}

const constants = Object.keys(M.CONSTANTS);
const meta = python({ constants });
const CASES = cases(meta);
const ref = python({ constants, cases: CASES.map((c) => c.kw) });

test("constants, defaults and named scenarios equal budget.py's", () => {
    const norm = (o) => JSON.parse(JSON.stringify(o));   // dict keys become strings, like JSON
    assert.deepEqual(norm(M.CONSTANTS), norm(meta.CONSTANTS));
    assert.deepEqual({ ...M.DEFAULTS }, meta.DEFAULTS);
    assert.deepEqual(norm(M.RADIOS), meta.RADIOS);
    assert.deepEqual(norm(M.RADIO_SPLIT), meta.RADIO_SPLIT);
    assert.deepEqual(norm(M.TUNED), meta.TUNED);
    assert.deepEqual([...M.INTERVALS], meta.INTERVALS);
    assert.deepEqual([...M.BATTERIES], meta.BATTERIES);
});

test("LoRa time on air and the order-analysis compute factor match", () => {
    for (const [pl, sf, t] of meta.airtime) close(M.loraAirtimeS(pl, sf), t, `airtime ${pl} B SF${sf}`);
    for (const [n, k, f] of meta.factor) close(M.orderComputeFactor(n, k), f, `factor ${n} axes, features of ${k}`);
    // Without a second argument the features of all three axes are computed.
    for (const [n, , f] of meta.factor.filter((x) => x[1] === 3)) close(M.orderComputeFactor(n), f, `factor ${n} axes`);
});

test(`every phase, charge, current and runtime matches budget.py (${CASES.length} cases, rel. ${REL})`, () => {
    let scenarios = 0, errors = 0;
    CASES.forEach((c, k) => {
        const r = ref.results[k];
        const s = M.scenario(c.kw);
        if (r.error) {
            assert.throws(() => M.cycle(s), new RegExp(r.error), c.label);
            errors++;
            return;
        }
        const p = M.cycle(s);
        assert.deepEqual(Array.from(p, (x) => x[0]), r.phases.map((x) => x[0]), `${c.label}: phase names`);
        p.forEach(([name, t, i], j) => {
            close(t, r.phases[j][1], `${c.label}: ${name} time`);
            if (r.phases[j][2] !== 0 || i !== 0) close(i, r.phases[j][2], `${c.label}: ${name} current`);
        });
        close(M.cycleMah(p), r.cycle_mah, `${c.label}: cycle mAh`);
        close(M.meanMa(p), r.mean_ma, `${c.label}: mean mA`);
        close(M.computeS(s), r.compute_s, `${c.label}: compute s`);
        if (r.clip_mah) close(M.clipMah(s), r.clip_mah, `${c.label}: clip mAh`);
        else assert.equal(M.clipMah(s), 0, `${c.label}: clip mAh`);
        for (const [mah, days] of Object.entries(r.days)) close(M.runtimeDays(s, +mah), days, `${c.label}: days at ${mah} mAh`);
        close(M.selfDischargeMa(s, 7000), r.self_discharge_ma, `${c.label}: self-discharge mA`);
        close(M.mahPerYear(s, 7000), r.mah_per_year, `${c.label}: mAh per year`);
        scenarios++;
    });
    assert.ok(scenarios >= 168 + 88 + 15, `only ${scenarios} cases compared`);
    assert.ok(errors >= 1, "the too-short interval case must be rejected");
});

test("every row of scenarios.csv is reproduced to its printed rounding", () => {
    const lines = readFileSync(CSV, "utf8").trim().split(/\r?\n/);
    const radios = { ...M.RADIOS, ...M.RADIO_SPLIT };
    assert.equal(lines.length, 1 + Object.keys(radios).length * 2 * 4 * 3);
    const header = lines[0].split(",");
    assert.deepEqual(header, ["radio", "interval_s", "measure_s", "firmware", "cycle_mAh", "mean_mA", "days_2600", "days_3500", "days_7000"]);
    for (const line of lines.slice(1)) {
        // Names with a comma are quoted by Python's csv module, the others are not.
        const m = line.match(/^(?:"([^"]+)"|([^,"]+)),(.*)$/);
        const name = m[1] ?? m[2];
        assert.ok(name in radios, `${line}: unknown radio`);
        const [interval, measure, fw, cyc, mean, ...days] = m[3].split(",");
        const s = M.scenario({ interval_s: +interval, measure_s: +measure, ...radios[name], ...(fw === "tuned" ? M.TUNED : {}) });
        const p = M.cycle(s);
        // Python's round() to 4 and 1 decimals; allow half a unit of the last digit plus float noise.
        assert.ok(Math.abs(M.cycleMah(p) - +cyc) <= 0.5e-4 + 1e-12, `${line}: cycle mAh ${M.cycleMah(p)}`);
        assert.ok(Math.abs(M.meanMa(p) - +mean) <= 0.5e-4 + 1e-12, `${line}: mean mA ${M.meanMa(p)}`);
        M.BATTERIES.forEach((c, k) => {
            assert.ok(Math.abs(M.runtimeDays(s, c) - +days[k]) <= 0.05 + 1e-9, `${line}: days ${c} ${M.runtimeDays(s, c)}`);
        });
    }
});

test("the two documented presets: baseline Wi-Fi and tuned LoRa SF7 at 10 min on 7 Ah", () => {
    const base = M.scenario({ interval_s: 600, ...M.RADIOS["Wi-Fi, 3 s connect"] });
    const tuned = M.scenario({ interval_s: 600, ...M.RADIOS["LoRa SF7, +22 dBm"], ...M.TUNED });
    assert.equal(Math.round(M.runtimeDays(base, 7000)), 125);
    assert.equal(Math.round(M.runtimeDays(tuned, 7000)), 374);
    // Cold case of the budget page: 89 instead of 125 days, 993 instead of 1,270 at 1 h tuned LoRa.
    assert.equal(Math.round(M.runtimeDays({ ...base, usable: 0.6 }, 7000)), 89);
    assert.equal(Math.round(M.runtimeDays({ ...tuned, interval_s: 3600, usable: 0.6 }, 7000)), 993);
});

test("radio split and batched sending: documented values and limiting cases", () => {
    const at = (radio, kw = {}) => M.runtimeDays(M.scenario({ interval_s: 600, ...radio, ...M.TUNED, ...kw }), 7000);
    // Radio split table of the budget page, tuned firmware, 10 min, 7 Ah.
    assert.equal(Math.round(at(M.RADIO_SPLIT["LoRa SF7 + Wi-Fi on demand"])), 364);
    assert.equal(Math.round(at(M.RADIO_SPLIT["Wi-Fi, batched every 6th"])), 342);
    assert.equal(Math.round(at(M.RADIO_SPLIT["Wi-Fi, batched every 12th"])), 365);
    // Without Wi-Fi sessions the split is LoRa only; alarms cost nothing without batching.
    const lora = at(M.RADIOS["LoRa SF7, +22 dBm"]);
    assert.ok(Math.abs(at({ radio: "lora_wifi", wifi_raw_per_day: 0, wifi_suspicion_per_day: 0 }) - lora) < 1e-9 * lora);
    const wifi = at(M.RADIOS["Wi-Fi, 3 s connect"]);
    assert.ok(Math.abs(at({ radio: "wifi", alarms_per_day: 5 }) - wifi) < 1e-9 * wifi);
    // An alarm every cycle makes batching pointless: back to sending every cycle.
    assert.ok(Math.abs(at({ radio: "wifi", send_every: 6, alarms_per_day: 144 }) - wifi) < 1e-9 * wifi);
    // The Wi-Fi phases of the split carry the daily charge of their sessions.
    const s = M.scenario({ radio: "lora_wifi", interval_s: 600 });
    const wifiMah = M.cycle(s).filter((p) => p[0].startsWith("wifi")).reduce((a, p) => a + p[1] * p[2], 0) / 3600;
    const session = M.board(100) * (3 + 0.2 + 1.6e6 / 150e3) / 3600;
    assert.ok(Math.abs(wifiMah * 144 - 1.1 * session) < 1e-12);
});

test("inputs budget.py rejects are rejected", () => {
    for (const bad of [{ interval_s: 5 }, { radio: "ble" }, { sleep: "hibernate" }, { send_every: 0 },
        { alarms_per_day: -1 }, { radio: "lora_wifi", wifi_suspicion_per_day: -0.1 }, { wifi_config_per_day: -1 },
        { radio: "lora_wifi", wifi_raw_bytes: -1 },
        { lora_dbm: 17 }, { record_awake: 0 }, { record_awake: 1.5 }, { measure_s: -1 }, { encoder_w: -0.1 },
        { record_mhz: 120 }, { compute_mhz: 40 }]) {
        assert.throws(() => M.runtimeDays(M.scenario(bad), 7000), undefined, JSON.stringify(bad));
    }
    assert.throws(() => M.runtimeDays(M.scenario({ self_discharge: "exponential" }), 7000), /Check self_discharge/);
    assert.throws(() => M.scenario({ interval: 600 }), /Unknown scenario field/);
});

test("report", (t) => {
    t.diagnostic(`${compared} values compared with budget.py, largest relative difference ${worst.toExponential(2)}`);
    assert.ok(compared > 2000);
});
