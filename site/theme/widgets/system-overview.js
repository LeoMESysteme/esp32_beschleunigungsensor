/* figure: docs/assets/system-overview.svg, height 785, phone 1198
   What each part of the node does and how much data leaves it. Constants: main/*.hpp. Rates: frame sizes of docs/usb-schnittstellen.md, section 4.1. */
(() => {
  "use strict";
  const RATE = 26667, BLOCK = 64, FRAME = 31, LINE = 35;       // FRAME: 7 bytes of envelope and 24 bytes of common header; LINE: one text line for GSVmulti
  const RAW = RATE / BLOCK * (FRAME + 4 + 6 * BLOCK), SPECTRA = 3 * (3 * (FRAME + 22) + 4 * 2049), VALUES = FRAME + 84 + FRAME + 48 + 9 * (FRAME + 60), EVENT = 1e4 / 24 * (FRAME + 4 + 6 * 24);      // EVENT: live frames of one block, 24 samples at 10 kHz
  const model = {
    SPI: RATE * 7, RAW, SPECTRA, VALUES, EVENT,
    /* Bytes per second that leave the node. */
    rate: (output, event) => output === "gsvmulti" ? 10 * LINE : (output === "full" ? RAW + SPECTRA : 0) + VALUES + (event ? EVENT : 0),
    /* state: main = in the firmware, branch, planned. page: where to read on. */
    BLOCKS: {
      sensor: { name: "Sensor", line: "IIS3DWB", state: "main", page: "docs/hardware/verdrahtung.md", read: "Wiring and electrical checks",
        text: "The IIS3DWB measures X, Y and Z 26,667 times per second with 16 bits each and keeps the samples in its own queue of 512 entries, the FIFO. The range is ±2, 4, 8 or 16 g. Today it sits on the ST evaluation board." },
      capture: { name: "Capture", line: "core 1", state: "main", page: "docs/firmware/datenpfad-und-verarbeitung.md#22-one-block-step-by-step", read: "One block, step by step",
        text: "A task on core 1 looks into the FIFO every 4 ms and reads each complete block of 64 samples over SPI at 5 MHz. When a sample is lost or damaged, it ends the recording and names the reason. It never skips one silently." },
      ring: { name: "Capture ring", line: "307 ms", state: "main", page: "docs/firmware/datenpfad-und-verarbeitung.md#31-the-capture-ring", read: "The capture ring",
        text: "128 blocks (48 KiB) wait here for the data task. That bridges a pause of the PC or the Wi-Fi of about 307 ms. A longer pause fills the ring and ends the recording with dropped 1. Monitoring sends no raw blocks and does not use it." },
      processing: { name: "Processing", line: "10 kHz, 1 s", state: "main", page: "docs/firmware/datenpfad-und-verarbeitung.md#6-window-statistics", read: "Window statistics",
        text: "The samples are resampled to exactly 10 kHz. Every 1 s window gives mean, minimum, maximum, RMS, peak and kurtosis per axis. In full rate a spectrum with 4096 points is computed as well." },
      monitor: { name: "Monitor", line: "band", state: "main", page: "docs/firmware/ereigniserkennung.md", read: "Event detection",
        text: "It learns what is normal for nine values (RMS, peak and kurtosis of each axis) and judges every window against this band. A value far outside starts an event. Learning runs only while a recording runs." },
      flash: { name: "Flash", line: "settings, band", state: "main", page: "docs/firmware/einsatzprofile.md#3-saved-settings-and-band", read: "Saved settings and band",
        text: "Settings, the last preset and the learned band are stored in the NVS partition. They survive a restart and a reflash. Measurements are never stored on the node." },
      memory: { name: "Event memory", line: "last 26 s", state: "main", page: "docs/firmware/ereigniserkennung.md#5-events", read: "Events",
        text: "The last 26 s of the 10 kHz signal stay in PSRAM. An event can therefore carry the raw signal from before its trigger: 2 s by default, 10 s at most." },
      data: { name: "Data task", line: "core 0", state: "main", page: "docs/usb-schnittstellen.md#4-the-data-port", read: "The data port",
        text: "A task on core 0 packs everything into numbered frames with a checksum and sends them on the USB data port or on TCP port 5001. The shell on the second USB port keeps working meanwhile." },
      receiver: { name: "Receiver", line: "PC", state: "main", page: "docs/quickstart.md", read: "Quickstart",
        text: "The recorder capture_xyz.py, the live view and GSVmulti run on the PC. The node measures only while such a program is connected. The input of the CAN Edge gateway for this node is still on a branch." },
      branch: { name: "On a branch", line: "not in main", state: "branch", page: "docs/fault-detection.md", read: "Every detection layer and its status",
        text: "Written, but not in the firmware of main: rule B for machines with recurring impacts, the bearing diagnosis core in C++, the start without a PC with its setup page, and the protocol with the CAN Edge gateway." },
      planned: { name: "Planned", line: "concept", state: "planned", page: "docs/firmware/intervallbetrieb-und-betriebsarten.md", read: "Interval mode",
        text: "Measure every 10 min to 1 h and sleep in between, speed and load as inputs, SD NAND as recorder, updates and settings over Wi-Fi. LoRa stays an option with very low priority." },
    },
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("system-overview", (host, kit) => {
    const { el, svg } = kit, { BLOCKS } = model, state = { output: "full", event: false }, box = host.closest("[data-widget]"), root = box.dataset.src.split("theme/widgets")[0];
    let chosen = "capture";
    const drawing = svg("svg", { role: "group", "aria-label": "Parts of the node" }), stage = el("div", {}, drawing), facts = kit.facts(), text = el("div", { "aria-live": "polite" });
    const size = (v) => v >= 1e9 ? `${kit.number(v / 1e9, 2)} GB` : v >= 1e6 ? `${kit.number(v / 1e6, 1)} MB` : v >= 1e4 ? `${kit.number(v / 1e3)} kB` : `${kit.number(v / 1e3, v < 1e3 ? 2 : 1)} kB`;
    const set = (key) => (v) => { state[key] = v; draw(); count(); };
    const nodes = {};
    for (const [id, b] of Object.entries(BLOCKS)) {
      const act = () => { chosen = id; draw(); tell(); };
      nodes[id] = svg("g", { role: "button", tabindex: "0", "aria-label": `${b.name}, ${b.line}`, style: "cursor:pointer", click: act, keydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); act(); } } });
    }
    const flows = svg("g"), frame = svg("g");
    drawing.append(frame, flows, ...Object.values(nodes));

    function draw() {
      const w = stage.clientWidth;
      if (!w) return;
      const wide = w >= 560, k = (w - 4) / 760, g = 20, half = (w - 4 - g) / 2, at = wide ? {
        sensor: [0, 74, 106, 104], capture: [156, 40, 98, 172], ring: [290, 40, 112, 62], processing: [290, 150, 112, 62], monitor: [434, 150, 98, 62], data: [566, 40, 84, 172], receiver: [682, 74, 78, 104],
        flash: [156, 236, 236, 48], memory: [414, 236, 236, 48], branch: [0, 318, 371, 48], planned: [389, 318, 371, 48],
      } : {
        sensor: [0, 0, w - 4, 46], capture: [0, 72, w - 4, 46], ring: [0, 144, half, 122], processing: [half + g, 144, half, 48], monitor: [half + g, 218, half, 48], data: [0, 292, w - 4, 46], receiver: [0, 364, w - 4, 46],
        flash: [0, 436, half, 48], memory: [half + g, 436, half, 48], branch: [0, 502, half, 48], planned: [half + g, 502, half, 48],
      };
      if (wide) for (const p of Object.values(at)) { p[0] *= k; p[2] *= k; }
      const high = wide ? 372 : 554, raw = state.output === "full", none = state.output === "gsvmulti", leaves = model.rate(state.output, state.event);
      stage.style.height = `${high}px`;
      drawing.setAttribute("viewBox", `-2 -2 ${w} ${high}`);
      const line = (d, rate, colour) => rate ? svg("path", { d, fill: "none", stroke: `var(--${colour})`, "stroke-width": Math.max(2, rate / 200000 * 22) }) : "";
      const [mid, right, left, low] = [(p) => p[0] + p[2] / 2, (p) => p[0] + p[2], (p) => p[0], (p) => p[1] + p[3]], across = (a, b, y, r, c) => line(`M${right(at[a])} ${y}H${left(at[b])}`, r, c), down = (a, b, x, r, c) => line(`M${x} ${low(at[a])}V${at[b][1]}`, r, c);
      const computed = none ? 0 : model.VALUES, lost = raw ? model.SPECTRA : 0, clip = state.event && !none ? model.EVENT : 0, tone = raw ? "blue" : "teal";
      flows.replaceChildren(...(wide ? [
        across("sensor", "capture", 126, model.SPI, "blue"), across("capture", "ring", 71, raw || none ? model.RAW : 0, "blue"), across("ring", "data", 71, raw ? model.RAW : 0, "blue"), across("capture", "processing", 181, model.RAW, "blue"),
        across("processing", "monitor", 181, model.VALUES, "teal"), across("monitor", "data", 181, computed, "teal"),
        line(`M${right(at.processing) - 14} ${at.processing[1]}V126H${left(at.data)}`, lost, "teal"), line(`M${right(at.data) - 40 * k} ${at.memory[1]}V${low(at.data)}`, clip, "teal"), across("data", "receiver", 126, leaves, tone),
      ] : [
        down("sensor", "capture", w / 2, model.SPI, "blue"), down("capture", "ring", mid(at.ring), raw || none ? model.RAW : 0, "blue"), down("capture", "processing", mid(at.processing), model.RAW, "blue"), down("processing", "monitor", mid(at.monitor), model.VALUES + lost, "teal"),
        down("ring", "data", mid(at.ring), raw ? model.RAW : 0, "blue"), down("monitor", "data", mid(at.monitor), computed + lost + clip, "teal"), down("data", "receiver", w / 2, leaves, tone),
      ]));
      frame.replaceChildren(wide ? svg("rect", { x: at.capture[0] - 14, y: 8, width: right(at.data) - at.capture[0] + 28, height: 290, fill: "none", stroke: "var(--line)" }) : "", wide ? svg("text", { x: at.capture[0], y: 28, class: "name" }, "XIAO ESP32S3") : "",
        wide ? svg("text", { x: (right(at.sensor) + at.capture[0] - 14) / 2, y: 108, "text-anchor": "middle" }, "SPI") : "");
      for (const [id, [x, y, bw, bh]] of Object.entries(at)) {
        const b = BLOCKS[id], on = id === chosen, idle = id === "ring" && state.output === "monitoring", top = wide && bh > 100 ? 26 : bh / 2 - 4;
        nodes[id].setAttribute("aria-pressed", String(on));
        nodes[id].replaceChildren(svg("rect", { x, y, width: bw, height: bh, fill: on ? "var(--fill)" : "var(--paper)", stroke: on ? "var(--ink)" : "var(--mid)", "stroke-width": on ? 2.4 : 1.2, "stroke-dasharray": b.state === "main" ? null : "6 4" }),
          svg("text", { x: x + bw / 2, y: y + top, "text-anchor": "middle", class: "name", style: "font-weight:600" }, b.name),
          svg("text", { x: x + bw / 2, y: y + top + 17, "text-anchor": "middle" }, idle ? "not used" : b.line));
      }
    }
    function count() {
      const v = model.rate(state.output, state.event);
      facts.set([["Leaves the node", `${size(v)}/s`, state.output === "gsvmulti" ? "10 text lines per second" : state.event ? "while the event lasts" : "no event running"], ["Per hour", size(v * 3600), state.event && state.output !== "gsvmulti" ? "if the event lasted that long" : "size of a recording"],
        ["Share of the sensor data", `${kit.number(v / model.SPI * 100, v / model.SPI < .1 ? 1 : 0)} %`, `${size(model.SPI)}/s arrive over SPI${state.output === "full" ? "; frame headers, values and spectra come on top" : ""}`]]);
    }
    function tell() {
      const b = BLOCKS[chosen], [page, anchor] = b.page.split("#");
      text.replaceChildren(el("p", { style: "margin-top:14px;font:600 16px var(--din)" }, b.name), el("p", {}, b.text, " ", el("a", { href: `${root}${page.replace(/\.md$/, ".html")}${anchor ? `#${anchor}` : ""}` }, b.read)));
    }
    kit.layout(host, {
      title: "What the node does with the signal",
      controls: [], picture: [stage], results: [facts.element, text],
      note: "Select a part to read what it does. Solid: in the firmware of main. Dashed: not in main. The width of a flow is its data rate, computed from the frame sizes at the nominal sample rate with spectra every second.",
    });
    const body = host.querySelector(".widget-body"), controls = host.querySelector(".widget-controls");
    body.style.gridTemplateColumns = "minmax(0, 1fr)";
    controls.style.cssText = "display:flex;flex-wrap:wrap;gap:6px 26px;align-items:end";
    controls.append(kit.choice({ label: "Data port sends", options: [["full", "Full rate"], ["monitoring", "Monitoring"], ["gsvmulti", "GSVmulti"]], value: state.output, input: set("output") }), kit.toggle({ label: "An event is running", input: set("event") }),
      kit.legend([["blue", "raw samples"], ["teal", "computed values, event data"]]));
    count(); tell();
    /* Between a phone and a wide page the box needs less than the height kept for a phone. */
    const fit = () => { const w = box.clientWidth; box.style.minHeight = w > 440 && w <= 678 ? "800px" : ""; };
    new ResizeObserver(() => { fit(); draw(); }).observe(stage);
  });
})();
