/* figure: docs/assets/chain-response.svg, height 656, phone 1010
   What the resampler of the firmware does to one vibration frequency. The taps follow design_taps() in scripts/window_stats.py; the test
   compares them with main/resampler_taps.hpp. */
(() => {
  "use strict";
  const INTERP = 3, DECIM = 8, PHASE = 135, TAPS = INTERP * PHASE, GRID = 80000, IN = GRID / INTERP, OUT = GRID / DECIM, CUTOFF = 5000, BETA = 7.857, SENSOR = 6300;
  const bessel = (x) => { let sum = 1, term = 1; for (let k = 1; k < 60; k++) { term *= (x / 2 / k) ** 2; sum += term; } return sum; };
  const taps = (() => {
    const mid = (TAPS - 1) / 2, c = 2 * CUTOFF / GRID;
    const raw = Array.from({ length: TAPS }, (_, i) => {
      const n = i - mid, x = Math.PI * c * n;
      return c * (n ? Math.sin(x) / x : 1) * bessel(BETA * Math.sqrt(1 - (n / mid) ** 2)) / bessel(BETA);
    });
    const sum = raw.reduce((a, b) => a + b);
    return raw.map((v) => v * INTERP / sum);
  })();
  const model = {
    taps, IN, OUT, DELAY: (TAPS - 1) / 2 / GRID * 1e3,                          // ms
    gain(hz) {
      let re = 0, im = 0;
      const w = 2 * Math.PI * hz / GRID;
      for (let i = 0; i < TAPS; i++) { re += taps[i] * Math.cos(w * i); im += taps[i] * Math.sin(w * i); }
      return Math.hypot(re, im) / INTERP;
    },
    lands: (hz) => { const rest = hz % OUT; return Math.min(rest, OUT - rest); },
    /* Output n as in push_input(): newest input floor(8n / 3), phase 8n mod 3. */
    output(n, input) {
      const k = Math.floor(DECIM * n / INTERP), p = DECIM * n % INTERP;
      let sum = 0;
      for (let j = 0; j < PHASE; j++) sum += taps[p + INTERP * j] * input(k - j);
      return sum;
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("resampler", (host, kit) => {
    const state = { hz: 1200, filter: true }, db = (g) => 20 * Math.log10(Math.max(g, 1e-9)), curve = [];
    for (let hz = 0; hz <= 13333; hz += 20) curve.push([hz / 1e3, Math.max(-118, db(model.gain(hz)))]);
    const kilo = (hz) => hz < 1000 ? `${kit.number(hz)} Hz` : `${kit.number(hz / 1e3, 2)} kHz`;
    const wave = (t) => Math.sin(2 * Math.PI * state.hz * t / 1e3);             // t in ms
    const SPAN = 2, first = 60;                                                 // ms shown; outputs far from the start
    const response = kit.plot({ label: "Gain of the resampler over the vibration frequency", height: 210, options: () => ({
      x: { min: 0, max: 13.333, label: "Vibration frequency at the sensor, kHz", unit: "kHz", digits: 2, tick: (v) => kit.number(v) },
      y: { min: -120, max: 10, label: "Gain, dB", unit: "dB", digits: 1, ticks: [0, -40, -80, -120], tick: (v) => kit.number(v) },
      series: [{ name: "Gain", colour: "blue", points: curve }],
      under: (g, X, Y, box) => g.append(kit.svg("rect", { x: X(4.5), y: box.top, width: X(5.5) - X(4.5), height: box.bottom - box.top, fill: "var(--fill)", stroke: "none" })),
      over: (g, X, Y, box) => {
        const x = X(state.hz / 1e3), y = Y(Math.max(-118, db(model.gain(state.hz)))), sensor = X(SENSOR / 1e3);
        g.append(kit.svg("path", { d: `M${sensor} ${box.top}V${box.bottom}`, stroke: "var(--soft)", "stroke-dasharray": "3 4" }),
          kit.svg("text", { x: sensor + 5, y: box.top + 13, style: "paint-order:stroke;stroke:var(--paper);stroke-width:4px" }, "sensor −3 dB, typical"),
          kit.svg("path", { d: `M${x} ${box.top}V${box.bottom}`, stroke: "var(--vermilion)", "stroke-width": 1.5 }),
          kit.svg("circle", { cx: x, cy: y, r: 5, fill: "var(--vermilion)", stroke: "none" }));
      },
    }) });
    const time = kit.plot({ label: "The vibration, the sensor samples and the 10 kHz output over 2 ms", height: 230, options: () => {
      const input = [], inputs = [], outputs = [], line = [], from = first / OUT * 1e3;
      for (let i = 0; i <= 600; i++) input.push([i / 600 * SPAN, wave(from - model.DELAY + i / 600 * SPAN)]);
      for (let k = Math.ceil((from - model.DELAY) * IN / 1e3); k / IN * 1e3 <= from - model.DELAY + SPAN; k++) inputs.push([k / IN * 1e3 - from + model.DELAY, wave(k / IN * 1e3)]);
      for (let n = first; (n - first) / OUT * 1e3 <= SPAN + 1e-9; n++) outputs.push([(n - first) / OUT * 1e3, state.filter ? model.output(n, (k) => wave(k / IN * 1e3)) : wave(n / OUT * 1e3 - model.DELAY)]);
      /* Between the outputs: the only sine below 5 kHz through these points. */
      const seen = model.lands(state.hz), w = 2 * Math.PI * seen / 1e3;
      let cc = 0, ss = 0, cs = 0, yc = 0, ys = 0;
      for (const [t, v] of outputs) { const c = Math.cos(w * t), s = Math.sin(w * t); cc += c * c; ss += s * s; cs += c * s; yc += v * c; ys += v * s; }
      const det = cc * ss - cs * cs, a = Math.abs(det) > 1e-6 ? (yc * ss - ys * cs) / det : yc / (cc || 1), b = Math.abs(det) > 1e-6 ? (ys * cc - yc * cs) / det : 0;
      for (let i = 0; i <= 400; i++) { const t = i / 400 * SPAN; line.push([t, a * Math.cos(w * t) + b * Math.sin(w * t)]); }
      return {
        x: { min: 0, max: SPAN, label: "Time, ms (output moved back by the filter delay)", unit: "ms", digits: 2, ticks: [0, .5, 1, 1.5, 2], tick: (v) => kit.number(v, 1) },
        y: { min: -1.25, max: 1.25, label: "Amplitude", digits: 2, ticks: [-1, 0, 1] },
        series: [{ name: "Vibration", colour: "stone", points: input }, { name: "10 kHz output", colour: state.filter ? "blue" : "vermilion", points: line }],
        over: (g, X, Y) => {
          for (const [t, v] of inputs) g.append(kit.svg("circle", { cx: X(t), cy: Y(v), r: 2.5, fill: "var(--mid)", stroke: "none" }));
          for (const [t, v] of outputs) g.append(kit.svg("circle", { cx: X(t), cy: Y(v), r: 4.5, fill: `var(--${state.filter ? "blue" : "vermilion"})`, stroke: "none" }));
        },
      };
    } });
    const facts = kit.facts(), draw = () => {
      const { hz, filter } = state, gain = filter ? model.gain(hz) : 1, at = model.lands(hz), folded = hz > OUT / 2;
      const kept = gain >= .995 ? "unchanged" : gain >= .001 ? `${kit.number(gain * 100, 1)} %` : `below ${gain < 1e-4 ? "0.01" : "0.1"} %`;
      facts.set([["Vibration", kilo(hz), hz > SENSOR ? "above the sensor's own bandwidth" : null],
        ["Amplitude in the 10 kHz data", kept, filter ? `${kit.number(db(gain), 1)} dB` : "no filter", folded && !filter ? "bad" : null],
        folded && gain > .001 ? ["Appears at", kilo(at), "a false line: it folds back at 5 kHz", "bad"] : folded ? ["Appears", "not at all", `without the filter: at ${kilo(at)}`] : ["Appears at", kilo(at), "the true frequency"]]);
      response.draw(); time.draw();
    };
    kit.layout(host, {
      title: "What does the resampler do to a vibration?",
      controls: [kit.slider({ label: "Vibration frequency", min: 100, max: 13000, step: 50, value: state.hz, format: kilo, input: (v) => { state.hz = v; draw(); } }),
        kit.choice({ label: "Low-pass filter", options: [[true, "As built"], [false, "Without"]], value: true, input: (v) => { state.filter = v; draw(); } })],
      picture: [response.element, time.element, kit.legend([["stone", "vibration"], ["mid", "sensor samples, 26.667 kHz", "box"], ["blue", "10 kHz output", "box"]])], results: [facts.element],
      note: "Computed with the 405 filter taps of the firmware for a sine of amplitude 1. The sensor's own low-pass comes before and is not included; its datasheet gives −3 dB at 6.3 kHz (typical, at least 5 kHz). \"Without\" shows plain sampling at 10 kHz, which the firmware never does.",
    });
    draw();
  });
})();
