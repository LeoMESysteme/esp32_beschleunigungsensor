/* figure: docs/firmware/figures/interval-energy/cycle-strip.svg, height 567, middle 780, phone 1060
   One measuring cycle as battery current over time. All numbers come from the model of tools/energy-calculator.html, which the site
   serves as theme/energy-model.js and tests/test_energy_calculator.mjs compares with tools/research/interval_energy/budget.py. */
(() => {
  "use strict";
  const GROUPS = [["Record", "blue", ["sensor start", "record"]], ["Compute", "vermilion", ["compute"]], ["Radio", "teal", ["wifi connect", "wifi send", "lora tx", "lora rx"]],
    ["Radio waiting", "ochre", ["wifi wait", "lora wait"]], ["Boot and save", "rose", ["boot", "save"]], ["Sleep", "stone", ["sleep"]]];
  const RADIOS = { wifi: { radio: "wifi" }, batch: { radio: "wifi", send_every: 6, alarms_per_day: .1 }, lora: { radio: "lora" } };
  const model = {
    GROUPS,
    scenario(energy, { radio, tuned, axes, minutes, wait }) {
      return energy.scenario({ ...(tuned ? energy.TUNED : {}), ...RADIOS[radio], interval_s: minutes * 60, compute_factor: energy.orderComputeFactor(axes), wifi_wait_s: wait && radio !== "lora" ? 32 : 0 });
    },
    /* The phases of a cycle that sends, one after the other: [name, start in s, seconds, mA]. A batched cycle that does not send has no radio phases. */
    phases(energy, state) {
      let at = 0;
      return energy.cycle({ ...model.scenario(energy, state), send_every: 1, alarms_per_day: 0 }).filter(([name]) => name !== "sleep").map(([name, s, ma]) => { at += s; return [name, at - s, s, ma]; });
    },
    /* Average charge of one interval in mAh by group, with sleep and the self-discharge of the cell. */
    shares(energy, state, mah) {
      const s = model.scenario(energy, state), phases = energy.cycle(s);
      return [...GROUPS.map(([label, colour, names]) => [label, colour, phases.filter((p) => names.includes(p[0])).reduce((q, p) => q + p[1] * p[2] / 3600, 0)]),
        ["Self-discharge of the cell", "mid", energy.selfDischargeMa(s, mah) * s.interval_s / 3600]].filter((x) => x[2] > 0);
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  const here = document.currentScript.src;
  const energyModel = () => window.EnergyModel ? Promise.resolve() : new Promise((done, failed) => {
    const script = document.createElement("script");
    script.src = here.replace(/widgets\/energy-cycle\.js/, "energy-model.js");
    script.onload = done; script.onerror = failed;
    document.head.append(script);
  });

  Widget("energy-cycle", (host, kit) => {
    energyModel().then(() => { build(host, kit, window.EnergyModel); host.setAttribute("aria-label", host.querySelector(".widget-title").textContent); }).catch((e) => { host.parentElement.classList.add("failed"); host.remove(); console.error("widget energy-cycle", e); });
  });

  function build(host, kit, energy) {
    const MAH = 7000, state = { radio: "wifi", tuned: false, axes: 1, minutes: 10, wait: false };
    const set = (key) => (v) => { state[key] = v; draw(); };
    const plot = kit.plot({ label: "Battery current during the awake part of one cycle", height: 236, options: () => {
      const phases = model.phases(energy, state), [, start, last] = phases.at(-1), points = [];
      for (const [, at, s, ma] of phases) points.push([at, ma], [at + s, ma]);
      const end = Math.max(20, Math.ceil((start + last) / 5) * 5), step = end > 25 ? 10 : 5;
      return {
        x: { min: 0, max: end, ticks: Array.from({ length: Math.floor(end / step) + 1 }, (_, i) => i * step), label: "Time since wake-up, s", format: (v) => `${kit.number(v, 1)} s`, tick: (v) => kit.number(v) },
        y: { min: 0, max: 180, label: "Battery current, mA", unit: "mA", ticks: [0, 50, 100, 150] },
        series: [{ name: "Battery", colour: "ink", points }],
        under: (g, X, Y) => {
          for (const [name, at, s, ma] of phases) {
            const [, colour] = GROUPS.find((x) => x[2].includes(name)), a = X(at), w = Math.max(X(at + s) - a, 1);
            g.append(kit.svg("rect", { x: a, y: Y(ma), width: w, height: Y(0) - Y(ma), fill: `var(--${colour})`, "fill-opacity": .85, stroke: "none" }));
          }
        },
        /* Names above the grid lines, where the step is wide enough for the words. The legend below names all. */
        over: (g, X, Y) => {
          for (const [name, at, s, ma] of phases) {
            const text = `${GROUPS.find((x) => x[2].includes(name))[0]} ${kit.number(s, 1)} s`, a = X(at), w = X(at + s) - a;
            if (w > 5.9 * text.length + 2) g.append(kit.svg("text", { x: a + w / 2, y: Y(ma) - 8, "text-anchor": "middle", style: "fill:var(--ink);stroke:var(--paper);stroke-width:5px;paint-order:stroke" }, text));
          }
        },
      };
    } });
    const bar = kit.el("div", { "aria-hidden": "true", style: "display:flex;gap:2px;height:22px;margin:4px 0 8px" }), key = kit.el("div"), name = kit.el("p", { style: "margin-top:10px;font:600 15px var(--din)" });
    const facts = kit.facts(), wait = kit.toggle({ label: "Wait 32 s for CAN Edge to connect", input: set("wait") });
    function draw() {
      const s = model.scenario(energy, state), shares = model.shares(energy, state, MAH), sum = shares.reduce((q, x) => q + x[2], 0), days = energy.runtimeDays(s, MAH), top = [...shares].sort((a, b) => b[2] - a[2])[0];
      const box = wait.querySelector("input");
      box.disabled = state.radio === "lora"; wait.style.opacity = box.disabled ? .5 : 1;
      name.textContent = `Charge of one ${state.minutes} min interval with self-discharge: ${kit.number(sum, 3)} mAh${state.radio === "batch" ? ", radio averaged over six cycles" : ""}`;
      bar.replaceChildren(...shares.map(([, colour, q]) => kit.el("span", { style: `flex:${q / sum} 0 0;min-width:1px;background:var(--${colour})` })));
      key.replaceChildren(kit.legend(shares.map(([label, colour, q]) => [colour, `${label} ${kit.number(q / sum * 100, q / sum < .0995 ? 1 : 0)} %`, "box"])));
      facts.set([["Charge per cycle", `${kit.number(energy.cycleMah(energy.cycle(s)), 3)} mAh`, "without sleep"],
        ["Runtime on 7 Ah", `${kit.number(days)} days`, `in the cold about ${kit.number(energy.runtimeDays({ ...s, usable: .6 }, MAH))} days`],
        ["Largest item", top[0], `${kit.number(top[2] / sum * 100)} % of the interval's charge`]]);
      plot.draw();
    }
    kit.layout(host, {
      title: "One measuring cycle, and what it costs",
      controls: [kit.choice({ label: "Firmware", options: [[false, "Today's"], [true, "Tuned"]], value: state.tuned, input: set("tuned") }),
        kit.choice({ label: "Radio", options: [["wifi", "Wi-Fi"], ["batch", "Every 6th"], ["lora", "LoRa"]], value: state.radio, input: set("radio") }),
        kit.choice({ label: "Order analysis, axes", options: [[0, "None"], [1, "One"], [3, "Three"]], value: state.axes, input: set("axes") }),
        kit.slider({ label: "Measure every", min: 5, max: 120, step: 5, value: state.minutes, format: (v) => `${v} min`, input: set("minutes") }), wait],
      picture: [plot.element, name, bar, key], results: [facts.element],
      note: "Computed with the energy model from datasheet currents and assumed times; no current of the node has been measured. Interval mode is not in the firmware yet. “Every 6th” sends six results at once over Wi-Fi; the picture shows a cycle that sends. LoRa has no module on carrier Rev A.",
    });
    draw();
  }
})();
