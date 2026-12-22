/* figure: docs/assets/bearing/envelope-chain.svg, height 908, middle 1113, phone 1386
   From the raw signal to the fault line, computed here step by step. Signal: impacts() and simulate() of tools/research/order_analysis/signals.py
   (3 kHz ringing, 0.7 ms decay, band limited, two hits per ball spin, white noise only). Verdict: scoreComponents() of tools/diagnosis-data.js. */
(() => {
  "use strict";
  const FS = 10000, SECONDS = 10.6496, N = 1 << 17, M = 1 << 15, UPPER = 12, SHIFT = 1750, RATE = FS * M / N;
  const ORDERS = { BPFO: 3.6, BPFI: 5.4, BSF: 2.4, FTF: .4 };                     // 9 balls of 8 mm on 40 mm, 0 degrees
  const SLIP = .004, SHAFT_G = .02, NOISE_G = Math.hypot(.01, .00528);            // white noise of the study plus the level of its bench recording

  /* In place, length a power of two. sign -1 forward, 1 back without the factor 1/n. */
  const tables = new Map();
  function fft(re, im, sign = -1) {
    const n = re.length;
    if (!tables.has(n)) tables.set(n, [Float64Array.from({ length: n / 2 }, (_, i) => Math.cos(2 * Math.PI * i / n)), Float64Array.from({ length: n / 2 }, (_, i) => Math.sin(2 * Math.PI * i / n))]);
    const [cos, sin] = tables.get(n);
    for (let i = 1, j = 0; i < n; i++) {
      let bit = n >> 1;
      for (; j & bit; bit >>= 1) j ^= bit;
      j ^= bit;
      if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; }
    }
    for (let size = 2; size <= n; size *= 2) {
      const half = size / 2, step = n / size;
      for (let i = 0; i < n; i += size) for (let k = 0; k < half; k++) {
        const c = cos[k * step], s = sign * sin[k * step], a = i + k, b = a + half, x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c;
        re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y;
      }
    }
  }
  let noise;
  function background() {
    if (noise) return noise;
    let seed = 20261222;
    const random = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
    return noise = Float64Array.from({ length: Math.round(SECONDS * FS) }, () => NOISE_G * Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random()));
  }
  /* One impact of 1 g, low-passed at 4.5 kHz before it is sampled, as the filter in front of a converter does: OVER starting
     points between two samples. Without this filter a constant speed adds beat lines (band_limited in signals.py). */
  const OVER = 32, BEFORE = 14, LENGTH = 90;
  let ring;
  function impact() {
    if (ring) return ring;
    const fine = OVER * FS, half = BEFORE * OVER, taps = Float64Array.from({ length: 2 * half + 1 }, (_, i) => { const t = (i - half) / fine, a = 2 * Math.PI * 4500 * t; return (t ? Math.sin(a) / (Math.PI * t) : 9000) / fine * (.5 + .5 * Math.cos(Math.PI * (i - half) / (half + 1))); });
    const raw = Float64Array.from({ length: 70 * OVER }, (_, i) => Math.exp(-i / fine / .0007) * Math.cos(2 * Math.PI * 3000 * i / fine) * (i ? 1 : .5));
    ring = Array.from({ length: OVER + 1 }, (_, phase) => Float64Array.from({ length: LENGTH }, (_, n) => {      // sample n lies at (n - BEFORE + phase / OVER) samples after the start
      const at = (n - BEFORE) * OVER + phase;
      let sum = 0;
      for (let k = Math.max(0, at - half), end = Math.min(raw.length - 1, at + half); k <= end; k++) sum += raw[k] * taps[at - k + half];
      return sum;
    }));
    return ring;
  }
  const model = {
    FS, SECONDS, ORDERS, RATE,
    /* Impacts per second at the mean speed; a ball hits both races once per spin. */
    rate: (part, rpm) => part ? ORDERS[part] * (part === "BSF" ? 2 : 1) * rpm / 60 : 0,
    /* Shaft turns at a time: the speed changes evenly by "ramp" (share of the mean) over the window. */
    turns: (t, rpm, ramp) => rpm / 60 * ((1 - ramp / 2) * t + ramp * t * t / (2 * SECONDS)),
    time(turns, rpm, ramp) { const f = rpm / 60, start = f * (1 - ramp / 2), rise = f * ramp / SECONDS; return 2 * turns / (start + Math.sqrt(start * start + 2 * rise * turns)); },
    signal({ part, rpm, peak, ramp = 0 }) {
      const x = Float64Array.from(background()), all = model.turns(SECONDS, rpm, ramp);
      for (let i = 0; i < x.length; i++) x[i] += SHAFT_G * Math.sin(2 * Math.PI * model.turns(i / FS, rpm, ramp));
      if (part && peak > 0) {
        const per = ORDERS[part] * (part === "BSF" ? 2 : 1) * (1 + SLIP);
        for (let k = 0; k <= all * per; k++) {
          const at = model.time(k / per, rpm, ramp) * FS, strength = peak * (part === "BSF" && k % 2 ? .5 : 1), first = Math.ceil(at), late = (first - at) * OVER, phase = Math.floor(late), share = late - phase;
          const early = impact()[phase], next = impact()[Math.min(OVER, phase + 1)];
          for (let n = 0; n < LENGTH; n++) { const i = first - BEFORE + n; if (i >= 0 && i < x.length) x[i] += strength * (early[n] + share * (next[n] - early[n])); }
        }
      }
      return x;
    },
    /* Height of the ringing in 2 to 4 kHz at 2.5 kHz: Butterworth band-pass of 4th order, forward and backward, positive frequencies only. */
    envelope(x) {
      const re = new Float64Array(N), im = new Float64Array(N), a = new Float64Array(M), b = new Float64Array(M), low = Math.round(SHIFT * N / FS);
      re.set(x);
      fft(re, im);
      for (let i = 0; i < M; i++) {
        const f = (low + i) * FS / N, q = (f * f - 8e6) / (2000 * f), gain = 2 / N / (1 + q ** 8);
        a[i] = re[low + i] * gain; b[i] = im[low + i] * gain;
      }
      fft(a, b, 1);
      return a.map((v, i) => Math.hypot(v, b[i])).subarray(0, Math.floor(x.length * RATE / FS));
    },
    /* Order spectrum over whole revolutions. pulses: equal shaft angles, else equal times at the mean speed. */
    spectrum(env, { rpm, ramp = 0 }, pulses = true) {
      const rev = Math.floor(model.turns((env.length - 2) / RATE, rpm, ramp)), re = new Float64Array(M), im = new Float64Array(M), last = model.time(rev, rpm, ramp);
      let mean = 0;
      for (let i = 0; i < M; i++) {
        const at = (pulses ? model.time(rev * i / M, rpm, ramp) : last * i / M) * RATE, k = Math.floor(at);
        mean += re[i] = env[k] + (at - k) * ((env[k + 1] ?? env[k]) - env[k]);
      }
      mean /= M;
      for (let i = 0; i < M; i++) re[i] = (re[i] - mean) * (.5 - .5 * Math.cos(2 * Math.PI * i / M));
      fft(re, im);
      return { rev, lines: Array.from({ length: UPPER * rev + 1 }, (_, i) => i ? Math.hypot(re[i], im[i]) * 4 / M : 0) };
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  const rules = new URL("../../tools/diagnosis-data.js", document.currentScript.src).href;
  Widget("bearing-chain", (host, kit) => {
    const { el, svg, number } = kit;
    const PARTS = { BPFO: ["Outer race", "blue"], BPFI: ["Inner race", "vermilion"], BSF: ["Rolling element", "teal"], FTF: ["Cage", "violet"] };
    const state = { part: "BPFO", rpm: 1500, peak: .05, ramp: 0, pulses: true }, VIEW = 80;
    let raw, env, spec, waiting = 0;
    const colour = () => state.part ? PARTS[state.part][1] : "mid";
    const nice = (v) => { const e = 10 ** Math.floor(Math.log10(v)); return [1, 1.5, 2, 3, 4, 5, 7.5, 10].find((m) => m * e >= v) * e; };
    const time = (label) => ({ min: 0, max: VIEW, label, unit: "ms", digits: 1, tick: (v) => number(v) });
    const inView = (data, rate) => Array.from({ length: Math.floor(VIEW / 1000 * rate) + 1 }, (_, i) => [i / rate * 1000, data[i] * 1000]);
    const top = (points) => nice(1.08 * points.reduce((a, [, v]) => Math.max(a, Math.abs(v)), 0));
    const signal = kit.plot({ label: "1. Raw acceleration", height: 160, options: () => {
      const points = inView(raw, FS), m = top(points);
      return { x: time("Time, ms"), y: { min: -m, max: m, label: "mg", unit: "mg" }, series: [{ name: "Acceleration", colour: "mid", points }] };
    } });
    const height = kit.plot({ label: "2. Height of the ringing between 2 and 4 kHz", height: 150, options: () => {
      const points = inView(env, RATE);
      return { x: time("Time, ms"), y: { min: 0, max: top(points), label: "mg", unit: "mg", digits: 1 }, series: [{ name: "Envelope", colour: colour(), points, area: true }] };
    } });
    const orders = kit.plot({ label: "3. Spectrum of the envelope over shaft angle", height: 250, options: () => {
      const { rev, lines } = spec, wide = 480, best = new Map();                 // the largest line of every narrow strip stays visible
      lines.forEach((v, i) => { const k = Math.round(i / rev / UPPER * wide); if (i && !(best.get(k)?.[1] > v * 1000)) best.set(k, [i / rev, v * 1000]); });
      const points = [...best.values()].sort((a, b) => a[0] - b[0]), m = nice(1.25 * points.reduce((a, p) => Math.max(a, p[0] > .1 ? p[1] : 0), .05));
      return { x: { min: 0, max: UPPER, label: "Order, events per shaft turn", digits: 2, tick: (v) => number(v), ticks: [0, 2, 4, 6, 8, 10, 12] }, y: { min: 0, max: m, label: "mg", unit: "mg", digits: 2 },
        series: [{ name: "Line", colour: "ink", points }],
        under: (g, X, Y, box) => {
          for (const [key, [, c]] of Object.entries(PARTS)) for (const k of key === "BSF" ? [1, 2] : [1]) {
            const o = ORDERS[key] * k, half = Math.max(.025 * o, .65 / rev);
            g.append(svg("rect", { x: X(o - half), y: box.top, width: Math.max(3, X(o + half) - X(o - half)), height: box.bottom - box.top, fill: `var(--${c})`, "fill-opacity": .24, stroke: "none" }));
          }
        },
        over: (g, X, Y, box) => {
          const narrow = box.width < 480;
          [["FTF", 1, "cage"], ["BSF", 1, "ball"], ["BPFO", 1, "outer"], ["BSF", 2, "2 × ball"], ["BPFI", 1, "inner"]].forEach(([key, k, text], i) =>
            g.append(svg("text", { x: X(ORDERS[key] * k), y: box.top + 11 + (narrow || i % 2 ? (i % (narrow ? 3 : 2)) * 15 : 0), "text-anchor": "middle", style: `fill:var(--ink);paint-order:stroke;stroke:var(--paper);stroke-width:3px` }, text)));
        } };
    } });
    const facts = kit.facts(), why = el("p", { "aria-live": "polite", style: "font-size:15px;margin-top:12px" });
    const caption = (text) => el("p", { style: "font:600 15px var(--din);margin:6px 0 2px" }, text);

    function compute() {
      waiting = 0;
      raw = model.signal(state);
      env = model.envelope(raw);
      spec = model.spectrum(env, state, state.pulses);
      for (const p of [signal, height, orders]) p.draw();
      const D = globalThis.DiagnosisData;
      if (!D) return;
      const found = D.scoreComponents(spec.lines, 1 / spec.rev, ORDERS, 0), suspects = Object.keys(PARTS).filter((k) => found[k].suspect);
      const owner = (k) => found[k].owner === "shaft" ? "belongs to the shaft" : `belongs to ${PARTS[found[k].owner][0].toLowerCase()}`;
      facts.set(Object.entries(PARTS).map(([k, [name]]) => [name, `${number(found[k].score_db, 1)} dB`, found[k].suspect ? "suspect" : found[k].owner ? owner(k) : "below 16 dB", found[k].suspect ? k === state.part ? null : "bad" : null]));
      const name = (k) => PARTS[k][0].toLowerCase(), rate = model.rate(state.part, state.rpm), right = suspects.length === 1 && suspects[0] === state.part;
      why.textContent = !state.part ? suspects.length ? `No damage, but the rules name the ${suspects.map(name).join(" and ")}.` : "No damage: noise and one smooth shaft line. No part reaches 16 dB."
        : `${number(rate, 1)} impacts per second, one every ${number(1000 / rate, 1)} ms. ` + (right ? `The rules name the ${name(state.part)}, as they should.`
          : suspects.length ? `The rules name the ${suspects.map(name).join(" and ")}.` : state.pulses || !state.ramp ? "Too weak: no part reaches 16 dB." : "Without speed pulses the line smears over many orders, and no part reaches 16 dB.");
    }
    const later = () => { waiting ||= requestAnimationFrame(compute); };
    const set = (key) => (v) => { state[key] = v; later(); };
    const sizes = [0, .005, .01, .015, .02, .03, .04, .05, .08, .1, .15, .2, .25];
    kit.layout(host, {
      title: "From the raw signal to the damaged part",
      controls: [kit.choice({ label: "Damage", options: [["", "None"], ["BPFO", "Outer"], ["BPFI", "Inner"], ["BSF", "Ball"], ["FTF", "Cage"]], value: state.part, input: set("part") }),
        kit.slider({ label: "Impact size", min: 1, max: sizes.length - 1, value: sizes.indexOf(state.peak), format: (i) => `${sizes[i]} g`, input: (i) => { state.peak = sizes[i]; later(); } }),
        kit.slider({ label: "Shaft speed", min: 300, max: 3000, step: 50, value: state.rpm, format: (v) => `${number(v)} rpm`, input: set("rpm") }),
        kit.slider({ label: "Speed change", min: 0, max: .6, step: .01, value: state.ramp, format: (v) => `${number(v * 100)} %`, input: set("ramp") }),
        kit.toggle({ label: "Use the speed pulses", value: true, input: set("pulses") })],
      picture: [caption("1. Raw acceleration, first 80 ms"), signal.element, caption("2. Band-pass 2 to 4 kHz, height of the ringing"), height.element,
        caption("3. Spectrum of the envelope over shaft angle, 10.65 s"), orders.element], results: [facts.element, why],
      note: "Simulated in this page: 3 kHz ringing, impacts of equal size (a ball hits one race with full and the other with half strength), white noise of 11 mg, no load zone. Colours in step 3: where each part would put its line (±2.5 %). Verdict by the rules of the study. A real machine adds other sources.",
    });
    compute();
    if (!globalThis.DiagnosisData) document.head.append(el("script", { src: rules, load: compute, error: () => { why.textContent = "The rules could not be loaded; the three steps still work."; } }));
  });
})();
