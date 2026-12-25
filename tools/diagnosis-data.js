/* Parser, validator and demo generator for bearing/1 cycle results.
 *
 * The format is defined in the order analysis contract (package 1,
 * tools/research/order_analysis/contract.md). This file has no dependencies and runs as a
 * classic browser script (global DiagnosisData) and as a CommonJS module in Node:
 *
 *   DiagnosisData.parse(text)      -> array of validated cycles, or throws for the whole input
 *   DiagnosisData.validate(obj, i) -> obj, or throws naming the record
 *   new DiagnosisData.LineReader() -> incremental NDJSON reader for a serial stream
 *   DiagnosisData.demoSeries(n)    -> n generated cycles of a growing outer-race defect
 *   DiagnosisData.storySeries(n)   -> the guided tour: a clean demo series and its three steps
 *   DiagnosisData.geometryWarnings(o) -> orders o that the pattern rules can mix up
 *   DiagnosisData.bearingSetup(g)  -> drawable bearing, shaft and housing derived from geometry
 *
 * Validation is strict: a cycle that breaks the contract never reaches the display. The
 * parser returns the decoded objects unchanged, so a replay shows exactly what was sent.
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module === "object" && module && module.exports) module.exports = api;
  else root.DiagnosisData = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const SCHEMA = "bearing/1";
  const COMPONENTS = ["BPFO", "BPFI", "BSF", "FTF"];
  const STATES = ["ok", "degraded", "invalid"];
  const UINT32_MAX = 4294967295;
  // Orders are computed from the geometry by the sender and rounded to six decimals.
  const ORDER_TOLERANCE = 1e-6;
  // Hz is order x mean speed / 60. The sender may round hz and speed_rpm (for example two
  // decimals of hz at 1487.3 rpm), so allow 0.1 % of the value or 0.01 Hz, whichever is larger.
  const HZ_RELATIVE = 1e-3;
  const HZ_ABSOLUTE = 0.01;

  const isObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
  const isNumber = (v) => typeof v === "number" && Number.isFinite(v);
  const isUint32 = (v) => Number.isInteger(v) && v >= 0 && v <= UINT32_MAX;
  const hzClose = (hz, expected) => Math.abs(hz - expected) <= Math.max(HZ_RELATIVE * Math.abs(expected), HZ_ABSOLUTE);

  class ContractError extends Error {}
  const fail = (path, problem) => { throw new ContractError(`${path} ${problem}`); };

  /** Characteristic orders (multiples of shaft speed) for a fixed outer race, as in package 1. */
  function orders(geometry) {
    const n = geometry.balls, d = geometry.ball_mm, pitch = geometry.pitch_mm, angle = geometry.angle_deg;
    const a = (d / pitch) * Math.cos((angle * Math.PI) / 180);
    const r6 = (x) => Math.round(x * 1e6) / 1e6;   // the sender rounds to six decimals
    return {
      BPFO: r6((n * (1 - a)) / 2),
      BPFI: r6((n * (1 + a)) / 2),
      BSF: r6((pitch * (1 - a * a)) / (2 * d)),
      FTF: r6((1 - a) / 2),
    };
  }

  /**
   * Configuration check, port of geometry_warnings() in tools/research/order_analysis/analysis.py.
   * whole: an order, or twice the ball spin order, lies close to a whole shaft order.
   * races: the race orders differ by about a whole number, so each lies on a shaft sideband of the other.
   */
  function geometryWarnings(o, tolerance = 0.025) {
    const found = [];
    for (const [component, order] of [["BPFO", o.BPFO], ["BPFI", o.BPFI], ["BSF", o.BSF], ["2xBSF", 2 * o.BSF]]) {
      const k = Math.floor(order + 0.5);
      if (k >= 1 && Math.abs(order - k) <= tolerance * order) found.push({ component, order, near: k, kind: "whole" });
    }
    const gap = o.BPFI - o.BPFO, k = Math.floor(gap + 0.5);
    if (k >= 1 && Math.abs(gap - k) <= tolerance * o.BPFO) found.push({ component: "BPFI", order: o.BPFI, near: o.BPFO + k, kind: "races" });
    return found;
  }

  function checkGeometry(g) {
    if (!isObject(g)) fail("geometry", "must be an object");
    if (!(Number.isInteger(g.balls) && g.balls >= 2 && g.balls <= 64)) fail("geometry.balls", "must be an integer from 2 to 64");
    if (!(isNumber(g.ball_mm) && g.ball_mm > 0)) fail("geometry.ball_mm", "must be a positive number in mm");
    if (!(isNumber(g.pitch_mm) && g.pitch_mm > g.ball_mm)) fail("geometry.pitch_mm", "must be a number in mm above ball_mm");
    if (!(isNumber(g.angle_deg) && g.angle_deg >= 0 && g.angle_deg < 90)) fail("geometry.angle_deg", "must be from 0 to below 90 degrees");
    // The balls must fit on the pitch circle.
    if (g.ball_mm > g.pitch_mm * Math.sin(Math.PI / g.balls) * (1 + 1e-9)) fail("geometry", "has more balls than fit on the pitch circle");
  }

  function checkQuality(q) {
    if (!isObject(q)) fail("quality", "must be an object");
    if (!STATES.includes(q.state)) fail("quality.state", `must be one of ${STATES.join(", ")}`);
    if (typeof q.reason !== "string") fail("quality.reason", "must be a string");
    if (!(Number.isInteger(q.repaired) && q.repaired >= 0 && q.repaired <= UINT32_MAX)) fail("quality.repaired", "must be a non-negative integer");
    if (q.state === "invalid" && !q.reason.trim()) fail("quality.reason", "must explain an invalid cycle");
    if (q.state === "ok" && q.repaired !== 0) fail("quality.repaired", "must be 0 for an ok cycle");
    if (q.state === "degraded" && q.repaired < 1) fail("quality.repaired", "must count the repaired gaps of a degraded cycle");
  }

  function checkSpectrum(s) {
    if (!isObject(s)) fail("spectrum", "must be an object");
    if (!(isNumber(s.step) && s.step > 0)) fail("spectrum.step", "must be a positive order step");
    for (const key of ["envelope_g", "raw_g"]) {
      const a = s[key];
      if (!Array.isArray(a) || a.length < 2) fail(`spectrum.${key}`, "must be an array of at least two amplitudes");
      for (let i = 0; i < a.length; i++) {
        if (!(isNumber(a[i]) && a[i] >= 0)) fail(`spectrum.${key}[${i}]`, "must be a finite non-negative amplitude in g");
      }
    }
    if (s.envelope_g.length !== s.raw_g.length) fail("spectrum", "envelope_g and raw_g must have the same length");
  }

  function checkLoadZone(z) {
    if (!(Array.isArray(z) && z.length === 2 && isNumber(z[0]) && isNumber(z[1]))) fail("load_zone_deg", "must be [start, end] in degrees");
    if (!(z[0] >= 0 && z[0] < 360 && z[1] >= 0 && z[1] < 360)) fail("load_zone_deg", "start and end must lie in [0, 360)");
    if (z[0] === z[1]) fail("load_zone_deg", "start and end must differ");
  }

  /** A short, honest next step for the verdict of a cycle. It never names a place on a part and
   *  never calls a bearing healthy. */
  const PART_NAMES = { BPFO: "outer race", BPFI: "inner race", BSF: "rolling elements", FTF: "cage" };
  // German: technical terms as used on the website (Außenring, Innenring, Wälzkörper, Käfig).
  const PART_NAMES_DE = { BPFO: "Außenring", BPFI: "Innenring", BSF: "Wälzkörper", FTF: "Käfig" };
  const ARTICLE_DE = { BPFO: "der", BPFI: "der", BSF: "die", FTF: "der" };
  /** lang: "en" (default) or "de". */
  function nextStep(f, lang = "en") {
    if (!f) return "";
    const de = lang === "de";
    if (f.quality.state === "invalid") {
      return de ? "Den Drehzahleingang prüfen und den nächsten gültigen Zyklus abwarten; dieser Zyklus hat kein Ergebnis."
        : "Check the speed input and wait for the next valid cycle; this cycle has no result.";
    }
    const sus = COMPONENTS.filter((k) => f.components[k].suspect);
    const degraded = f.quality.state === "degraded";
    if (de) {
      const confirm = degraded ? " Mit einem Zyklus ohne reparierte Lücken bestätigen." : "";
      if (!sus.length) return `Weiter Zyklen sammeln und den Verlauf beobachten; ein ruhiger Zyklus beweist nichts.${confirm}`;
      const names = sus.map((k) => PART_NAMES_DE[k]);
      const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} und ${names[names.length - 1]}` : `${ARTICLE_DE[sus[0]]} ${names[0]}`;
      const plural = sus.length > 1 || sus[0] === "BSF";
      return `Beobachten, ob ${list} in den nächsten Zyklen verdächtig ${plural ? "bleiben" : "bleibt"}, dann eine Inspektion des Lagers erwägen.${confirm}`;
    }
    const confirm = degraded ? " Confirm it with a cycle without repaired gaps." : "";
    if (!sus.length) return `Keep collecting cycles and watch the history; one quiet cycle proves nothing.${confirm}`;
    const names = sus.map((k) => PART_NAMES[k]);
    const list = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}` : names[0];
    return `Watch whether the ${list} stay${sus.length > 1 || sus[0] === "BSF" ? "" : "s"} suspect over the next cycles, then consider an inspection of the bearing.${confirm}`;
  }

  /** True when a housing angle lies in a load zone, boundaries included; handles zones through 0°. */
  function angleInZone(deg, z) {
    return ((((deg - z[0]) % 360) + 360) % 360) <= loadZoneSpan(z);
  }

  /** Cut face (0° or 90°, the two planes of the cut-away) on which the outer-race label is anchored.
   *  The label must not point into the load zone, or it would read as a located defect: use 90° when
   *  0° lies in the zone and 90° does not; otherwise 0°. Without a zone, 0°. */
  function outerRaceAnchorDeg(z) {
    if (!z) return 0;
    return angleInZone(0, z) && !angleInZone(90, z) ? 90 : 0;
  }

  /** Width of a load zone in degrees, measured from start in the direction of increasing angle.
   *  start > end wraps through 0°: [300, 60] spans 120°. */
  function loadZoneSpan(z) {
    return (((z[1] - z[0]) % 360) + 360) % 360;
  }

  function checkCycle(f) {
    if (!isObject(f)) fail("cycle", "must be a JSON object");
    if (f.schema !== SCHEMA) fail("schema", `must be "${SCHEMA}"`);
    if (!isUint32(f.cycle_number)) fail("cycle_number", "must be a uint32");
    if (!isUint32(f.config_id)) fail("config_id", "must be a uint32");
    checkGeometry(f.geometry);
    checkQuality(f.quality);
    if (f.load_zone_deg !== undefined) checkLoadZone(f.load_zone_deg);

    const invalid = f.quality.state === "invalid";
    if (invalid) {
      if (f.speed_rpm !== null) fail("speed_rpm", "must be null for an invalid cycle");
      if (f.spectrum !== null) fail("spectrum", "must be null for an invalid cycle");
    } else {
      if (!(isNumber(f.speed_rpm) && f.speed_rpm > 0)) fail("speed_rpm", "must be a positive number");
      checkSpectrum(f.spectrum);
    }

    const c = f.components;
    if (!isObject(c)) fail("components", "must be an object");
    for (const key of Object.keys(c)) if (!COMPONENTS.includes(key)) fail(`components.${key}`, "is not a bearing/1 component");
    const expected = orders(f.geometry);
    for (const key of COMPONENTS) {
      const p = `components.${key}`, v = c[key];
      if (!isObject(v)) fail(p, "is missing");
      if (!(isNumber(v.order) && v.order > 0)) fail(`${p}.order`, "must be a positive order");
      if (!(Math.abs(v.order - expected[key]) <= ORDER_TOLERANCE * (1 + expected[key]))) fail(`${p}.order`, `does not match the geometry (${expected[key].toFixed(4)})`);
      if (invalid) {
        for (const k of ["hz", "score_db", "confidence", "suspect"]) {
          if (v[k] !== null) fail(`${p}.${k}`, "must be null for an invalid cycle");
        }
        continue;
      }
      if (!(isNumber(v.hz) && v.hz > 0)) fail(`${p}.hz`, "must be a positive frequency");
      if (!hzClose(v.hz, (v.order * f.speed_rpm) / 60)) fail(`${p}.hz`, "must be order x speed_rpm / 60");
      if (!isNumber(v.score_db)) fail(`${p}.score_db`, "must be a finite dB contrast");
      if (!(isNumber(v.confidence) && v.confidence >= 0 && v.confidence <= 1)) fail(`${p}.confidence`, "must be from 0 to 1");
      if (typeof v.suspect !== "boolean") fail(`${p}.suspect`, "must be true or false");
    }
    return f;
  }

  /** Validate one decoded cycle. label names it in the error, for example "Record 2". */
  function validate(frame, label = "Cycle") {
    try {
      return checkCycle(frame);
    } catch (e) {
      if (e instanceof ContractError) throw new Error(`${label}: ${e.message}`);
      throw e;
    }
  }

  /** Parse a single object, a JSON array (replay) or NDJSON lines (serial capture). */
  function parse(text) {
    if (typeof text !== "string") throw new Error("Expected text");
    const body = text.replace(/^\uFEFF/, "").trim();
    if (!body) throw new Error("The input is empty");
    let whole, wholeOk = false;
    try { whole = JSON.parse(body); wholeOk = true; } catch (e) { /* maybe NDJSON */ }
    const records = [];
    if (wholeOk) {
      if (Array.isArray(whole)) {
        if (!whole.length) throw new Error("The replay holds no cycles");
        whole.forEach((v, i) => records.push([v, `Record ${i + 1}`]));
      } else if (isObject(whole)) {
        records.push([whole, "Record 1"]);
      } else {
        throw new Error("Expected a bearing/1 object, an array of them or one object per line");
      }
    } else {
      const lines = body.split(/\r?\n/);
      lines.forEach((line, i) => {
        if (!line.trim()) return;
        let v;
        try { v = JSON.parse(line); } catch (e) { throw new Error(`Line ${i + 1}: not valid JSON`); }
        if (!isObject(v)) throw new Error(`Line ${i + 1}: expected one bearing/1 object per line`);
        records.push([v, `Line ${i + 1}`]);
      });
      if (!records.length) throw new Error("The input is empty");
    }
    return records.map(([v, label]) => validate(v, label));
  }

  /** Incremental reader for newline-delimited bearing/1 lines from a serial port.
   *  push(text) returns { frames, errors }. A bad line is reported and skipped; it never
   *  stops the stream. Lines that do not start with "{" count as foreign text. */
  class LineReader {
    constructor(maxLine = 1 << 20) {
      this.buffer = ""; this.maxLine = maxLine; this.lineNo = 0;
      this.good = 0; this.bad = 0; this.foreign = 0;
    }
    push(text) {
      const frames = [], errors = [];
      this.buffer += text;
      let nl;
      while ((nl = this.buffer.indexOf("\n")) >= 0) {
        const line = this.buffer.slice(0, nl).replace(/\r$/, "").replace(/^\uFEFF/, "");
        this.buffer = this.buffer.slice(nl + 1);
        this.lineNo++;
        this.take(line, frames, errors);
      }
      if (this.buffer.length > this.maxLine) {
        this.buffer = ""; this.bad++;
        errors.push(`Line ${this.lineNo + 1}: longer than ${this.maxLine} characters, dropped`);
      }
      return { frames, errors };
    }
    take(line, frames, errors) {
      const t = line.trim();
      if (!t) return;
      if (t[0] !== "{") { this.foreign++; errors.push(`Line ${this.lineNo}: not a bearing/1 object`); return; }
      let v;
      try { v = JSON.parse(t); } catch (e) { this.bad++; errors.push(`Line ${this.lineNo}: not valid JSON`); return; }
      try { frames.push(validate(v, `Line ${this.lineNo}`)); this.good++; } catch (e) { this.bad++; errors.push(e.message); }
    }
  }

  /* ------------------------------------------------------------------ */
  /* Scoring rule of the package 1 reference (analysis.py), for the demo */
  /* ------------------------------------------------------------------ */
  function median(values) {
    const s = values.slice().sort((a, b) => a - b), m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  const SUSPECT_DB = 16;      // contrast that raises a suspect
  const EVIDENCE_DB = 10;     // confidence starts here; weaker lines take part in no rule
  const PATTERN_RATIO = 0.5;  // lines this strong against a component's line belong to its pattern
  const COMPLETE_RATIO = 0.7; // second and third cage line against the first in a cage comb
  const HARMONICS = { BPFO: 2, BPFI: 2, BSF: 4, FTF: 1 }; // sideband carriers: 1x up to this multiple
  const SHAFT = "shaft";      // owner of a comb at whole shaft orders, never reported
  const SHAFT_SPACINGS = [1, 2]; // impacts once or twice per revolution

  /** The contract's round(): floor(x + 0.5). */
  const roundHalfUp = (x) => Math.floor(x + 0.5);

  /** Final scores from raw scores and the owner table (contract "Result"): a component without
   *  owner takes the largest raw score among itself and every component whose chain of owners ends
   *  at it; a component with an owner keeps its raw score, with confidence 0 and no suspect. */
  function resolveScores(raw, owners, repaired) {
    const final = {};
    for (const key of COMPONENTS) final[key] = raw[key];
    for (const member of COMPONENTS) {
      if (!(member in owners)) continue;
      let top = member;
      for (let hops = 0; top in owners && hops <= COMPONENTS.length; hops++) top = owners[top];
      // A comb at whole shaft orders is no component: its members only lose the suspect.
      if (top !== SHAFT) final[top] = Math.max(final[top], raw[member]);
    }
    const round3 = (x) => Math.round(x * 1000) / 1000;
    const out = {};
    for (const key of COMPONENTS) {
      const score = final[key], mine = !(key in owners);
      const strength = Math.min(1, Math.max(0, (score - EVIDENCE_DB) / 16)) * (repaired > 0 ? 0.75 : 1) * (mine ? 1 : 0);
      out[key] = { score_db: round3(score), confidence: round3(strength), suspect: mine && score >= SUSPECT_DB, owner: owners[key] || null };
    }
    return out;
  }

  /** Scores of all four components as package 1 computes them: the rules under "Scoring rules"
   *  in tools/research/order_analysis/contract.md, mirrored from analysis.py (indicators, contrast,
   *  spacing, explain), as revised by package R for other geometries. Self-contained on purpose: when package 1 changes its rule, only this function and
   *  the bundled examples change. The tests check it against every example to 0.002 dB.
   *  Returns { KEY: { score_db, confidence, suspect, owner } }; owner is the component whose
   *  pattern the line belongs to, "shaft" for a comb at whole shaft orders, or null. bearing/1 carries no owner, so the page does not use it. */
  function scoreComponents(envelope, step, orderOf, repaired) {
    // Grid as in the contract: rev = floor(1/step + 0.5), order(i) = i / rev (not i * step).
    const rev = Math.floor(1 / step + 0.5), n = envelope.length, tol = 2 / rev;
    const axis = (i) => i / rev;
    /** Largest line within centre +- half: [amplitude, order]. */
    const line = (centre, half) => {
      if (!(centre > 0.1)) return [0, centre];
      const lo = Math.max(0, Math.floor((centre - half) * rev) - 1), hi = Math.min(n - 1, Math.ceil((centre + half) * rev) + 1);
      let top = -1;
      for (let i = lo; i <= hi; i++) if (Math.abs(axis(i) - centre) <= half && (top < 0 || envelope[i] > envelope[top])) top = i;
      return top < 0 ? [0, centre] : [envelope[top], axis(top)];
    };
    /** Line within the tolerance of an order against the local median floor. */
    const contrast = (order) => {
      const half = Math.max(0.025 * order, 0.65 / rev), [peak, at] = line(order, half), side = [];
      for (let i = 0; i < n; i++) {
        const x = axis(i), d = Math.abs(x - order);
        if (d > half + tol && d < half + 1.5 && x > 0.1) side.push(envelope[i]);
      }
      const floor = side.length ? Math.max(1e-8, median(side)) : 1e-8;
      return { at, peak, score: 20 * Math.log10(Math.max(peak, floor) / floor) };
    };
    /** Measured comb spacing near a nominal order (+-10 %), refined by lines at 2, 4 and 8 times it. */
    const spacing = (order) => {
      let [first, sp] = line(order, 0.1 * order);
      for (const m of [2, 4, 8]) {
        const [peak, at] = line(m * sp, tol);
        if (peak < PATTERN_RATIO * first) break;
        sp = at / m;
      }
      return { sp, lines: [first, line(2 * sp, tol)[0], line(3 * sp, tol)[0]] };
    };

    const found = {};
    for (const key of COMPONENTS) found[key] = Object.assign({ order: orderOf[key] }, contrast(orderOf[key]));
    // Carriers of the sideband rule: the line at 1x and its harmonics.
    for (const key of COMPONENTS) {
      const c = found[key];
      c.carriers = [[c.at, c.peak]];
      for (let m = 2; m <= HARMONICS[key]; m++) { const h = contrast(m * c.order); c.carriers.push([h.at, h.peak]); }
    }
    // A rolling element defect hits both races in one spin: score the larger of 1x and 2x.
    const ball = found.BSF, twice = contrast(2 * ball.order), ballCarriers = ball.carriers.slice(0, 2);
    if (twice.score > ball.score) Object.assign(ball, twice, { carriers: ball.carriers });

    const owners = {};
    const combs = {};
    for (const key of COMPONENTS) combs[key] = spacing(found[key].order);
    const byOrder = COMPONENTS.slice().sort((a, b) => found[a].order - found[b].order);
    // 1. Comb: a line at a whole multiple k >= 2 of a lower component's measured spacing.
    for (const key of COMPONENTS) {
      const c = found[key];
      if (c.score < EVIDENCE_DB) continue;
      for (const other of byOrder) {
        const f = found[other], { sp, lines } = combs[other];
        if (!(sp > 0)) continue;
        const k = roundHalfUp(c.at / sp);
        if (f.order >= c.order || k < 2 || Math.abs(c.at - k * sp) > tol || Math.min(...lines) < PATTERN_RATIO * c.peak) continue;
        if (Math.min(line(c.at - sp, tol)[0], line(c.at + sp, tol)[0]) >= PATTERN_RATIO * c.peak) { owners[key] = other; break; }
      }
    }
    // 2. Shaft comb: impacts once or twice per revolution own any line of their complete comb,
    //    the first one included. Locked to the shaft: the spacing is exactly 1 or 2, not searched.
    //    Never reported.
    for (const sp of SHAFT_SPACINGS) {
      const lines = [1, 2, 3].map((m) => line(m * sp, tol)[0]);
      for (const key of COMPONENTS) {
        const c = found[key], k = roundHalfUp(c.at / sp);
        if (key in owners || c.score < EVIDENCE_DB || k < 1 || Math.abs(c.at - k * sp) > tol || Math.min(...lines) < PATTERN_RATIO * c.peak) continue;
        const below = k >= 2 ? line((k - 1) * sp, tol)[0] : Infinity;
        if (Math.min(below, line((k + 1) * sp, tol)[0]) >= PATTERN_RATIO * c.peak) owners[key] = SHAFT;
      }
    }
    // 3. Sideband: BPFO and BPFI modulated at the shaft order, BSF at the cage spacing, each
    //    with its harmonic carriers. When several heads fit, the strongest carrier wins.
    const cage = combs.FTF.sp, cageLines = combs.FTF.lines;
    const heads = [["BPFO", 1], ["BPFI", 1], ["BSF", cage]], candidates = [];
    heads.forEach(([head, stp], rank) => {
      if (head in owners || found[head].score < EVIDENCE_DB) return;
      COMPONENTS.forEach((key, memberRank) => {
        const c = found[key];
        if (c.score < SUSPECT_DB || key in owners || key === head) return;
        let best = 0;
        for (const [at, peak] of found[head].carriers) {
          for (const m of [-4, -3, -2, -1, 1, 2, 3, 4]) {
            if (peak >= PATTERN_RATIO * c.peak && Math.abs(c.at - (at + m * stp)) <= tol && line(at - m * stp, tol)[0] >= PATTERN_RATIO * c.peak) best = Math.max(best, peak);
          }
        }
        if (best > 0) candidates.push({ best, rank, memberRank, key, head });
      });
    });
    candidates.sort((a, b) => b.best - a.best || a.rank - b.rank || a.memberRank - b.memberRank);
    for (const { key, head } of candidates) if (!(key in owners) && !(head in owners)) owners[key] = head;
    // 4. Modulation: a suspect cage line belongs to a ball line with cage sidebands,
    //    unless the cage has a comb of its own.
    if (found.FTF.score >= SUSPECT_DB && ball.score >= EVIDENCE_DB && !("BSF" in owners) && !("FTF" in owners)) {
      const sidebands = ballCarriers.some(([at, peak]) => peak >= PATTERN_RATIO * ball.peak
        && Math.min(line(at - cage, tol)[0], line(at + cage, tol)[0]) >= (PATTERN_RATIO / 2) * peak);
      if (sidebands && Math.min(cageLines[1], cageLines[2]) < COMPLETE_RATIO * cageLines[0]) owners.FTF = "BSF";
    }

    // The pattern is evidence for the top of its chain of owners, not for its members.
    const raw = {};
    for (const key of COMPONENTS) raw[key] = found[key].score;
    return resolveScores(raw, owners, repaired);
  }

  /* ------------------------------------------------------------------ */
  /* Demo: a growing outer-race defect                                   */
  /* ------------------------------------------------------------------ */
  const DEMO_GEOMETRY = { balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 };
  const DEMO_REVOLUTIONS = 49;  // as in the package 1 examples: step = 1/49 order
  const DEMO_UPPER_ORDER = 12;

  function rng(seed) {
    let s = seed >>> 0 || 1;
    return () => { s = (Math.imul(s, 1664525) + 1013904223) >>> 0; return s / 4294967296; };
  }

  function addPeak(a, step, order, amp) {
    // A Hann-windowed line: the main lobe spreads over the nearest bins.
    const x = order / step, i = Math.floor(x), f = x - i;
    const put = (k, v) => { if (k >= 1 && k < a.length) a[k] += v; };
    put(i - 1, amp * 0.5 * (1 - f)); put(i, amp * (1 - 0.5 * f)); put(i + 1, amp * (0.5 + 0.5 * f)); put(i + 2, amp * 0.5 * f);
  }

  /** Defect contrast in dB for cycle k of n: quiet at first, then growing. */
  function demoContrast(k, n) {
    const onset = Math.round(n * 0.2), x = Math.max(0, (k - onset) / Math.max(1, n - 1 - onset));
    return 40 * Math.pow(x, 0.8);
  }

  /** One generated cycle (1-based k of n). Valid per the contract; marked by config_id 0.
   *  options: loadZone ([start, end] or null), invalidAt, degradedAt, geometry. */
  function demoCycle(k, n = 24, options = {}) {
    const loadZone = options.loadZone === undefined ? [135, 225] : options.loadZone;
    const geometry = Object.assign({}, options.geometry || DEMO_GEOMETRY);
    const ord = orders(geometry);
    const invalidAt = options.invalidAt === undefined ? Math.round(n * 0.62) : options.invalidAt;
    const degradedAt = options.degradedAt === undefined ? Math.round(n * 0.42) : options.degradedAt;
    const frame = {
      schema: SCHEMA, cycle_number: k, config_id: 0, speed_rpm: null,
      geometry,
      quality: { state: "ok", reason: "", repaired: 0 },
      components: {},
      spectrum: null,
    };
    if (loadZone) frame.load_zone_deg = loadZone.slice();
    if (k === invalidAt) {
      frame.quality = { state: "invalid", reason: "Speed range too wide for angular filter", repaired: 0 };
      for (const key of COMPONENTS) frame.components[key] = { order: ord[key], hz: null, score_db: null, confidence: null, suspect: null };
      return frame;
    }
    const repaired = k === degradedAt ? 1 : 0;
    if (repaired) frame.quality = { state: "degraded", reason: "", repaired };
    const random = rng(0x5eed + k * 7919);
    const speed = Math.round((1500 + 18 * Math.sin(k * 0.9) + 6 * (random() - 0.5)) * 100) / 100;
    const step = 1 / DEMO_REVOLUTIONS, bins = DEMO_UPPER_ORDER * DEMO_REVOLUTIONS + 1;
    const envelope = new Array(bins), raw = new Array(bins);
    for (let i = 0; i < bins; i++) {
      // Floor with gentle 1/f slope and seeded noise, both in g.
      const slope = 1 + 1.5 / (1 + i * step);
      envelope[i] = 1.6e-4 * slope * (0.55 + 0.9 * random());
      raw[i] = 2.2e-4 * slope * (0.55 + 0.9 * random());
    }
    envelope[0] = raw[0] = 0;
    addPeak(raw, step, 1, 0.02);       // shaft rate: residual unbalance
    addPeak(raw, step, 2, 0.004);
    addPeak(envelope, step, 1, 3e-4);
    const contrast = demoContrast(k, n);
    if (contrast > 0) {
      const amp = 2.6e-4 * Math.pow(10, contrast / 20);
      // An outer-race defect in the load zone gives BPFO harmonics without shaft sidebands.
      for (let h = 1; h * ord.BPFO <= DEMO_UPPER_ORDER - 0.2; h++) addPeak(envelope, step, h * ord.BPFO, amp / Math.pow(h, 1.3));
      addPeak(raw, step, ord.BPFO, amp * 0.08);
    }
    const r6 = (x) => Math.round(x * 1e9) / 1e9;
    frame.speed_rpm = speed;
    frame.spectrum = { step, envelope_g: envelope.map(r6), raw_g: raw.map(r6) };
    const scores = scoreComponents(frame.spectrum.envelope_g, step, ord, repaired);
    for (const key of COMPONENTS) {
      const s = scores[key];
      frame.components[key] = { order: ord[key], hz: (ord[key] * speed) / 60, score_db: s.score_db, confidence: s.confidence, suspect: s.suspect };
    }
    return frame;
  }

  function demoSeries(n = 24, options = {}) {
    const out = [];
    for (let k = 1; k <= n; k++) out.push(demoCycle(k, n, options));
    return out;
  }

  /** The guided tour: the demo's growing outer-race defect without load zone, gap or invalid
   *  cycle, so a visitor without background sees one clean story, and three steps on it:
   *  healthy (one quiet cycle), growth (from the last quiet cycle to two cycles past the first
   *  suspect) and verdict (on to the last cycle). Each step is a range of indices [from, to];
   *  the page plays a range from its first to its last cycle. */
  function storySeries(n = 24) {
    const frames = demoSeries(n, { loadZone: null, invalidAt: 0, degradedAt: 0 });
    const score = (i) => frames[i].components.BPFO.score_db;
    const first = frames.findIndex((f) => f.components.BPFO.suspect);
    if (first < 1) throw new Error("the story needs a quiet start and an outer-race suspect");
    // The growth starts at the last cycle before the line rises clearly above the quiet floor.
    let onset = frames.findIndex((f, i) => i > 0 && score(i) > score(0) + 4);
    if (onset < 1 || onset > first) onset = first;
    const peak = Math.min(n - 1, first + 2);
    const steps = [
      { key: "healthy", from: 0, to: 0 },
      { key: "growth", from: onset - 1, to: peak },
      { key: "verdict", from: peak, to: n - 1 },
    ];
    let envelopeMax = 0;
    for (const f of frames) for (let i = 1; i < f.spectrum.envelope_g.length; i++) envelopeMax = Math.max(envelopeMax, f.spectrum.envelope_g[i]);
    return { frames, steps, firstSuspect: first, envelopeMax };
  }

  /* ------------------------------------------------------------------ */
  /* Drawable setup derived from the geometry (display only)             */
  /* ------------------------------------------------------------------ */
  // bearing/1 carries balls, ball and pitch diameter and contact angle only. Everything else the
  // 3D view needs is derived here from typical proportions and reported as an assumption.
  const DEEP_GROOVE_MAX_ANGLE = 5;   // below this contact angle the view draws a deep-groove bearing
  // Assumed sensor node: an enclosure of 22 mm (radial) x 30 mm (height) x 46 mm (along the shaft),
  // screwed radially to the side of the housing at shaft height (270°, horizontal measuring axis).
  const NODE_MM = { radial: 22, height: 30, length: 46 };

  /** Bearing, shaft, housing and node dimensions in mm for the given geometry.
   *  Bearing: rules of thumb fitted to the 6205 of dimension series 02 (Dw 7.94, d 25, D 52, B 15),
   *  not ISO formulas: section height (D - d) / 2 = Dw / 0.6, so each ring wall under the raceway is
   *  Dw / 3, and the width B = 1.13 x section height. Shaft diameter = bore. Housing: one-piece cast pillow block with
   *  the proportions of a UCP205 (centre height 0.75 D, length 2.7 D, wall 0.2 D). */
  function bearingSetup(g) {
    const Dw = g.ball_mm, rb = Dw / 2, rp = g.pitch_mm / 2;
    const type = g.angle_deg < DEEP_GROOVE_MAX_ANGLE ? "deep-groove" : "angular-contact";
    const H = Dw / 0.6;
    const nominalWall = H / 2 - rb;
    // A ring wall may not exceed 55 % of the inner raceway radius, so few large balls on a small
    // pitch circle still leave a bore (the two-ball case would otherwise invert the inner ring).
    const raceIn = rp - rb, raceOut = rp + rb;
    const wallIn = Math.min(nominalWall, 0.55 * raceIn);
    const d = 2 * (raceIn - wallIn), D = 2 * (raceOut + nominalWall);
    const B = 1.13 * H;
    const shaftD = d;
    const Rh = D / 2 + 0.2 * D;
    const hw = B + 0.3 * D;
    const housing = {
      Rh, hw,
      centre: 0.75 * D,            // shaft centre over the foot's underside
      foot: 0.25 * D,              // foot plate thickness
      length: 2.7 * D,             // foot length along x
      boltX: 0.375 * 2.7 * D,      // bolt positions from the centre
      bolt: 0.19 * D,              // bolt diameter: M10 for the 52 mm seat of a UCP205
    };
    const shaft = {
      d: shaftD,
      front: hw / 2 + Math.max(0.2 * shaftD, 0.1 * D),
      back: hw / 2 + Math.max(0.9 * shaftD, 0.5 * D),
    };
    // On the side at 270°, lifted where a small housing would put it into the foot.
    const footTop = -0.75 * D + 0.25 * D;
    // On a very small bearing the node is drawn smaller, so it does not hide the housing.
    const nk = Math.min(1, (1.6 * D) / NODE_MM.length);
    const size = { radial: NODE_MM.radial * nk, height: NODE_MM.height * nk, length: NODE_MM.length * nk, scaled: nk < 1 };
    const node = Object.assign({ angle: 270, outer: Rh + 2 * nk + size.radial, y: Math.max(0, footTop + size.height / 2 + 2 * nk) }, size);
    return {
      type, balls: g.balls, ball: Dw, rb, pitch: g.pitch_mm, rp, angle: g.angle_deg,
      d, D, B, raceIn, raceOut, clamped: wallIn < nominalWall,
      shaft, housing, node,
    };
  }

  return { SCHEMA, COMPONENTS, orders, geometryWarnings, validate, parse, LineReader, scoreComponents, resolveScores, demoCycle, demoSeries, storySeries, bearingSetup, loadZoneSpan, angleInZone, outerRaceAnchorDeg, nextStep };
});
