/* figure: docs/assets/signal-features.svg, height 580, middle 816, phone 1072
   RMS, peak and kurtosis of a synthetic window that the reader changes. Signals: scripts/generate_signal_feature_diagram.py, formulas: main/processing.cpp. */
(() => {
  "use strict";
  const RATE = 10000, SINE_HZ = 50, RING_HZ = 2700, RING_S = .0008, SEED = 12345;
  /* Gaussian values from the generator of the figure, the same sequence as in Python. */
  let noise = null;
  function gauss() {
    if (noise) return noise;
    let state = SEED;
    const uniform = () => { state = (Math.imul(1664525, state) + 1013904223) >>> 0; return (state + .5) / 2 ** 32; };
    noise = new Float64Array(RATE);
    for (let i = 0; i < RATE; i += 2) {
      const r = Math.sqrt(-2 * Math.log(uniform())), a = 2 * Math.PI * uniform();
      noise[i] = r * Math.cos(a); noise[i + 1] = r * Math.sin(a);
    }
    return noise;
  }
  const model = {
    /* The four windows of the figure: name, sine amplitude, noise RMS, impact height in m/s2, impacts per second. */
    SIGNALS: [["Steady tone", .7071, 0, 0, 0], ["Even noise", 0, .5, 0, 0], ["Noise with impacts", 0, .5, 4, 10], ["Twice the noise", 0, 1, 0, 0]],
    FLOORS: { rms: .1, peak: .5, kurtosis: 6 },                               // lowest triggers of the machine preset, main/presets.cpp
    window(sine, rms, impact, perSecond) {
      const y = gauss().map((g, i) => sine * Math.sin(2 * Math.PI * SINE_HZ * i / RATE) + rms * g);
      for (let n = 0; n < perSecond; n++) {
        const start = Math.floor((n + .5) / perSecond * RATE);
        for (let i = start; i < Math.min(RATE, start + 100); i++) y[i] += impact * Math.exp(-(i - start) / RATE / RING_S) * Math.cos(2 * Math.PI * RING_HZ * (i - start) / RATE);
      }
      return y;
    },
    /* Accumulator::finish(): RMS without the mean, largest deviation from the mean, fourth moment over the squared second. */
    features(y) {
      let sum = 0, m2 = 0, m4 = 0, min = Infinity, max = -Infinity;
      for (const v of y) { sum += v; min = Math.min(min, v); max = Math.max(max, v); }
      const n = y.length, mean = sum / n;
      for (const v of y) { const d = (v - mean) ** 2; m2 += d / n; m4 += d * d / n; }
      const rms = Math.sqrt(m2), peak = Math.max(max - mean, mean - min);
      return { rms, peak, crest: peak / rms, kurtosis: m2 > 0 ? m4 / m2 ** 2 : NaN };
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("signal-features", (host, kit) => {
    const state = { sine: 0, noise: .5, impact: 4, rate: 10 }, ms2 = (v) => `${v.toFixed(2)} m/s²`, sliders = {};
    let samples = null;
    const plot = kit.plot({ label: "Acceleration in one window of 1 s", height: 270, options: () => {
      const { rms, peak } = model.features(samples), top = Math.max(2, peak * 1.12);
      return {
        x: { min: 0, max: 1, label: "Time in the window, s", unit: "s", digits: 2 }, y: { min: -top, max: top, label: "Acceleration, m/s²", unit: "m/s²", digits: 1 }, series: [],
        under: (g, X, Y, box) => {
          g.append(kit.svg("rect", { x: box.left, y: Y(rms), width: box.right - box.left, height: Y(-rms) - Y(rms), fill: "var(--ochre)", "fill-opacity": .28 }));
        },
        over: (g, X, Y, box) => {
          let d = "";
          const w = Math.floor(box.right - box.left);
          for (let x = 0; x < w; x++) {
            let low = Infinity, high = -Infinity;
            for (let i = Math.floor(x / w * RATE); i <= Math.min(RATE - 1, Math.floor((x + 1) / w * RATE)); i++) { low = Math.min(low, samples[i]); high = Math.max(high, samples[i]); }
            d += `M${box.left + x + .5} ${Y(high).toFixed(1)}V${(Y(low) + .5).toFixed(1)}`;
          }
          g.append(kit.svg("path", { d, stroke: "var(--blue)", "stroke-width": 1, fill: "none" }));
          for (const at of [rms, -rms]) g.append(kit.svg("path", { d: `M${box.left} ${Y(at)}H${box.right}`, stroke: "var(--paper)", "stroke-width": 5 }),
            kit.svg("path", { d: `M${box.left} ${Y(at)}H${box.right}`, stroke: "var(--ochre)", "stroke-width": 2.5 }));
          for (const s of [1, -1]) g.append(kit.svg("path", { d: `M${box.left} ${Y(s * peak)}H${box.right}`, stroke: "var(--vermilion)", "stroke-width": 1.5, "stroke-dasharray": "6 5" }));
        },
      };
    } });
    const facts = kit.facts();
    function draw() {
      samples = model.window(state.sine, state.noise, state.impact, state.rate);
      const f = model.features(samples), F = model.FLOORS, silent = f.rms === 0;
      facts.set([["RMS", ms2(f.rms), "level of the whole second"], ["Peak", ms2(f.peak), "largest deviation"],
        ["Kurtosis", silent ? "none" : kit.number(f.kurtosis, 1), silent ? "no vibration" : f.kurtosis > F.kurtosis ? "spiky, above the lowest trigger of 6" : f.kurtosis < 2.5 ? "a tone is flatter than noise" : f.kurtosis < 3.3 ? "like noise, about 3" : "some impacts stand out"],
        ["Crest factor", silent ? "none" : kit.number(f.crest, 1), "peak / RMS, not computed by the node"]]);
      plot.draw();
    }
    const start = (v) => { [, state.sine, state.noise, state.impact, state.rate] = model.SIGNALS[v]; for (const key in sliders) sliders[key].value = state[key]; draw(); };
    const slide = (key, label, max, step, format) => sliders[key] = kit.slider({ label, min: 0, max, step, value: state[key], format, input: (v) => { state[key] = v; examples.value = -1; draw(); } });
    const examples = kit.choice({ label: "Example", options: [[0, "Tone"], [1, "Noise"], [2, "Impacts"], [3, "Louder"]], value: 2, input: start });
    kit.layout(host, {
      title: "Change the signal and watch the three features",
      controls: [examples, slide("sine", "Tone, 50 Hz", 3, .01, ms2), slide("noise", "Noise, RMS", 2, .01, ms2), slide("impact", "Height of the impacts", 10, .1, ms2), slide("rate", "Impacts per second", 500, 1, String)],
      picture: [plot.element, kit.legend([["blue", "signal"], ["ochre", "± RMS"], ["vermilion", "± peak", "dash"]])], results: [facts.element],
      note: "Synthetic signal, computed in your browser with the formulas of the firmware. An impact rings at 2.7 kHz and fades within a few milliseconds. Raise the impacts from 10 to 50 and then to 500 per second: the RMS keeps rising, the kurtosis first rises and then falls back towards that of noise.",
    });
    draw();
  });
})();
