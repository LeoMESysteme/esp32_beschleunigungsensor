/* figure: hardware/v1/verification/speed-levels.svg, height 515, middle 676, phone 878
   Encoder levels against the thresholds of the speed input. Same computation as hardware/v1/verification/speed_levels.py. */
(() => {
  "use strict";
  const RISE = 1.84, FALL = .97;                                               // V at the Schmitt trigger: surely high above, surely low below
  const VBUS_MIN = 4.4, DIODE = .75, PULLUP = 2.2;                             // open collector: USB 5 V at its lowest, D8, R20 in kOhm
  const model = {
    dividers: { low: [22, 100], fitted: [22, 33], htl: [39, 10] },
    encoders: { v3: [2.9, .4], v5: [4, .5], oc: [null, .5], htl: [20, 2] },
    /* Limits at the connector with resistors 1 % off in the unfavourable direction. */
    limits: ([rs, rb]) => ({ low: FALL * (rs * .99 + rb * 1.01) / (rb * 1.01), high: RISE * (rs * 1.01 + rb * .99) / (rb * .99) }),
    pulled: ([rs, rb]) => (VBUS_MIN - DIODE) * (rs + rb) / (rs + rb + PULLUP),   // high level of an open collector
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("speed-levels", (host, kit) => {
    const state = { encoder: "v3", divider: "fitted", high: 2.9, low: .4 }, volt = (v) => `${kit.number(v, 2)} V`;
    const highs = kit.slider({ label: "Lowest high level", min: 1, max: 30, step: .1, value: state.high, format: (v) => `${kit.number(v, 1)} V`, input: (v) => { state.high = v; own(); } });
    const lows = kit.slider({ label: "Highest low level", min: 0, max: 6, step: .1, value: state.low, format: (v) => `${kit.number(v, 1)} V`, input: (v) => { state.low = v; own(); } });
    const type = kit.choice({ label: "Encoder", options: [["v3", "3.3 V"], ["v5", "5 V"], ["oc", "Open collector"], ["htl", "24 V HTL"]], value: state.encoder, input: (v) => { state.encoder = v; load(); draw(); } });
    const divider = kit.choice({ label: "Divider", options: [["low", "22k / 100k"], ["fitted", "22k / 33k"], ["htl", "39k / 10k"]], value: state.divider, input: (v) => { state.divider = v; load(); draw(); } });
    /* The high level of an open collector depends on the divider; own levels stay as they are. */
    function load() {
      const levels = model.encoders[state.encoder];
      if (!levels) return;
      state.high = levels[0] ?? model.pulled(model.dividers[state.divider]); state.low = levels[1];
      highs.value = state.high; lows.value = state.low;
    }
    function own() { state.encoder = type.value = "own"; draw(); }
    const plot = kit.plot({ label: "Encoder signal at P1 and the band in which the input may read either way", height: 250, options: () => {
      const { low, high } = model.limits(model.dividers[state.divider]), { high: top, low: bottom } = state, points = [];
      for (let k = 0; k < 2; k++) points.push([k, bottom], [k + .22, bottom], [k + .28, top], [k + .72, top], [k + .78, bottom], [k + 1, bottom]);
      points.push([3.4, bottom]);
      return {
        x: { min: 0, max: 3.4, label: "Pulses of the encoder", digits: 1, ticks: [0, 1, 2, 3], tick: String }, y: { min: 0, max: Math.max(top, high) * 1.15, label: "Voltage at P1, V", unit: "V", digits: 2 },
        series: [{ name: "Encoder", colour: "blue", points }],
        under: (g, X, Y, box) => g.append(kit.svg("rect", { x: box.left, y: Y(high), width: box.right - box.left, height: Y(low) - Y(high), fill: "var(--mid)", "fill-opacity": .28 })),
        over: (g, X, Y, box) => {
          const line = (v, text, up) => g.append(kit.svg("path", { d: `M${box.left} ${Y(v)}H${box.right}`, stroke: "var(--soft)", "stroke-dasharray": "5 4" }),
            kit.svg("text", { x: box.right - 4, y: Y(v) + (up ? -6 : 15), "text-anchor": "end", style: "fill:var(--ink)" }, text));
          line(high, `Reads high above ${volt(high)}`, true); line(low, `Reads low below ${volt(low)}`, false);
        },
      };
    } });
    const facts = kit.facts();
    function draw() {
      const { low, high } = model.limits(model.dividers[state.divider]), up = state.high - high, down = low - state.low, fits = up >= 0 && down >= 0;
      const row = (name, v) => [name, v >= 0 ? `${volt(v)} to spare` : `${volt(-v)} missing`, null, v >= 0 ? null : "bad"];
      facts.set([["Result", fits ? "Every pulse is read" : "Pulses can get lost", "in the worst case of parts and temperature", fits ? null : "bad"], row("High level", up), row("Low level", down)]);
      plot.draw();
    }
    kit.layout(host, {
      title: "Does my encoder fit the speed input?",
      controls: [type, highs, lows, divider], picture: [plot.element], results: [facts.element],
      note: "Computed for −40 to 85 °C, 1 % resistors and exactly 3.3 V supply. The thresholds at 3.3 V are interpolated from the datasheet, the levels of the encoder types are assumed, and nothing is measured. Rev A has 22k / 33k fitted. An open collector also needs R20 to R22, D8 and D9, which are not fitted.",
    });
    draw();
  });
})();
