/* figure: docs/assets/chain-cycle.svg, height 751, middle 1003, phone 1236
   The capture loop of main/xyz_capture.cpp over time. The same model as scripts/capture_cycle.py; the test compares both. */
(() => {
  "use strict";
  const SAMPLES = 64, ENTRY = 7, CAPACITY = 512, POLL = 4, FFT_SIZE = 4096, HOP = 2048;
  const RATE = 96335808 / 3600.18 / 1e3;                                       // samples per ms, one-hour run 173
  const DSP = 156.7, SPECTRUM = 58.3, BUSY = 22.5, SPI = 3, PER_WAKE = 3.1;    // measured, see the page on resources
  const blocks = RATE * 1e3 / SAMPLES, CALL = .072 / (2 + 1 / PER_WAKE), PROCESS = (DSP - SPECTRUM) / blocks,
    UNPACK = (BUSY - SPI - DSP / 10) * 10 / blocks, FFT = SPECTRUM / (1e4 / HOP * 3), WAIT = POLL + 1;
  const burst = (mhz) => (1 + SAMPLES * ENTRY) * 8 / mhz / 1e3;

  function run({ clock = 5, dma = true, fft = true, stall = 0, stallAt = 0, from = 0, to = 0, end = 60000 }) {
    const length = burst(clock), out = { wakes: 0, blocks: 0, highest: 0, overrun: null, steps: [], level: [[0, 0]] }, slack = 20;
    let t = 0, read = 0, outputs = 0, next = FFT_SIZE, axes = 0, pending = false, woke = true, stalled = false, waited = 0;
    const step = (kind, a, b) => { if (b > from && a < to) out.steps.push([kind, a, b]); };
    const near = (at) => at > from - slack && at < to + slack;
    const process = () => {
      step("process", t, t + UNPACK + PROCESS); t += UNPACK + PROCESS; outputs += SAMPLES * 3 / 8;
      if (fft && outputs >= next) { next += HOP; axes = 3; }
      if (axes) { step("fft", t, t + FFT); t += FFT; axes--; }
      if (stall && !stalled && t >= stallAt) { stalled = true; step("stall", t, t + stall); t += stall; }
      step("publish", t, t + 1e-6);
    };
    while (t < end) {
      step("spi", t, t + CALL); t += CALL;
      const entries = Math.floor(t * RATE - read);
      out.highest = Math.max(out.highest, entries);
      if (entries > CAPACITY) { out.overrun = t; out.level.push([CAPACITY / RATE + read / RATE, CAPACITY]); break; }
      if (entries < SAMPLES) {
        if (pending) { process(); pending = false; }
        const wake = Math.floor(t) + WAIT;
        step("wait", t, wake); waited += wake - t; t = wake; woke = true;
        continue;
      }
      step("spi", t, t + CALL); t += CALL;
      const start = t, done = start + length;
      if (near(start)) out.level.push([start, start * RATE - read]);
      step("burst", start, done);
      if (pending && dma) process();
      if (t < done) { step(dma ? "wait" : "spi", t, done); if (dma) waited += done - t; t = done; }
      read += SAMPLES;
      if (near(done)) out.level.push([done, done * RATE - read]);
      pending = true; out.blocks++;
      if (woke) { out.wakes++; woke = false; }
      if (!dma) { process(); pending = false; }
    }
    return Object.assign(out, { wakesPerSecond: out.wakes / t * 1e3, perWake: out.blocks / Math.max(1, out.wakes), busy: 100 * (1 - waited / t), stopped: t });
  }
  /* The Welch segment with the highest FIFO level: from = start of the picture, shortly before a wake; before, after = where an extra delay starts.
     The first second holds the worst case of a minute. */
  function view() {
    const probe = run({ from: 0, to: 1000, end: 1000 }), ffts = probe.steps.filter((s) => s[0] === "fft"), segments = [];
    for (let i = 0; i + 2 < ffts.length; i += 3) segments.push([ffts[i][1], ffts[i + 2][2]]);
    const peak = ([a, b]) => Math.max(...probe.level.filter(([t]) => t >= a && t <= b + 1).map((p) => p[1]));
    const [first, last] = segments.reduce((a, b) => peak(b) > peak(a) ? b : a);
    const from = Math.max(...probe.steps.filter((s) => s[0] === "wait" && s[2] === Math.floor(s[2]) && s[2] <= first - 7).map((s) => s[2])) - 3;
    return { from, before: from + 2, after: last - .01 };
  }
  const model = { run, view, burst, CAPACITY, POLL, SAMPLES, ENTRY, FFT_SIZE, HOP, RATE, FFT, room: (level) => (CAPACITY - level) / RATE };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("capture-cycle", (host, kit) => {
    const { from, before, after } = view(), SPAN = 40, state = { stall: 0, late: true, clock: 5, dma: true, fft: true }, set = (key) => (v) => { state[key] = v; draw(); };
    const LANES = [["SPI bus", "burst"], ["capture, core 1", "task"], ["Blocks to core 0", "publish"]], LOW = -330, TOP = 560;
    let now, long;
    const plot = kit.plot({ label: "Entries in the sensor FIFO and steps of the capture task over 40 ms", height: 440, options: () => ({
      x: { min: 0, max: SPAN, label: "Time, ms", unit: "ms", digits: 1, tick: (v) => kit.number(v) },
      y: { min: LOW, max: TOP, ticks: [0, 128, 256, 384, 512], unit: "entries", label: "" },
      series: [{ name: "FIFO", colour: "blue", area: true, points: now.level.map(([t, n]) => [t - from, n]) }],
      over: (g, X, Y, box) => {
        const text = (x, y, words, more = {}) => kit.svg("text", { x, y, ...more }, words);
        g.append(kit.svg("path", { d: `M${box.left} ${Y(CAPACITY)}H${box.right}`, stroke: "var(--alert)", "stroke-width": 1.5, "stroke-dasharray": "6 5" }),
          text(box.right - 4, Y(CAPACITY) - 6, "FIFO full, the recording stops", { "text-anchor": "end", style: "fill:var(--alert)" }),
          text(box.left + 6, Y(CAPACITY) + 18, "Entries in the sensor FIFO"));
        const colours = { burst: "teal", spi: "teal", process: "blue", fft: "vermilion", stall: "alert" };
        LANES.forEach(([name, kind], lane) => {
          const y = Y(-62 - lane * 96), h = 20;
          g.append(text(box.left + 2, y - 5, name), kit.svg("rect", { x: box.left, y, width: box.right - box.left, height: h, fill: "var(--fill)", stroke: "none" }));
          for (const [what, a, b] of now.steps) {
            if (kind === "task" ? !colours[what] || what === "burst" : what !== kind) continue;
            const x = Math.max(box.left, X(a - from)), w = Math.min(box.right, X(b - from)) - x;
            if (w < 0 || x > box.right) continue;
            g.append(kit.svg("rect", { x, y, width: Math.max(kind === "publish" ? 2 : .8, w - (w > 3 ? 1 : 0)), height: h, fill: `var(--${kind === "publish" ? "violet" : colours[what]})`, stroke: "none" }));
          }
          if (now.overrun !== null && now.overrun - from < SPAN) g.append(kit.svg("rect", { x: X(now.overrun - from), y, width: Math.max(0, box.right - X(now.overrun - from)), height: h, fill: "var(--paper)", stroke: "none" }));
        });
      },
    }) });
    const facts = kit.facts(), legend = kit.legend([["teal", "SPI burst, driver calls", "box"], ["blue", "Unpack and process", "box"], ["vermilion", "One FFT axis", "box"], ["alert", "Extra delay", "box"], ["violet", "Block published", "box"]]);
    function draw() {
      const { stall, late, ...rest } = state;
      now = run({ ...rest, stall, stallAt: late ? after : before, from, to: from + SPAN, end: from + SPAN + 30 });
      long = run(rest);
      const dead = now.overrun ?? long.overrun, highest = Math.min(CAPACITY, now.highest);
      facts.set([
        long.overrun !== null ? ["Reading rate", "too slow", `a burst takes ${kit.number(burst(state.clock), 2)} ms, a block arrives every ${kit.number(SAMPLES / RATE, 2)} ms`, "bad"]
          : ["Wakes per second", kit.number(long.wakesPerSecond), `${kit.number(long.perWake, 1)} blocks each; measured: 136 and 3.1 (5 MHz, DMA)`],
        ["Core 1 busy", `${kit.number(long.busy, 1)} %`, "capture task only"],
        dead !== null ? ["Recording", "stops: fifo_overruns", "no sample is skipped silently", "bad"] : ["Highest FIFO level", `${kit.number(highest)} of ${CAPACITY}`, `${kit.number(model.room(highest), 1)} ms left`],
      ]);
      plot.draw();
    }
    kit.layout(host, {
      title: "What happens in 40 ms, and how long may the task be held up?",
      controls: [kit.slider({ label: "Extra delay of the task", min: 0, max: 20, step: .5, value: 0, format: (v) => `${kit.number(v, 1)} ms`, input: set("stall") }),
        kit.choice({ label: "The delay starts", options: [[true, "After the FFTs"], [false, "Before"]], value: true, input: set("late") }),
        kit.choice({ label: "SPI clock, MHz", options: [[1, "1"], [2.5, "2.5"], [5, "5"], [10, "10"]], value: 5, input: set("clock") }),
        kit.choice({ label: "Burst", options: [[true, "DMA"], [false, "Polling"]], value: true, input: set("dma") }),
        kit.choice({ label: "Profile", options: [[true, "Full rate"], [false, "Monitoring"]], value: true, input: set("fft") })],
      picture: [plot.element, legend], results: [facts.element],
      note: "Computed from the loop in xyz_capture.cpp and step times measured on 2026-12-04 and 2026-12-09, not recorded on the board. Shown is the spectrum with the highest FIFO level in a minute. The FFT time is an upper limit.",
    });
    draw();
  });
})();
