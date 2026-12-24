/* figure: docs/assets/chain-capture-ring.svg, height 443, middle 615, phone 784
   How long the USB or Wi-Fi side may pause before the capture ring is full. Constants: main/xyz_capture.hpp, docs/firmware/datenpfad-und-verarbeitung.md. */
(() => {
  "use strict";
  const RATE = 26667, SAMPLES = 64, BLOCK_BYTES = 384, BLOCK_MS = SAMPLES / RATE * 1e3;
  const SEEN = [[17, "USB, 1 h"], [51, "TCP"]];                               // highest levels measured, section 3.1 of the page
  const model = {
    BLOCK_MS, SEEN,
    holds: (blocks) => blocks * BLOCK_MS,                                     // ms that the ring bridges
    bytes: (blocks) => blocks * BLOCK_BYTES,
    /* Queued blocks over time: a pause of the sender, then it takes "speed" times the sensor's rate. null after a full ring. */
    level(blocks, pause, speed, t) {
      const peak = pause / BLOCK_MS;
      if (peak >= blocks && t >= blocks * BLOCK_MS) return null;
      return t <= pause ? t / BLOCK_MS : Math.max(0, peak - (t - pause) / BLOCK_MS * (speed - 1));
    },
    recovers: (pause, speed) => pause / (speed - 1),                          // ms after the pause until the ring is empty again
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("capture-ring", (host, kit) => {
    const state = { pause: 2000, speed: 2, blocks: 2048 }, END = 10000, ms = (v) => `${kit.number(v)} ms`;
    const set = (key) => (v) => { state[key] = v; draw(); };
    const plot = kit.plot({ label: "Queued blocks in the capture ring over time", height: 250, options: () => {
      const { blocks, pause, speed } = state, points = [];
      const times = new Set([...Array.from({ length: 201 }, (_, i) => i * END / 200), pause, pause + model.recovers(pause, speed), blocks * BLOCK_MS - .01]);
      for (const t of [...times].filter((t) => t <= END).sort((a, b) => a - b)) points.push([t, model.level(blocks, pause, speed, t)]);
      return {
        x: { min: 0, max: END, label: "Time since the receiver stopped reading, ms", unit: "ms" }, y: { min: 0, max: blocks * 1.12, label: "Queued blocks", unit: "blocks" },
        series: [{ name: "Queued", colour: "blue", points, area: true }],
        over: (g, X, Y, box) => {
          for (const [level, name] of model.SEEN) g.append(kit.svg("path", { d: `M${box.left} ${Y(level)}H${box.right}`, stroke: "var(--soft)", "stroke-dasharray": "2 4" }),
            kit.svg("text", { x: box.right - 4, y: Y(level) - 5, "text-anchor": "end", style: "paint-order:stroke;stroke:var(--paper);stroke-width:4px" }, `highest measured, ${name}: ${level}`));
          g.append(kit.svg("path", { d: `M${box.left} ${Y(blocks)}H${box.right}`, stroke: "var(--alert)", "stroke-width": 1.5, "stroke-dasharray": "6 5" }),
            kit.svg("text", { x: box.right - 4, y: Y(blocks) - 6, "text-anchor": "end", style: "fill:var(--alert)" }, "Ring full, the recording stops"));
        },
      };
    } });
    const facts = kit.facts();
    function draw() {
      const { blocks, pause, speed } = state, limit = model.holds(blocks), lost = pause >= limit;
      facts.set([["Ring bridges", ms(limit), `${blocks} blocks, ${kit.number(model.bytes(blocks) / 1024)} KiB`],
        lost ? ["Recording", `stops after ${ms(limit)}`, "reason dropped_blocks", "bad"] : ["Highest level", `${kit.number(pause / BLOCK_MS)} blocks`, `${kit.number(pause / limit * 100)} % of the ring`],
        lost ? ["Data lost before that", "none", "up to the stop"] : ["Empty again after", ms(model.recovers(pause, speed)), "nothing lost"]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "How long may the receiver pause?",
      controls: [kit.slider({ label: "Pause", min: 0, max: 6000, step: 50, value: state.pause, format: ms, input: set("pause") }),
        kit.slider({ label: "Sending speed after it", min: 1.1, max: 4, step: .1, value: state.speed, format: (v) => `${v.toFixed(1)} × sensor`, input: set("speed") }),
        kit.choice({ label: "Ring", options: [[128, "128 (before)"], [1024, "1024"], [2048, "2048"]], value: state.blocks, input: set("blocks") })],
      picture: [plot.element], results: [facts.element],
      note: "Computed from 64 samples per block at 26,667 Hz. Dotted: the highest levels measured at full rate over USB (2026-12-09) and TCP (2026-12-11). The firmware holds 2048 blocks, before 2026-12-24 it held 128. Over TCP a frame may wait 4 s at most, then the node closes the connection.",
    });
    draw();
  });
})();
