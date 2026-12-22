/* figure: docs/assets/interfaces/data-rate.svg, height 588, middle 732, phone 971
   Average data rate of the output modes. DATA (bytes per second, per spectrum or per event) is written by scripts/generate_interface_diagrams.py. */
(() => {
  "use strict";
  const DATA = {"RAW":174583.333,"SPECTRUM":25065,"STATS":115,"Band group":898,"Event raw, stored":60700.0,"Event raw, live":74583.333,"EVENT":142,"GSVmulti":350};
  const PRE = 2;                                                              // default seconds before the trigger, main/monitor.cpp
  const model = {
    data: DATA,
    clip: (seconds) => Math.min(PRE, seconds) * DATA["Event raw, stored"] + Math.max(seconds - PRE, 0) * DATA["Event raw, live"] + DATA.EVENT,
    /* Average bytes per second. */
    rate(mode, events, seconds, interval) {
      if (mode === "gsvmulti") return DATA.GSVmulti;
      const base = DATA.STATS + DATA["Band group"] + (mode === "full" ? DATA.RAW + (interval ? DATA.SPECTRUM / interval : 0) : 0);
      return base + events / 3600 * model.clip(seconds);
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("data-rate", (host, kit) => {
    const state = { events: 6, seconds: 10, interval: 1 };
    const set = (key) => (v) => { state[key] = v; draw(); };
    const rate = (mode, events = state.events) => model.rate(mode, events, state.seconds, state.interval);
    const size = (v) => { const [u, d] = v >= 1e9 ? ["GB", 1e9] : v >= 1e6 ? ["MB", 1e6] : ["kB", 1e3]; return `${kit.number(v / d, v / d < 10 ? 2 : v / d < 100 ? 1 : 0)} ${u}`; };
    const LINES = [["full", "Full rate", "blue"], ["monitoring", "Monitoring", "vermilion"], ["gsvmulti", "GSVmulti text", "teal"]];
    const plot = kit.plot({ label: "Average data rate against events per hour", height: 280, options: () => ({
      x: { min: 0, max: 60, label: "Events per hour", format: (v) => `${kit.number(v)} events per hour`, tick: String },
      y: { min: .2, max: 400, log: true, label: "Average, kB/s", format: (v) => `${size(v * 1000)}/s`, tick: String },
      series: LINES.map(([mode, name, colour]) => ({ name, colour, points: Array.from({ length: 121 }, (_, i) => [i / 2, rate(mode, i / 2) / 1000]) })),
      under: (g, X, Y, box) => g.append(kit.svg("path", { d: `M${X(state.events)} ${box.top}V${box.bottom}`, stroke: "var(--ink)", "stroke-dasharray": "3 4", fill: "none" })),
    }) });
    const facts = kit.facts();
    function draw() {
      const share = state.events / 3600 * model.clip(state.seconds) / rate("monitoring");
      facts.set([...LINES.map(([mode, name]) => [name, `${size(rate(mode))}/s`, `${size(rate(mode) * 3600)} per hour, ${size(rate(mode) * 86400)} per day`]),
        ["Events in monitoring", `${kit.number(share * 100)} %`, `of the data, ${size(model.clip(state.seconds))} per event`]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "How much data does the node send?",
      controls: [kit.slider({ label: "Events per hour", min: 0, max: 60, value: state.events, input: set("events") }),
        kit.slider({ label: "Raw data per event", min: 5, max: 60, value: state.seconds, format: (v) => `${v} s`, input: set("seconds") }),
        kit.slider({ label: "Spectrum interval", min: 0, max: 30, value: state.interval, format: (v) => v ? `${v} s` : "off", input: set("interval") })],
      picture: [kit.legend(LINES.map(([, name, colour]) => [colour, name])), plot.element], results: [facts.element],
      note: "Computed from the frame sizes at the nominal sensor rate, the same for USB and TCP, without the headers of USB, TCP and Wi-Fi. Measured without events: 1.01 kB/s in monitoring, 201 kB/s at full rate. The spectrum interval matters at full rate only.",
    });
    draw();
  });
})();
