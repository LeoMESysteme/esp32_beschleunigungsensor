/* figure: docs/firmware/figures/interval-energy/path-to-target.svg, height 622, middle 920, phone 1177
   Which steps bring the node to a year of battery life. The numbers come from the model of tools/energy-calculator.html, which the
   site serves as theme/energy-model.js; the steps and the supply of carrier Rev A are those of tools/research/interval_energy/target.py. */
(() => {
  "use strict";
  const TARGET_DAYS = 365, REV_A_DIODE_V = .17, REV_A_SLEEP_MA = (v) => .025 + .004 * 3.3 / v + v / 2000;
  const RADIOS = { 1: {}, 6: { send_every: 6, alarms_per_day: .1 }, 12: { send_every: 12, alarms_per_day: .1 }, lora: { radio: "lora", esp_sleeps_on_air: true } };
  const RADIO_NAMES = { 1: "Send every cycle", 6: "Send every 6th cycle", 12: "Send every 12th cycle", lora: "LoRa SF7 instead of Wi-Fi" };
  const model = {
    TARGET_DAYS,
    /* The rows of the picture: [name, used, model input, supply of Rev A or not]; every row keeps the changes before it. */
    rows(energy, state) {
      let kw = { interval_s: state.minutes * 60 };
      const steps = [["Today's firmware, ported unchanged", true, {}], ["Light sleep between FIFO reads", state.sleep, { record_light_sleep: true }], ["Record at 80 MHz", state.clock, { record_mhz: 80 }],
        [RADIO_NAMES[state.radio], state.radio !== 1, RADIOS[state.radio]], ["Boot in 0.15 s", state.boot, { boot_s: .15 }],
        ["Order analysis on three axes", state.three, { compute_factor: energy.orderComputeFactor(3) }], ["Compute on both cores", state.cores, { compute_cores: 2 }]];
      const out = steps.map(([name, used, change]) => { if (used) kw = { ...kw, ...change }; return [name, used, energy.scenario(kw), false]; });
      return [...out, ["Supply of carrier Rev A", state.revA, energy.scenario(kw), state.revA]];
    },
    /* Mean load in mA; with Rev A its own current all the time and the loss in the diode while awake. */
    load(energy, s, revA) {
      const phases = energy.cycle(s), v = energy.CONSTANTS.V_BAT;
      return revA ? phases.reduce((q, [name, t, ma]) => q + t * (ma * (name === "sleep" ? 1 : 1 / (1 - REV_A_DIODE_V / v)) + REV_A_SLEEP_MA(v)), 0) / s.interval_s : energy.meanMa(phases);
    },
    rate: (energy, s) => s.self_discharge_pct_month / 100 / energy.CONSTANTS.HOURS_PER_MONTH,
    days(energy, s, revA, mah) { const k = model.rate(energy, s); return Math.log1p(k * s.usable * mah / model.load(energy, s, revA)) / k / 24; },
    /* Mean load that lasts exactly the target. */
    allowed(energy, s, mah) { const k = model.rate(energy, s); return s.usable * mah * k / Math.expm1(k * TARGET_DAYS * 24); },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  const here = document.currentScript.src;
  const energyModel = () => window.EnergyModel ? Promise.resolve() : new Promise((done, failed) => {
    const script = document.createElement("script");
    script.src = here.replace(/widgets\/energy-target\.js/, "energy-model.js");
    script.onload = done; script.onerror = failed;
    document.head.append(script);
  });

  Widget("energy-target", (host, kit) => {
    energyModel().then(() => { build(host, kit, window.EnergyModel); host.setAttribute("aria-label", host.querySelector(".widget-title").textContent); }).catch((e) => { host.parentElement.classList.add("failed"); host.remove(); console.error("widget energy-target", e); });
  });

  function build(host, kit, energy) {
    const state = { sleep: true, clock: true, radio: 6, boot: true, three: true, cores: true, revA: false, minutes: 10, mah: 7000 }, ROW = 45;
    const set = (key) => (v) => { state[key] = v; draw(); };
    const drawing = kit.svg("svg", { role: "img", "aria-label": "Charge of one interval after each step, against the charge the target allows" }), box = kit.el("div", { style: `height:${ROW * 8 + 44}px` }, drawing), facts = kit.facts();
    function draw() {
      const rows = model.rows(energy, state), hours = state.minutes / 60, w = box.clientWidth, h = box.clientHeight;
      if (!w) return;
      const limit = model.allowed(energy, rows[0][2], state.mah) * hours, charge = rows.map(([, , s, revA]) => model.load(energy, s, revA) * hours), right = w - 96;
      const X = (q) => q / (Math.max(limit, ...charge) * 1.04) * right, g = kit.svg("g");
      const text = (x, y, words, style = "", anchor = "start") => kit.svg("text", { x, y, "text-anchor": anchor, style }, words);
      rows.forEach(([name, used, s, revA], i) => {
        const y = 24 + i * ROW, q = charge[i], before = i ? charge[i - 1] : q, less = Math.min(q, before), days = model.days(energy, s, revA, state.mah), change = q - before;
        g.append(text(0, y + 13, used ? name : `${name}: not used`, `fill:var(--${used ? "ink" : "soft"})`));
        g.append(kit.svg("rect", { x: 0, y: y + 19, width: X(less), height: 14, fill: `var(--${used ? "blue" : "stone"})`, stroke: "none" }));
        if (used && Math.abs(change) > 1e-9) g.append(kit.svg("rect", { x: X(less) + 2, y: y + 19, width: Math.max(1, X(Math.max(q, before)) - X(less) - 2), height: 14, fill: `var(--${change < 0 ? "teal" : "vermilion"})`, stroke: "none" }));
        if (used) g.append(text(w, y + 31, `${kit.number(days)} days`, `fill:var(--ink);font-weight:600`, "end"), text(w, y + 13, `${i ? `${change > 0 ? "+" : ""}${kit.number(change, 3)}` : kit.number(q, 3)} mAh`, "", "end"));
      });
      const x = X(limit), side = x > w * .55;
      g.append(kit.svg("path", { d: rows.map((_, i) => `M${x} ${24 + i * ROW + 15}v22`).join(""), stroke: "var(--ink)", "stroke-width": 2 }), text(x + (side ? 6 : -4), 12, `365 days allow ${kit.number(limit, 3)} mAh`, "fill:var(--ink)", side ? "end" : "start"),
        text(0, h - 4, `Charge per ${state.minutes} min interval, sleep included`, "fill:var(--ink)"));
      drawing.setAttribute("viewBox", `0 0 ${w} ${h}`);
      drawing.replaceChildren(g);
      const [, , s, revA] = rows.at(-1), days = model.days(energy, s, revA, state.mah), spare = 1 - charge.at(-1) / limit;
      facts.set([["Runtime", `${kit.number(days)} days`, days > TARGET_DAYS ? "target: more than 365" : `${kit.number(Math.ceil(TARGET_DAYS - days))} days short`, days > TARGET_DAYS ? null : "bad"],
        ["Charge per interval", `${kit.number(charge.at(-1), 3)} mAh`, `${kit.number(limit, 3)} mAh allowed`],
        [spare >= 0 ? "Reserve" : "Still to save", `${kit.number(Math.abs(spare) * 100)} %`, "of the allowed charge"]]);
    }
    const tick = (label, key) => kit.toggle({ label, value: state[key], input: set(key) });
    kit.layout(host, {
      title: "What does a year on battery need?",
      controls: [kit.choice({ label: "Wi-Fi sends every … cycle, or LoRa", options: [[1, "1"], [6, "6"], [12, "12"], ["lora", "LoRa"]], value: state.radio, input: set("radio") }),
        tick("Light sleep between FIFO reads", "sleep"), tick("Record at 80 MHz", "clock"), tick("Boot in 0.15 s", "boot"), tick("Order analysis on three axes", "three"), tick("Compute on both cores", "cores"), tick("Supply of carrier Rev A", "revA"),
        kit.choice({ label: "Measure every, min", options: [[10, "10"], [30, "30"], [60, "60"]], value: state.minutes, input: set("minutes") }),
        kit.choice({ label: "Battery", options: [[3500, "3.5 Ah"], [7000, "7 Ah"]], value: state.mah, input: set("mah") })],
      picture: [kit.legend([["blue", "still spent", "box"], ["teal", "saved by the step", "box"], ["vermilion", "added by the step", "box"]]), box], results: [facts.element],
      note: "Computed with the energy model from datasheet currents. Only the computing time on one core is measured; both cores being 1.5 times faster is an assumption. None of the steps is in the firmware yet. LoRa has no module on carrier Rev A.",
    });
    new ResizeObserver(draw).observe(box);
  }
})();
