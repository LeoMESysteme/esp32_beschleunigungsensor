/* figure: docs/firmware/figures/order-analysis/speed-error.svg, height 730, middle 919, phone 1206
   Where the lines of the four parts land when the speed, the slip or the geometry is not what the node assumes, and what a wrong speed did to
   real recordings. DATA is written by tools/research/order_analysis/score_figures.py: curve = [error %, races named, the same with the notch,
   of, healthy accused, the same with the notch, of]; ottawa = order of the strongest line in the outer race records. */
(() => {
  "use strict";
  const DATA = {"curve":[[-2.0,76,70,80,13,13,40],[-1.0,78,66,80,15,15,40],[-0.5,78,78,80,17,0,40],[-0.2,77,77,80,13,0,40],[-0.1,75,75,80,20,0,40],[-0.05,75,75,80,21,0,40],[0.0,73,73,80,18,0,40],[0.05,76,76,80,13,0,40],[0.1,77,77,80,18,0,40],[0.2,77,77,80,21,0,40],[0.5,78,78,80,20,2,40],[1.0,74,65,80,19,19,40],[2.0,76,51,80,26,26,40]],"ottawa":{"O, profile A, 1":3.332,"O, profile A, 2":3.388,"O, profile A, 3":3.338,"O, profile B, 3":3.451,"O, profile C, 1":3.412,"O, profile C, 2":3.372,"O, profile C, 3":3.417,"O, profile D, 1":3.45,"O, profile D, 2":3.447,"O, profile D, 3":3.453}};
  const TOLERANCE = .025;                                                         // analysis.contrast()
  const BEARINGS = { study: { balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 }, "6203": { balls: 8, ball_mm: 6.747, pitch_mm: 28.5, angle_deg: 0 }, ER16K: { balls: 9, ball_mm: 7.94, pitch_mm: 38.52, angle_deg: 0 } };
  const model = {
    BEARINGS, TOLERANCE, curve: DATA.curve, ottawa: DATA.ottawa,
    orders({ balls, ball_mm, pitch_mm, angle_deg }) {
      const a = ball_mm / pitch_mm * Math.cos(angle_deg * Math.PI / 180);
      return { BPFO: balls / 2 * (1 - a), BPFI: balls / 2 * (1 + a), BSF: pitch_mm / (2 * ball_mm) * (1 - a * a), FTF: (1 - a) / 2 };
    },
    /* Expected order and the order at which the line appears. speed: error of the assumed speed; slip: the cage runs
       faster or slower than pure rolling asks, so fewer balls pass the outer race and more the inner one; angle: real contact angle. */
    lines(bearing, { speed = 0, slip = 0, angle = 0 }) {
      const expected = model.orders(BEARINGS[bearing]), real = model.orders({ ...BEARINGS[bearing], angle_deg: angle });
      real.FTF *= 1 + slip;
      real.BPFO *= 1 + slip;
      real.BPFI = BEARINGS[bearing].balls - real.BPFO;
      return Object.fromEntries(Object.keys(expected).map((k) => {
        const seen = real[k] / (1 + speed), off = seen / expected[k] - 1;
        return [k, { expected: expected[k], seen, off, inside: Math.abs(off) <= TOLERANCE + 1e-12 }];
      }));
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("bearing-tolerance", (host, kit) => {
    const { el, svg, number } = kit, state = { bearing: "study", speed: .01, slip: 0, angle: 0, ottawa: false };
    const PARTS = { FTF: ["Cage", "violet"], BSF: ["Rolling element", "teal"], BPFO: ["Outer race", "blue"], BPFI: ["Inner race", "vermilion"] };
    const signed = (v, digits = 1) => `${v > 0 ? "+" : ""}${number(v, digits)} %`;
    const window_ = kit.plot({ label: "Deviation of the lines from their expected order", height: 230, options: () => {
      const found = model.lines(state.bearing, state), keys = Object.keys(PARTS);
      return { x: { min: -8, max: 8, label: "Line against its expected order, %", unit: "%", digits: 1, tick: (v) => number(v), ticks: [-8, -6, -4, -2, 0, 2, 4, 6, 8] }, y: { min: 0, max: 4, label: "", ticks: [] }, series: [],
        under: (g, X, _, box) => g.append(svg("rect", { x: X(-2.5), y: box.top, width: X(2.5) - X(-2.5), height: box.bottom - box.top, fill: "var(--fill)", stroke: "none" })),
        over: (g, X, Y, box) => {
          keys.forEach((k, i) => {
            const y = Y(3.5 - i), { off, inside, seen, expected } = found[k], x = X(kit.clamp(off * 100, -8, 8)), right = off < .02;
            g.append(svg("path", { d: `M${X(0)} ${y}H${x}`, stroke: `var(--${PARTS[k][1]})`, "stroke-width": 2 }), svg("circle", { cx: x, cy: y, r: 6, fill: inside ? `var(--${PARTS[k][1]})` : "var(--paper)", stroke: `var(--${PARTS[k][1]})`, "stroke-width": 2 }),
              svg("text", { x: box.left + 2, y: y - 13, class: "name", style: "paint-order:stroke;stroke:var(--paper);stroke-width:3px" }, `${PARTS[k][0]}, expected ${number(expected, 3)}, found at ${number(seen, 3)}`));
          });
          g.append(svg("path", { d: `M${X(0)} ${box.top}V${box.bottom}`, stroke: "var(--soft)", "stroke-dasharray": "3 4" }), svg("text", { x: X(2.5) + 5, y: box.bottom - (found.BPFI.off > .02 ? 8 + (box.bottom - box.top) / 4 : 8) }, "searched ±2.5 %"));
        } };
    } });
    const effect = kit.plot({ label: "Measured effect of a wrong speed", height: 220, options: () => ({
      x: { min: -2, max: 2, label: "Error of the speed, %", unit: "%", digits: 2, tick: (v) => number(v), ticks: [-2, -1, 0, 1, 2] }, y: { min: 0, max: 100, label: "Recordings, %", unit: "%" },
      series: [["race named", "blue", 1, 3, false], ["race named, whole orders masked", "blue", 2, 3, true], ["healthy accused", "vermilion", 4, 6, false], ["healthy accused, whole orders masked", "vermilion", 5, 6, true]]
        .map(([name, colour, hit, of, dash]) => ({ name, colour, dash, points: DATA.curve.map((r) => [r[0], 100 * r[hit] / r[of]]) })),
      over: (g, X, _, box) => Math.abs(state.speed) <= .02 && g.append(svg("path", { d: `M${X(state.speed * 100)} ${box.top}V${box.bottom}`, stroke: "var(--ink)", "stroke-width": 1.5, "stroke-dasharray": "6 5" })),
    }) });
    const facts = kit.facts(), words = el("p", { "aria-live": "polite", style: "font-size:15px;margin:10px 0 14px" });
    function draw() {
      const found = Object.entries(model.lines(state.bearing, state)), out = found.filter(([, v]) => !v.inside).map(([k]) => PARTS[k][0].toLowerCase());
      window_.draw();
      effect.draw();
      words.textContent = state.ottawa ? "Median of ten recordings: the outer race line lies 4.4 % too low, and all were missed. The slipping cage is the probable cause. The inner race recordings, of another bearing, show no such shift." : out.length === 4 ? "Every line lies outside its window. The rules cannot find any damage." : out.length ? `Outside the window: ${out.join(", ")}. Damage there is missed or taken for another part.` : "All four lines lie inside their windows.";
    }
    const slide = (key, label, min, max, step, format, share = 1) => kit.slider({ label, min, max, step, value: state[key] / share, format, input: (v) => { state[key] = v * share; state.ottawa = false; draw(); } });
    const sliders = [slide("speed", "Speed set too high by", -5, 5, .1, (v) => signed(v), .01), slide("slip", "Cage speed off by", -7, 3, .1, (v) => signed(v), .01), slide("angle", "Real contact angle", 0, 40, 1, (v) => `${v}°`)];
    const bearing = kit.choice({ label: "Bearing", options: [["study", "Study"], ["6203", "6203"], ["ER16K", "ER16K"]], value: state.bearing, input: (v) => { state.bearing = v; state.ottawa = false; draw(); } });
    const preset = (text, values) => el("button", { type: "button", class: "plain", style: "margin:0 0 10px;text-align:left;justify-self:start", click: () => {
      Object.assign(state, { bearing: "study", speed: 0, slip: 0, angle: 0, ottawa: false }, values);
      bearing.value = state.bearing;
      [state.speed * 100, state.slip * 100, state.angle].forEach((v, i) => { sliders[i].value = v; });
      draw();
    } }, text);
    const middle = Object.values(DATA.ottawa).sort((a, b) => a - b)[Object.keys(DATA.ottawa).length >> 1];
    kit.layout(host, {
      title: "How far may speed and geometry be off?",
      controls: [bearing, ...sliders, preset("Show a missed fault: Ottawa outer race", { bearing: "ER16K", slip: middle / model.orders(BEARINGS.ER16K).BPFO - 1, ottawa: true }), preset("Reset", {})],
      picture: [window_.element, words, el("p", { style: "font:600 15px var(--din);margin:0 0 6px" }, "What a wrong speed did to 120 Paderborn recordings"),
        kit.legend([["blue", "damaged race named"], ["vermilion", "healthy bearing accused"], ["mid", "dashed: whole orders masked", "dash"]]), effect.element],
      note: "Top: computed from the geometry; the node assumes a contact angle of 0°; the spin of the balls under slip is not known and left unchanged. Bottom: real recordings of the held-out half, evaluated again with a wrong speed (Paderborn, CC BY-NC 4.0, non-commercial).",
    });
    draw();
  });
})();
