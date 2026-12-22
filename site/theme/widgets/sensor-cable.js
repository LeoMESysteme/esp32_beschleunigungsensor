/* figure: hardware/v1/verification/si/figures/cable-margin.svg, height 663, middle 765, phone 1073
   SPI read margin and overshoot over the external sensor cable. Values: hardware/v1/verification/si/out/cable-sweep.json. */
(() => {
  "use strict";
  /* Simulated: delay to the sensor (ns) and overshoot there (V) for every resistor over LENGTHS, and the way back to the ESP32-S3 (ns). */
  const LENGTHS = [100, 200, 300, 400, 500, 750, 1000], OHMS = [22, 33, 47, 68, 82, 100, 120];
  const MISO = [2.806, 3.33, 3.912, 4.416, 4.916, 6.168, 7.42];
  const SCK = { 22: [1.733, 2.251, 2.751, 3.251, 3.751, 5.001, 6.253], 33: [1.809, 2.333, 2.833, 3.333, 3.833, 5.085, 6.335], 47: [1.913, 2.445, 2.945, 3.445, 3.945, 5.197, 6.447], 68: [2.097, 2.639, 3.139, 3.639, 4.139, 5.391, 6.641], 82: [2.259, 2.791, 3.291, 3.791, 4.293, 5.543, 6.793], 100: [2.553, 3.013, 3.517, 4.019, 4.519, 5.769, 7.021], 120: [3.823, 3.297, 3.869, 4.369, 4.871, 6.123, 7.375] };
  const NOMINAL = { 22: [.629, .951, 1.033, 1.052, 1.054, 1.054, 1.054], 33: [.321, .651, .741, .758, .761, .762, .761], 47: [.074, .324, .42, .438, .441, .442, .441], 68: [.011, .066, .096, .113, .117, .118, .111], 82: [.004, .027, .063, .086, .093, .095, .092], 100: [.002, .011, .019, .034, .041, .038, .037], 120: [.002, .009, .014, .023, .027, -.028, -.047] };
  const FAST = { 22: [1.677, 1.707, 1.721, 1.74, 1.737, 1.736, 1.734], 33: [1.222, 1.325, 1.348, 1.36, 1.359, 1.359, 1.358], 47: [.751, .914, .945, .954, .954, .953, .953], 68: [.204, .418, .455, .462, .463, .463, .462], 82: [.124, .192, .205, .207, .208, .208, .208], 100: [.062, .14, .175, .182, .183, .183, .184], 120: [.036, .051, .101, .113, .116, .116, .117] };
  const SENSOR = 50, WORST = 35, LIMIT = .3;                                   // ns, ns, V
  const model = {
    LENGTHS, OHMS, SENSOR, WORST, LIMIT,
    /* Value of a column at a cable length, on the straight line between two simulated lengths. */
    at(column, mm) {
      const i = Math.min(LENGTHS.length - 2, Math.max(0, LENGTHS.findIndex((l) => l >= mm) - 1)), t = (mm - LENGTHS[i]) / (LENGTHS[i + 1] - LENGTHS[i]);
      return column[i] + t * (column[i + 1] - column[i]);
    },
    used: (mm, ohm, slow) => model.at(SCK[ohm], mm) + SENSOR + model.at(MISO, mm) + (slow ? WORST : 0),
    margin: (mm, ohm, mhz, slow) => 500 / mhz - model.used(mm, ohm, slow),
    clock: (mm, ohm, slow) => 500 / model.used(mm, ohm, slow),                 // MHz without any margin left
    over: (mm, ohm, fast) => Math.max(0, model.at((fast ? FAST : NOMINAL)[ohm], mm)),
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("sensor-cable", (host, kit) => {
    const state = { mm: 300, ohm: 82, mhz: 5 }, set = (key) => (v) => { state[key] = v; draw(); };
    const ns = (v) => `${kit.number(v, 1)} ns`, volt = (v) => `${kit.number(v, 2)} V`;
    const limits = kit.plot({ label: "Highest SPI clock over the cable length", height: 215, options: () => {
      const line = (slow) => LENGTHS.map((l) => [l, model.clock(l, state.ohm, slow)]);
      return {
        x: { min: 100, max: 1000, label: "Cable length, mm", unit: "mm" }, y: { min: 0, max: 12, label: "Clock, MHz", unit: "MHz", digits: 1 },
        series: [{ name: "Limit, ESP32-S3 adds 0 ns", colour: "blue", points: line(false) }, { name: "Limit, ESP32-S3 adds 35 ns", colour: "vermilion", points: line(true) }],
        over: (g, X, Y, box) => {
          const ok = model.margin(state.mm, state.ohm, state.mhz, true) >= 0;
          g.append(kit.svg("path", { d: `M${box.left} ${Y(state.mhz)}H${X(state.mm)}V${box.bottom}`, fill: "none", stroke: "var(--soft)", "stroke-dasharray": "5 4" }),
            kit.svg("circle", { cx: X(state.mm), cy: Y(state.mhz), r: 6, fill: ok ? "var(--ink)" : "var(--alert)" }),
            kit.svg("text", { x: X(state.mm) + (state.mm > 700 ? -10 : 10), y: Y(state.mhz) + 18, "text-anchor": state.mm > 700 ? "end" : "start", style: `fill:var(--${ok ? "ink" : "alert"})` }, "your setting"));
        },
      };
    } });
    const swing = kit.plot({ label: "Overshoot at the sensor over the series resistor", height: 185, options: () => ({
      x: { min: 20, max: 120, label: "Series resistor, Ω", unit: "Ω" }, y: { min: 0, max: 1.8, label: "Overshoot, V", unit: "V", digits: 2 },
      series: [{ name: "Fast driver", colour: "vermilion", points: OHMS.map((r) => [r, model.over(state.mm, r, true)]) }, { name: "Default driver", colour: "blue", points: OHMS.map((r) => [r, model.over(state.mm, r, false)]) }],
      over: (g, X, Y, box) => g.append(kit.svg("path", { d: `M${box.left} ${Y(LIMIT)}H${box.right}`, stroke: "var(--alert)", "stroke-width": 1.5, "stroke-dasharray": "6 5" }),
        kit.svg("text", box.width < 480 ? { x: box.right - 4, y: Y(LIMIT) - 7, "text-anchor": "end", style: "fill:var(--alert)" } : { x: box.left + 6, y: Y(LIMIT) + 15, style: "fill:var(--alert)" }, box.width < 480 ? "limit 0.3 V" : "Limit of the sensor, 0.3 V"),
        kit.svg("path", { d: `M${X(state.ohm)} ${box.top}V${box.bottom}`, stroke: "var(--soft)", "stroke-dasharray": "5 4" })),
    }) });
    const facts = kit.facts();
    function draw() {
      const { mm, ohm, mhz } = state, worst = model.margin(mm, ohm, mhz, true), best = model.margin(mm, ohm, mhz, false), over = model.over(mm, ohm, true);
      facts.set([["Read margin, slowest case", ns(worst), `half a clock period is ${ns(500 / mhz)}`, worst < 0 ? "bad" : null],
        ["Read margin, fastest case", ns(best), "ESP32-S3 adds no delay", best < 0 ? "bad" : null],
        ["Overshoot, fast driver", volt(over), `${volt(model.over(mm, ohm, false))} with the default driver`, over > LIMIT ? "bad" : null]]);
      limits.draw(); swing.draw();
    }
    kit.layout(host, {
      title: "How fast can SPI run over the sensor cable?",
      controls: [kit.slider({ label: "Cable length", min: 100, max: 1000, step: 10, value: state.mm, format: (v) => `${kit.number(v)} mm`, input: set("mm") }),
        kit.slider({ label: "SPI clock", min: 1, max: 10, step: .5, value: state.mhz, format: (v) => `${kit.number(v, 1)} MHz`, input: set("mhz") }),
        kit.choice({ label: "Series resistor, Ω", options: [33, 47, 68, 82, 100].map((r) => [r, String(r)]), value: state.ohm, input: set("ohm") }),
        kit.legend([["blue", "ESP32-S3 adds 0 ns, or default driver"], ["vermilion", "ESP32-S3 adds 35 ns, or fast driver"]])],
      picture: [limits.element, swing.element], results: [facts.element],
      note: "Simulated with the routed copper of Rev A and an assumed cable of 100 Ω and 5 ps/mm. The driver strengths and the 35 ns are assumptions. Nothing is measured. Rev A plans at most 300 mm and has 82 Ω fitted.",
    });
    draw();
  });
})();
