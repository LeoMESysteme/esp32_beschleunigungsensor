/* figure: docs/assets/iis3dwb-xiao-wiring.svg, height 704, phone 1080
   One signal at a time: both ends of the wire, its level, what the firmware does with it and how to check it.
   Pins: scripts/generate_wiring_diagrams.py, main/iis3dwb.cpp, docs/hardware/verdrahtung.md. Levels: IIS3DWB datasheet, tables 2, 4 and 7. */
(() => {
  "use strict";
  /* j1: contacts of the ribbon cable. carries: what runs over the wire and which registers are used. */
  const SIGNALS = [
    { id: "3V3", colour: "teal", pad: "3V3", dil: [1, 2], j1: [1, 3], from: "XIAO", level: "3.3 V", note: "always, with USB plugged in",
      carries: "The supply. JP1/1 feeds VDD, the sensor itself, and JP1/2 feeds VDDIO, its signal pins. Both need it, so this wire is split. Never use VBUS: it carries 5 V.",
      off: "JP1/1, JP1/2 and the XIAO pad 3V3 are all connected. 3V3 and GND are not.",
      on: "3.3 V at JP1/1 and at JP1/2 against JP2/13. The sensor works from 2.1 to 3.6 V." },
    { id: "GND", colour: "ink", pad: "GND", dil: [13], j1: [2], from: "both", level: "0 V", note: "reference of all voltages",
      carries: "The common ground. Without it no other level means anything, and the sensor ID reads wrong.",
      off: "JP2/13 is connected to the XIAO pad GND.", on: "Put the black probe here for all other measurements." },
    { id: "CS", colour: "violet", pad: "D3", gpio: 4, dil: [19], j1: [10], from: "XIAO", level: "3.3 V", note: "at rest, 0 V during a transfer",
      carries: "Chip select. The XIAO pulls it low for every register access and every burst of 64 samples. While it is high, the sensor ignores the clock.",
      off: "JP2/19 is connected to D3 and to no neighbour.", on: "About 3.3 V while status shows State idle." },
    { id: "SCK", colour: "vermilion", pad: "D8", gpio: 7, dil: [20], j1: [8], from: "XIAO", level: "0 V", note: "at rest (SPI mode 0)",
      carries: "The clock: 1 MHz for the first read of the sensor ID, then 5 MHz. The shell command spi clock sets 1 to 10 MHz.",
      off: "JP2/20 is connected to D8 and to no neighbour.", on: "About 0 V while status shows State idle." },
    { id: "MOSI", colour: "blue", pad: "D10", gpio: 9, dil: [21], j1: [6], from: "XIAO", level: "no fixed level", note: "at rest",
      carries: "Register addresses and settings. The top bit means read: 0x8F asks for WHO_AM_I (0x0F), 0xF8 for the FIFO (0x78).",
      off: "JP2/21 is connected to D10 and to no neighbour.", on: "A multimeter cannot judge it. Check the sensor ID with status." },
    { id: "MISO", colour: "rose", pad: "D9", gpio: 8, dil: [22], j1: [4], from: "sensor", level: "no fixed level", note: "at rest, nobody drives it",
      carries: "The answers of the sensor: 0x7B as its ID, then 7 bytes for every sample, a tag and the values of X, Y and Z.",
      off: "JP2/22 is connected to D9 and to no neighbour.", on: "A multimeter cannot judge it. An open MISO gives a wrong sensor ID in status." },
    { id: "INT1", colour: "mid", pad: "D1", gpio: 2, dil: [14], j1: [11], from: "sensor", level: "low or open", note: "must not be high at power-up", unused: true,
      carries: "Nothing. The firmware switches this output off (INT1_CTRL = 0x00) and looks into the FIFO every 4 ms instead. The wire may stay away.",
      off: "Not needed. If the wire exists, it must not touch 3V3.", on: "Low or open while the sensor powers up." },
  ];
  const LEFT = ["D7", "D8", "D9", "D10", "3V3", "GND", "VBUS"], RIGHT = ["D6", "D5", "D4", "D3", "D2", "D1", "D0"];      // XIAO with USB-C down
  const header = (pin) => `${pin <= 12 ? "JP1" : "JP2"}/${pin}`;
  const model = { SIGNALS, LEFT, RIGHT, header };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("wiring", (host, kit) => {
    const { el, svg } = kit, HEIGHT = 322;
    let chosen = SIGNALS[2];
    const drawing = svg("svg", { "aria-hidden": "true" }), stage = el("div", { style: `height:${HEIGHT}px` }, drawing), facts = kit.facts(), text = el("div");
    const pick = kit.choice({ label: "Signal", options: SIGNALS.map((s) => [s.id, s.id]), value: chosen.id, input: choose });
    function choose(id) { chosen = SIGNALS.find((s) => s.id === id); pick.value = id; draw(); tell(); }

    function draw() {
      const w = stage.clientWidth;
      if (!w) return;
      const wide = w > 430, sensor = wide ? 92 : 0, a0 = wide ? sensor + 66 : 12, aw = wide ? 128 : 106, xw = wide ? 104 : 102, x0 = w - xw - 26, gap = x0 - a0 - aw;
      const dil = (pin) => pin <= 12 ? [a0 + 12, 60 + 20 * (pin - 1)] : [a0 + aw - 12, 60 + 20 * (24 - pin)];
      const pad = (name) => LEFT.includes(name) ? [x0 + 12, 78 + 30 * LEFT.indexOf(name)] : [x0 + xw - 12, 78 + 30 * RIGHT.indexOf(name)];
      const lane = { CS: .14, MOSI: .28, MISO: .44, SCK: .6, GND: .76, "3V3": .9, INT1: .05 };
      const routes = (s) => {
        const [px, py] = pad(s.pad), at = a0 + aw + gap * lane[s.id], [ax, ay] = dil(s.dil[0]);
        if (s.id === "3V3") { const [bx, by] = dil(s.dil[1]), out = a0 - 9; return [`M${ax} ${ay}H${out}V22H${at}V${py}H${px}`, `M${bx} ${by}H${out}V${ay}`]; }
        if (LEFT.includes(s.pad)) return [`M${ax} ${ay}H${at}V${py}H${px}`];
        const low = s.id === "CS" ? 314 : 302, far = x0 + xw + (s.id === "CS" ? 22 : 12);
        return [`M${ax} ${ay}H${at}V${low}H${far}V${py}H${px}`];
      };
      const board = (x, y, bw, bh, title) => [svg("rect", { x, y, width: bw, height: bh, fill: "var(--paper)", stroke: "var(--line)" }), svg("text", { x: x + bw / 2, y: 14, "text-anchor": "middle", class: "name" }, title)];
      const of = (test) => SIGNALS.find(test);
      const items = [
        ...(wide ? [...board(2, 110, sensor, 130, ""), svg("text", { x: 2 + sensor / 2, y: 102, "text-anchor": "middle", class: "name" }, "MKI208V1"),
          svg("text", { x: 2 + sensor / 2 - 8, y: 160, "text-anchor": "middle" }, "IIS3DWB"),
          svg("rect", { x: sensor - 16, y: 193, width: a0 + 58 - sensor + 16, height: 14, fill: "var(--stone)" }), svg("rect", { x: sensor - 20, y: 178, width: 18, height: 44, fill: "var(--mid)" }),
          svg("text", { x: (sensor + a0) / 2 - 2, y: 184, "text-anchor": "middle", class: "name" }, "ribbon")] : []),
        ...board(a0, 40, aw, 262, wide ? "STEVAL-MKIGIBV2" : "MKIGIBV2"), ...board(x0, 52, xw, 236, "XIAO ESP32S3"),
        svg("rect", { x: x0 + xw / 2 - 25, y: 276, width: 50, height: 22, fill: "var(--stone)" }), svg("text", { x: x0 + xw / 2, y: 292, "text-anchor": "middle", class: "name" }, "USB-C"),
        svg("rect", { x: a0 + 30, y: 172, width: aw - 60, height: 56, fill: "var(--fill)", stroke: "var(--line)" }),
        svg("text", { x: a0 + aw / 2, y: 195, "text-anchor": "middle", class: "name" }, "J1"),
        svg("text", { x: a0 + aw / 2, y: 215, "text-anchor": "middle", class: "name", style: "font-weight:600" }, chosen.j1.join(", ")),
      ];
      for (const s of [...SIGNALS.filter((s) => s !== chosen), chosen]) {
        const on = s === chosen, wire = svg("g", { style: "cursor:pointer", click: () => choose(s.id) });
        for (const d of routes(s)) wire.append(svg("path", { d, fill: "none", stroke: "transparent", "stroke-width": 14 }), on ? svg("path", { d, fill: "none", stroke: "var(--paper)", "stroke-width": 9 }) : "",
          svg("path", { d, fill: "none", stroke: `var(--${s.colour})`, "stroke-width": on ? 4 : 1.8, "stroke-opacity": on ? 1 : .42, "stroke-dasharray": s.unused ? "7 5" : null, "stroke-linejoin": "round" }));
        items.push(wire);
      }
      const dot = (x, y, s, label, inside, first) => {
        const on = s === chosen, r = on ? 6.5 : 4;
        items.push(svg("g", s ? { style: "cursor:pointer", click: () => choose(s.id) } : {},
          first ? svg("rect", { x: x - r, y: y - r, width: 2 * r, height: 2 * r, fill: on ? `var(--${s.colour})` : "var(--paper)", stroke: s ? `var(--${s.colour})` : "var(--mid)", "stroke-width": 1.6 })
            : svg("circle", { cx: x, cy: y, r, fill: on ? `var(--${s.colour})` : "var(--paper)", stroke: s ? `var(--${s.colour})` : "var(--mid)", "stroke-width": 1.6 }),
          label ? svg("text", { x: x + 11 * inside, y: y + 4.5, "text-anchor": inside > 0 ? "start" : "end", style: on ? "font-weight:600;fill:var(--ink)" : null }, label) : null));
      };
      for (let pin = 1; pin <= 24; pin++) {
        const s = of((q) => q.dil.includes(pin));
        dot(...dil(pin), s, { 1: "1 VDD", 2: "2 VDDIO" }[pin] ?? (s ? `${s.id} ${pin}` : ""), pin <= 12 ? 1 : -1, pin === 1);
      }
      for (const name of [...LEFT, ...RIGHT]) dot(...pad(name), of((q) => q.pad === name), name, LEFT.includes(name) ? 1 : -1);
      drawing.setAttribute("viewBox", `0 0 ${w} ${HEIGHT}`);
      drawing.replaceChildren(...items);
    }
    function tell() {
      const s = chosen, way = { XIAO: "XIAO → sensor", sensor: "sensor → XIAO", both: "shared" }[s.from];
      facts.set([["XIAO pad", s.pad, s.gpio === undefined ? "no GPIO" : `GPIO${s.gpio} in the firmware`], ["Adapter pin", s.dil.map(header).join(" and "), `ribbon contact ${s.j1.join(" and ")}`], ["Level", s.level, s.note], ["Direction", way]]);
      text.replaceChildren(...[["What it carries", s.carries], ["Check without USB", s.off], ["Check with USB", s.on]].map(([name, words]) => el("p", { style: "margin-top:8px" }, el("b", { style: "font-weight:600" }, `${name}. `), words)));
    }
    kit.layout(host, {
      title: "Follow one wire",
      controls: [pick, el("p", { style: "color:var(--soft);font-size:13.5px" }, "Or select a wire in the picture. The dashed wire is not needed.")],
      picture: [stage], results: [facts.element, text],
      note: "Pins from the firmware and the ST schematic, levels from the sensor datasheet and the SPI mode. The levels were not measured on this bench. Check without USB: continuity test of a multimeter.",
    });
    tell();
    /* Between a phone and a wide page the box needs less than the height kept for a phone. */
    const box = host.closest("[data-widget]"), fit = () => { const w = box.clientWidth; box.style.minHeight = w > 440 && w <= 678 ? "800px" : ""; };
    new ResizeObserver(() => { fit(); draw(); }).observe(stage);
  });
})();
