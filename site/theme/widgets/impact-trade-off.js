/* figure: docs/firmware/figures/impact-threshold/trade-off-learning-time.svg, height 671, middle 851, phone 1085
   False events against the smallest single impact that is found, options A to D. Numbers: tools/research/impact_threshold/validation_detail.csv and OPTION_C_V2 of figures.py. */
(() => {
  "use strict";
  /* learning time -> option -> spread of the learned impacts -> events in 36 simulated hours and the smallest impact found in 95 % of the
     probes (m/s2) for the periods 3, 5, 8 s and 3.1, 5.3, 8.4 s with jitter. For C' the check run counted all spreads together. */
  const DATA = {
    3600: {
      A: { 33: [2250, 2, 2, 2, 2, 2, 1.5], 50: [2144, 3, 2, 2, 3, 2, 2], 65: [2281, 3, 3, 3, 3, 3, 2] },
      B: { 33: [1, 5, 5, 5, 5, 5, 5], 50: [1, 8, 8, 8, 8, 8, 12], 65: [1, 12, 12, 20, 12, 12, 20] },
      C: { 33: [15, 5, 3, 5, 5, 5, 5], 50: [17, 8, 8, 5, 8, 5, 5], 65: [22, 12, 12, 8, 12, 8, 8] },
      "C'": { all: 131, 33: [null, 3, 3, 3, 3, 3, 3], 50: [null, 5, 5, 5, 5, 5, 5], 65: [null, 8, 8, 8, 8, 8, 8] },
      D: { 33: [226, 3, 3, 3, 3, 3, 3], 50: [270, 5, 5, 3, 5, 5, 3], 65: [269, 5, 5, 5, 5, 5, 5] },
    },
    120: {
      A: { 33: [5045, 2, 1.5, 1.5, 2, 1.5, 1.5], 50: [4857, 2, 2, 2, 2, 2, 1.5], 65: [5301, 3, 2, 1.5, 3, 2, 1.5] },
      B: { 33: [1, 5, 8, 8, 5, 5, 8], 50: [1, 12, 20, 20, 12, 12, 20], 65: [0, 20, 30, 30, 20, 30, 30] },
      C: { 33: [25, 3, 5, 5, 3, 3, 5], 50: [25, 5, 8, 8, 5, 8, 8], 65: [20, 12, 8, 12, 8, 12, 8] },
      "C'": { all: 146, 33: [null, 3, 5, 5, 3, 3, 5], 50: [null, 5, 8, 8, 5, 8, 8], 65: [null, 8, 8, 12, 8, 12, 8] },
      D: { 33: [1304, 2, 3, 2, 3, 2, 2], 50: [1326, 3, 5, 3, 5, 3, 3], 65: [1637, 5, 5, 3, 3, 3, 3] },
    },
  };
  const HOURS = 36, SPREADS = [33, 50, 65], middle = (v) => (v[(v.length - 1) >> 1] + v[v.length >> 1]) / 2;
  const model = {
    DATA, HOURS, QUIET: .4,
    NAMES: { A: "Stage A, today's firmware", B: "Rule B, chosen", C: "z = 3, rejected form", "C'": "z = 3 on rule B", D: "Settings only: 99.9 %, k 10" },
    /* Events per hour and the smallest impact found (lowest, median, highest) of an option for one spread or "all". */
    result(learn, option, spread) {
      const rows = DATA[learn][option], used = spread === "all" ? SPREADS : [spread], found = used.flatMap((s) => rows[s].slice(1)).sort((a, b) => a - b);
      const [events, hours] = rows.all === undefined ? [used.reduce((n, s) => n + rows[s][0], 0), HOURS * used.length] : [rows.all, HOURS * SPREADS.length];
      return { events, hours, rate: events / hours, low: found[0], mid: middle(found), high: found.at(-1) };
    },
    /* The most sensitive option that stays within "limit" events per hour, or null. */
    best(learn, spread, limit) {
      const fit = Object.keys(DATA[learn]).filter((o) => o !== "C" && model.result(learn, o, spread).rate <= limit);
      return fit.sort((a, b) => model.result(learn, a, spread).mid - model.result(learn, b, spread).mid || model.result(learn, a, spread).rate - model.result(learn, b, spread).rate)[0] ?? null;
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("impact-trade-off", (host, kit) => {
    const state = { learn: 3600, spread: "all", limit: -1 }, set = (key) => (v) => { state[key] = v; draw(); };
    const COLOURS = { A: "vermilion", B: "blue", C: "mid", "C'": "teal", D: "violet" }, LEFT = .01;
    const often = (rate) => rate === 0 ? "none" : rate >= 1 ? `${kit.number(rate, rate < 10 ? 1 : 0)} per hour` : rate * 24 >= 1 ? `${kit.number(rate * 24, rate * 24 < 10 ? 1 : 0)} per day` : `${kit.number(rate * 168, 1)} per week`;
    const ms2 = (v) => `${v} m/s²`, limit = () => 10 ** state.limit;
    const plot = kit.plot({ label: "False events per hour against the smallest impact found", height: 340, options: () => ({
      x: { min: LEFT, max: 300, log: true, label: "False events per hour while armed", ticks: [.01, .1, 1, 10, 100], tick: String, format: often },
      y: { min: 1, max: 40, log: true, label: "Smallest single impact found, m/s²", ticks: [1, 2, 5, 10, 20, 40], tick: String }, series: [],
      under: (g, X, Y, box) => g.append(kit.svg("rect", { x: box.left, y: box.top, width: Math.max(0, X(limit()) - box.left), height: box.bottom - box.top, fill: "var(--fill)" }),
        kit.svg("path", { d: `M${X(limit())} ${box.top}V${box.bottom}`, stroke: "var(--ink)", "stroke-width": 1.5, "stroke-dasharray": "6 5" })),
      over: (g, X, Y, box) => {
        const best = model.best(state.learn, state.spread, limit());
        for (const o of Object.keys(COLOURS)) {
          const r = model.result(state.learn, o, state.spread), x = Math.max(box.left + 9, X(Math.max(r.rate, LEFT))), y = Y(r.mid), inside = r.rate <= limit(), left = o === "C" || x > box.right - 40;
          const mark = kit.svg("g", { opacity: inside ? 1 : .7 }, kit.svg("path", { d: `M${x} ${Y(r.low)}V${Y(r.high)}`, stroke: `var(--${COLOURS[o]})`, "stroke-width": 3 }),
            kit.svg("circle", { cx: x, cy: y, r: o === best ? 9 : 6, fill: `var(--${COLOURS[o]})`, stroke: o === best ? "var(--ink)" : "var(--paper)", "stroke-width": 2 }));
          g.append(mark, kit.svg("text", { x: x + (left ? -13 : 13), y: y + 5, "text-anchor": left ? "end" : "start", style: "fill:var(--ink);font-weight:600" }, o));
        }
      } }) });
    const facts = kit.facts();
    function draw() {
      const best = model.best(state.learn, state.spread, limit()), r = best && model.result(state.learn, best, state.spread);
      facts.set(best ? [["Most sensitive within your limit", best, model.NAMES[best]], ["It finds single impacts from", ms2(r.mid), r.low === r.high ? "in all simulated cases" : `${r.low} to ${r.high} m/s², depending on the case`],
        ["Its false events", often(r.rate), `${kit.number(r.events)} in ${r.hours} simulated hours`]]
        : [["Within your limit", "no option", "accept more false events", "bad"], ["Fewest", "B", often(model.result(state.learn, "B", state.spread).rate)]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "How many false events for how much sensitivity?",
      controls: [kit.slider({ label: "False events you accept", min: -2, max: 2.4, step: .1, value: state.limit, format: (v) => `${often(10 ** v)}`, input: set("limit") }),
        kit.choice({ label: "Learning time", options: [[3600, "1 h"], [120, "2 min"]], value: state.learn, input: set("learn") }),
        kit.choice({ label: "How much the learned impacts vary", options: [["all", "All"], [33, "33 %"], [50, "50 %"], [65, "65 %"]], value: state.spread, input: set("spread") })],
      picture: [plot.element, kit.legend(Object.keys(COLOURS).map((o) => [COLOURS[o], `${o} ${model.NAMES[o]}`, "box"]))], results: [facts.element],
      note: "Simulated: a machine that knocks every 3 to 8 s with 1 m/s² on average, three channels instead of the node's nine, so real rates can be up to three times higher. Bars span the simulated cases, the dot is their median. For C' the events are known only for all variations together. On a quiet machine every option finds 0.4 m/s².",
    });
    draw();
  });
})();
