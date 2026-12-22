/* figure: docs/assets/interfaces/preset-triggers.svg, height 644, middle 796, phone 973
   Trigger level of every preset for the same vibration. DATA is written by scripts/generate_interface_diagrams.py from main/presets.cpp. */
(() => {
  "use strict";
  const DATA = [{"name":"machine","range":2,"k":3.0,"floor":[0.1,0.5,6.0],"learn":3600,"pre":2,"post":2,"max":30,"drop":true,"horizon":3600,"quantile":0.99,"spectrum":1},{"name":"rail-carbody","range":8,"k":4.0,"floor":[0.3,2.0,8.0],"learn":7200,"pre":5,"post":5,"max":60,"drop":false,"horizon":86400,"quantile":0.995,"spectrum":10},{"name":"rail-bogie","range":16,"k":4.0,"floor":[1.0,10.0,10.0],"learn":7200,"pre":3,"post":3,"max":60,"drop":false,"horizon":86400,"quantile":0.995,"spectrum":5},{"name":"rail-axlebox","range":16,"k":5.0,"floor":[3.0,50.0,12.0],"learn":7200,"pre":2,"post":2,"max":30,"drop":false,"horizon":86400,"quantile":0.999,"spectrum":1}];
  const G = 9.80665, OFF_FLOOR = .8;                                          // monitor::off_floor_ratio
  const model = {
    presets: DATA,
    /* Formulas of update_thresholds() in main/monitor.cpp. level = hi, spread = share of hi. */
    trigger: (p, feature, level, share) => Math.max(level + p.k * share * level, p.floor[feature]),
    end: (p, feature, level, share) => Math.max(level + p.k / 2 * share * level, OFF_FLOOR * p.floor[feature]),
    clip: (p) => p.range * G,                                                 // m/s², largest peak the range can show
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  const COLOUR = { machine: "blue", "rail-carbody": "teal", "rail-bogie": "ochre", "rail-axlebox": "vermilion" };
  const AXES = [{ name: "RMS", unit: "m/s²", x: [.01, 50], y: [.05, 200], level: .3 }, { name: "Peak", unit: "m/s²", x: [.03, 200], y: [.3, 300], level: 2 }, { name: "Kurtosis", unit: "", x: [1.5, 50], y: [3, 200], level: 3.5 }];
  Widget("preset-compare", (host, kit) => {
    const state = { feature: 1, at: 0, share: .1 };
    const axis = () => AXES[state.feature], level = () => axis().x[0] * (axis().x[1] / axis().x[0]) ** state.at;
    const place = (v) => Math.log(v / axis().x[0]) / Math.log(axis().x[1] / axis().x[0]);
    const text = (v) => `${String(+v.toPrecision(v < 1 ? 2 : 3))}${axis().unit ? " " + axis().unit : ""}`;
    state.at = place(axis().level);
    const plot = kit.plot({ label: "Trigger level against the normal level of the channel", height: 300, options: () => {
      const { feature, share } = state, a = axis(), points = (p) => Array.from({ length: 121 }, (_, i) => {
        const x = a.x[0] * (a.x[1] / a.x[0]) ** (i / 120), y = model.trigger(p, feature, x, share);
        return [x, feature === 1 && y > model.clip(p) ? null : y];
      });
      return {
        x: { min: a.x[0], max: a.x[1], log: true, label: `Normal level hi of the channel${a.unit ? ", " + a.unit : ""}`, format: text, tick: String },
        y: { min: a.y[0], max: a.y[1], log: true, label: `Trigger${a.unit ? ", " + a.unit : ""}`, format: text, tick: String },
        series: model.presets.map((p) => ({ name: p.name, colour: COLOUR[p.name], points: points(p) })),
        under: (g, X, Y, box) => g.append(kit.svg("path", { d: `M${X(level())} ${box.top}V${box.bottom}`, stroke: "var(--ink)", "stroke-dasharray": "3 4", fill: "none" })),
      };
    } });
    const facts = kit.facts();
    Object.assign(facts.element.firstChild.style, { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gridAutoRows: "1fr" });   // same height for every state
    const slide = kit.slider({ label: "Normal level", min: 0, max: 1, step: .005, value: state.at, format: () => text(level()), input: (v) => { state.at = v; slide.value = v; draw(); } });
    function draw() {
      const hi = level();
      facts.set(model.presets.map((p) => {
        const on = model.trigger(p, state.feature, hi, state.share), lost = state.feature === 1 && on > model.clip(p);
        const floor = on === p.floor[state.feature];
        return [p.name, lost ? "no trigger" : text(on), lost ? `±${p.range} g clips at ${kit.number(model.clip(p))} m/s²`
          : `${kit.number(on / hi, 1)} × normal, ${floor ? "the floor decides" : `k = ${p.k} decides`}. Ends at ${text(model.end(p, state.feature, hi, state.share))}`, lost ? "bad" : null];
      }));
      plot.draw();
    }
    kit.layout(host, {
      title: "The same vibration under every preset",
      controls: [kit.choice({ label: "Feature", options: AXES.map((a, i) => [i, a.name]), value: 1, input: (v) => { state.feature = v; state.at = place(axis().level); slide.value = state.at; draw(); } }), slide,
        kit.slider({ label: "Spread", min: 1, max: 40, value: 10, format: (v) => `${v} % of normal`, input: (v) => { state.share = v / 100; draw(); } })],
      picture: [kit.legend(model.presets.map((p) => [COLOUR[p.name], p.name])), plot.element], results: [facts.element],
      note: "Computed with the formulas of the firmware from main/presets.cpp. Level and spread are your assumption; the node learns them from the machine. Lines of the peak feature end where the range clips. On the axis that carries gravity this happens up to 1 g earlier.",
    });
    draw();
  });
})();
