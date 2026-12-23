/* figure: docs/assets/band-thresholds.svg, height 641, middle 918, phone 1162
   The learned band of one channel over ten minutes, with the rule of main/monitor.cpp. tests/test_learned_band_widget.py compares it with scripts/events.py. */
(() => {
  "use strict";
  const WINDOWS = 600, SIGMA = 1.4826, MIN_LEARNED = 30, EVERY = 10, DELAY = 2;   // main/monitor.hpp
  const FLOOR = .1, POST = 2, MAX = 30, HORIZON = 3600, Q = .99;                   // preset machine, X RMS
  const CENTRE = .326, SWING = .021, NOISE = .016, FROM = 400;                     // level of scripts/generate_band_diagram.py; the change starts after 400 s
  /* numpy "linear" quantile of sorted values. */
  function quantile(sorted, q) {
    const at = (sorted.length - 1) * q, i = Math.floor(at);
    return i + 1 < sorted.length ? sorted[i] + (at - i) * (sorted[i + 1] - sorted[i]) : sorted[i];
  }
  const model = {
    WINDOWS, FROM, FLOOR, SIGMA, MIN_LEARNED, EVERY, DELAY, POST, MAX, HORIZON, Q,
    stats(values) {
      const sorted = Float64Array.from(values).sort(), centre = quantile(sorted, .5), away = sorted.map((v) => Math.abs(v - centre)).sort();
      return { centre, spread: SIGMA * quantile(away, .5), lo: quantile(sorted, 1 - Q), hi: quantile(sorted, Q) };
    },
    /* update_thresholds(): the four lines from a band. */
    lines({ centre, spread, lo, hi }, k) {
      const margin = k * spread, drops = centre >= FLOOR;
      return { on: Math.max(hi + margin, FLOOR), off: Math.max(hi + margin / 2, .8 * FLOOR), dropOn: drops ? lo - margin : -Infinity, dropOff: drops ? lo - margin / 2 : -Infinity };
    },
    /* One RMS value per second: a load cycle of 47 s with small noise, and after FROM what the reader chose, by "size" (0.4 = 40 %). */
    level(what, size) {
      let state = 12345;
      return Array.from({ length: WINDOWS }, (_, i) => {
        state = (1103515245n * BigInt(state) + 12345n) % 2147483648n;
        const v = CENTRE + SWING * Math.sin(2 * Math.PI * i / 47) + (Number(state) / 2147483648 - .5) * NOISE, on = i >= FROM;
        if (what === "knock") return on && (i - FROM) % 60 < 3 ? v * (1 + size) : v;
        if (what === "step") return on ? v * (1 + size) : v;
        if (what === "growth") return v * (1 + size * i / WINDOWS);
        return on && i < FROM + 60 ? v * Math.max(0, 1 - size) : v;                // "stop"
      });
    },
    /* monitor::window() for one channel: learn, arm, judge, hold during an event, recompute after every 10 learned windows. */
    run(values, { learn, k, fixed }) {
      const set = [], rows = [], events = [], target = Math.max(learn, MIN_LEARNED), limit = fixed ? learn : HORIZON;
      let band = null, lines = null, basis = 0, size = 0, learned = 0, since = 0, job = null, event = null, quiet = 0;
      const request = (n) => {
        if (job) return;
        const newest = set.slice(-limit);
        job = { at: n + DELAY, basis: learned, size: newest.length, band: model.stats(newest) };
        since = 0;
      };
      values.forEach((v, n) => {
        if (!event && job && n >= job.at) { ({ band, basis, size } = job); lines = model.lines(band, k); job = null; }
        const armed = Boolean(band) && basis >= target && size >= MIN_LEARNED, row = { v, armed, event: false, learned: false, above: false, below: false, ...band, ...lines };
        const outside = armed && (v > lines.off || v < lines.dropOff);
        row.above = armed && v > lines.on; row.below = armed && v < lines.dropOn;
        if (event) {
          row.event = true;
          quiet = outside ? 0 : quiet + 1;
          const long = n + 1 - event.start >= MAX;
          if (quiet >= POST || long) { event.end = n + 1; event.long = quiet < POST; event = null; }
        } else if (row.above || row.below) {
          event = { start: n, end: null, drop: row.below, long: false };
          events.push(event); row.event = true; quiet = 0;
        } else if (!armed || !fixed) {
          if (!outside) { set.push(v); row.learned = true; }
          learned++; since++;                                                     // counts windows; the other eight channels learn here
          if (since >= EVERY || !armed && learned >= target && basis < target) request(n);
        }
        rows.push(row);
      });
      return { rows, events };
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("learned-band", (host, kit) => {
    const state = { what: "knock", size: .4, learn: 120, k: 3, fixed: false }, set = (key) => (v) => { state[key] = v; draw(); };
    let result = null, series = null;
    const time = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")} min`;
    const plot = kit.plot({ label: "RMS per second with the learned band and its lines", height: 330, options: () => {
      const { rows, events } = result, x = { min: 0, max: WINDOWS, label: "Time, one dot per second, min", ticks: [0, 120, 240, 360, 480, 600], tick: (v) => v / 60, format: time };
      const line = (key) => rows.map((r, i) => [i, r.armed && Number.isFinite(r[key]) ? r[key] : null]);
      const seen = rows.flatMap((r) => [r.v, r.armed ? r.on : r.v, r.armed && Number.isFinite(r.dropOn) ? r.dropOn : r.v]);
      return { x, y: { min: Math.max(0, Math.min(...seen) - .03), max: Math.max(...seen) + .03, label: "RMS of one second, m/s²", unit: "m/s²", digits: 3, tick: (v) => v.toFixed(2) },
        series: [{ name: "Trigger", colour: "vermilion", points: line("on"), step: true }, { name: "End", colour: "vermilion", points: line("off"), step: true, dash: true },
          { name: "hi", colour: "blue", points: line("hi"), step: true }, { name: "Center", colour: "mid", points: line("centre"), step: true }, { name: "lo", colour: "blue", points: line("lo"), step: true },
          { name: "Drop end", colour: "violet", points: line("dropOff"), step: true, dash: true }, { name: "Drop trigger", colour: "violet", points: line("dropOn"), step: true },
          { name: "Value", colour: "ink", points: [], values: rows }],
        under: (g, X, Y, box) => {
          const armed = rows.findIndex((r) => r.armed), until = armed < 0 ? WINDOWS : armed;
          g.append(kit.svg("rect", { x: X(0), y: box.top, width: X(until) - X(0), height: box.bottom - box.top, fill: "var(--fill)" }), kit.svg("text", { x: X(0) + 6, y: box.top + 15 }, "learning"));
          for (const e of events) g.append(kit.svg("rect", { x: X(e.start), y: box.top, width: Math.max(2, X(e.end ?? WINDOWS) - X(e.start)), height: box.bottom - box.top, fill: "var(--ochre)", "fill-opacity": .3 }));
        },
        over: (g, X, Y) => {
          let kept = "", left = "", loud = "";
          rows.forEach((r, i) => { const d = `M${X(i).toFixed(1)} ${Y(r.v).toFixed(1)}h0`; if (r.above || r.below) loud += d; else if (r.learned) kept += d; else left += d; });
          for (const [d, colour] of [[kept, "ink"], [left, "line"], [loud, "alert"]]) if (d) g.append(kit.svg("path", { d, stroke: `var(--${colour})`, "stroke-width": 3.2, "stroke-linecap": "round", fill: "none" }));
        } };
    } });
    const facts = kit.facts();
    function draw() {
      const values = model.level(state.what, state.size);
      result = model.run(values, state);
      const { rows, events } = result, armed = rows.findIndex((r) => r.armed), first = rows[armed], last = rows.at(-1), long = events.filter((e) => e.long).length, sound = events.filter((e) => e.start < FROM).length;
      const moved = last.on / first.on - 1, grown = state.what === "growth";
      facts.set([["Events", kit.number(events.length), sound && !grown ? `${sound} of them before the change: false alarms` : long ? `${long} ended at the longest length of ${MAX} s` : events.length ? "ended after two quiet seconds" : grown && !state.fixed && state.size >= .2 ? "the band followed the rise" : "nothing reported", events.length ? "" : grown && state.size >= .2 ? "bad" : ""],
        ["Trigger", `${first.on.toFixed(3)} m/s²`, Math.abs(moved) < .005 ? "unchanged until the end" : `${last.on.toFixed(3)} m/s² at the end, ${moved > 0 ? "+" : "−"}${kit.number(Math.abs(moved) * 100)} %`],
        ["Learned", `${kit.number(rows.filter((r) => r.learned).length)} of ${WINDOWS}`, state.fixed ? "the band is frozen after learning" : "windows inside the end lines"]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "What does the node learn, and when does it report?",
      controls: [kit.choice({ label: "What happens", options: [["knock", "Bursts"], ["step", "New level"], ["growth", "Slow rise"], ["stop", "Stop"]], value: state.what, input: set("what") }),
        kit.slider({ label: "Size of the change", min: 0, max: 1, step: .05, value: state.size, format: (v) => `${Math.round(v * 100)} %`, input: set("size") }),
        kit.slider({ label: "Learning time", min: 30, max: 300, step: 10, value: state.learn, format: time, input: set("learn") }),
        kit.slider({ label: "Margin k", min: .5, max: 10, step: .5, value: state.k, format: (v) => `${v} spreads`, input: set("k") }),
        kit.choice({ label: "After learning", options: [[false, "Keep learning"], [true, "Freeze"]], value: state.fixed, input: set("fixed") })],
      picture: [plot.element, kit.legend([["ink", "learned", "box"], ["line", "not learned", "box"], ["alert", "beyond a trigger", "box"], ["ochre", "event", "box"], ["vermilion", "trigger, end dashed"], ["blue", "lo and hi"], ["violet", "drop trigger, end dashed"]])], results: [facts.element],
      note: "Invented levels, judged in your browser with the rule of the firmware for one channel (quantile 99 %, floor 0.1 m/s², horizon 1 h, longest event 30 s). A node judges nine channels at once and also checks the peak every 100 ms.",
    });
    draw();
  });
})();
