/* figure: docs/assets/chain-leakage.svg, height 583, middle 753, phone 1019
   Window and averaging of the Welch spectrum on a synthetic signal. Sizes and scaling as in main/spectrum.cpp. */
(() => {
  "use strict";
  const N = 4096, HOP = N / 2, RATE = 10000, BIN = RATE / N, FIRST = 370, LAST = 460, WEAK = 430, STRONG = 410, NOISE = .05, MOST = 48;
  /* Spectrum of exp(2 pi i x n / N), n = 0..N-1, at distance x in bins. */
  const ring = (x) => {
    const turn = -Math.PI * x * (N - 1) / N, size = Math.abs(x) < 1e-9 ? N : Math.sin(Math.PI * x) / Math.sin(Math.PI * x / N);
    return [size * Math.cos(turn), size * Math.sin(turn)];
  };
  /* The Hann window is half of the bin minus a quarter of each neighbour. */
  const hann = (at, b) => { const m = at(b), l = at(b - 1), r = at(b + 1); return [.5 * m[0] - .25 * (l[0] + r[0]), .5 * m[1] - .25 * (l[1] + r[1])]; };
  function random(seed) { return () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  /* Bins FIRST-1..LAST+1 of the noise in every segment, once. */
  let noise = null;
  function segments() {
    if (noise) return noise;
    const next = random(7), length = N + (MOST - 1) * HOP, x = new Float64Array(length);
    for (let i = 0; i < length; i += 2) { const r = NOISE * Math.sqrt(-2 * Math.log(1 - next())), p = 2 * Math.PI * next(); x[i] = r * Math.cos(p); if (i + 1 < length) x[i + 1] = r * Math.sin(p); }
    noise = Array.from({ length: MOST }, (_, s) => {
      const bins = [];
      for (let b = FIRST - 1; b <= LAST + 1; b++) {                             // Goertzel: only the bins that are shown
        const w = 2 * Math.PI * b / N, c = 2 * Math.cos(w);
        let a = 0, z = 0;
        for (let i = 0; i < N; i++) { const q = x[s * HOP + i] + c * a - z; z = a; a = q; }
        bins.push([a * Math.cos(w) - z, a * Math.sin(w)]);
      }
      return bins;
    });
    return noise;
  }
  /* Amplitude per bin in m/s^2, as finish() in spectrum.cpp: root of the mean power, over the sum of the window, times 2. */
  function spectrum({ offset = .5, weak = .01, window = true, count = 1, noisy = true }) {
    const lines = [[STRONG + offset, 1], [WEAK, weak]], sum = window ? N / 2 : N, power = new Float64Array(LAST - FIRST + 1), quiet = noisy ? segments() : null;
    for (let s = 0; s < count; s++) {
      const at = (b) => {
        let [re, im] = quiet ? quiet[s][b - FIRST + 1] : [0, 0];
        for (const [f, a] of lines) {                                           // sine: a / 2i times the exponential, its phase moves with the segment
          const [x, y] = ring(b - f), p = 2 * Math.PI * f * s * HOP / N - Math.PI / 2;
          re += a / 2 * (x * Math.cos(p) - y * Math.sin(p)); im += a / 2 * (x * Math.sin(p) + y * Math.cos(p));
        }
        return [re, im];
      };
      for (let b = FIRST; b <= LAST; b++) { const [re, im] = window ? hann(at, b) : at(b); power[b - FIRST] += re * re + im * im; }
    }
    return Array.from(power, (p) => 2 * Math.sqrt(p / count) / sum);
  }
  const model = { N, HOP, RATE, BIN, FIRST, LAST, STRONG, WEAK, NOISE, MOST, spectrum, at: (values, b) => values[b - FIRST] };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("leakage", (host, kit) => {
    const state = { offset: .5, weak: .01, window: true, count: 5 }, set = (key) => (v) => { state[key] = v; draw(); };
    let values = [];
    const plot = kit.plot({ label: "Spectrum around a strong and a weak line", height: 300, options: () => ({
      x: { min: FIRST * BIN, max: LAST * BIN, label: "Frequency, Hz", unit: "Hz", digits: 1, tick: (v) => kit.number(v) },
      y: { min: 1e-4, max: 2, log: true, label: "Amplitude, m/s²", ticks: [1e-4, 1e-3, .01, .1, 1], tick: String, format: (v) => `${v.toPrecision(2)} m/s²` },
      series: [{ name: "Spectrum", colour: state.window ? "blue" : "vermilion", points: values.map((v, i) => [(FIRST + i) * BIN, v]) }],
      over: (g, X, Y) => [[(STRONG + state.offset) * BIN, 1, "strong line"], [WEAK * BIN, state.weak, "weak line"]].forEach(([hz, a, name]) =>
        g.append(kit.svg("path", { d: `M${X(hz) - 7} ${Y(a)}H${X(hz) + 7}`, stroke: "var(--ink)", "stroke-width": 2.5 }), kit.svg("text", { x: X(hz) + 11, y: Y(a) + 4 }, name))),
    }) });
    const facts = kit.facts();
    function draw() {
      values = spectrum(state);
      const near = [...values.slice(WEAK - FIRST - 12, WEAK - FIRST - 4), ...values.slice(WEAK - FIRST + 5, WEAK - FIRST + 13)], floor = Math.max(...near);
      const top = Math.max(...values), line = model.at(values, WEAK), seen = line > 2 * floor;
      facts.set([["Strong line reads", `${kit.number(top, 2)} m/s²`, state.offset % 1 ? "true value 1; it lies between two bins" : "true value 1, on a bin"],
        ["Weak line", seen ? "stands out" : "not clear", `reads ${kit.number(line, 4)}, highest bin beside it ${kit.number(floor, 4)}`, seen ? null : "bad"],
        ["Averaged time", state.count === 1 ? "0.4 s" : state.count === 5 ? "1.2 s" : "10 s", `${state.count} ${state.count === 1 ? "segment" : "segments"}`]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "Can you see the weak line beside the strong one?",
      controls: [kit.choice({ label: "Window", options: [[true, "Hann"], [false, "None"]], value: true, input: set("window") }),
        kit.choice({ label: "Averaged segments", options: [[1, "1"], [5, "5"], [MOST, String(MOST)]], value: 5, input: set("count") }),
        kit.slider({ label: "Strong line, place between two bins", min: 0, max: 1, step: .05, value: .5, format: (v) => `${kit.number((STRONG + v) * BIN, 1)} Hz`, input: set("offset") }),
        kit.slider({ label: "Weak line, amplitude", min: .002, max: .05, step: .001, value: .01, format: (v) => `${kit.number(v, 3)} m/s²`, input: set("weak") })],
      picture: [plot.element], results: [facts.element],
      note: "Synthetic signal: a sine of 1 m/s², a weaker one at 1,049.8 Hz and white noise of 0.05 m/s² RMS. Computed like the firmware: 4096 samples at 10 kHz, half overlap, mean power. The firmware always uses the Hann window and averages 4 or 5 segments per second.",
    });
    draw();
  });
})();
