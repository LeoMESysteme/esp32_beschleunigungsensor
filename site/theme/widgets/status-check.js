/* figure: docs/assets/fault-places.svg, height 544, phone 932
   Set the lines of the status reply as on your screen and read where the fault sits. States and counters: main/shell_commands.cpp, main/xyz_capture.cpp. */
(() => {
  "use strict";
  const PLACES = ["Wires, supply", "Sensor FIFO", "SPI transfer", "Check on core 1", "Capture ring", "USB or Wi-Fi", "PC program"];
  const STATES = ["idle", "recording", "finished", "initialising", "unavailable"], COUNTERS = ["fifo", "spi", "tag", "dropped"];
  /* place: index in PLACES, null for none. row: anchor of the table row in the page. */
  const FINDINGS = {
    ready: { title: "Ready, nothing is measured yet", ok: true, row: "sensor-ready", cause: "The sensor answers and waits. The node measures, learns and detects only while a program has the data port open.", steps: ["Start the recorder or the live view on the data port (MI_00)."] },
    healthy: { title: "Healthy recording", ok: true, row: "sensor-ready", cause: "The sensor answers and no counter has counted. Samples must grow between two status calls.", steps: ["If the PC still reports an error, search for its message on this page."] },
    wires: { title: "The sensor does not answer correctly", place: 0, row: "sensor-id-is-not-0x7b", cause: "0x00 and 0xFF mean that the data line MISO stays low or high. Another value means that bits arrive wrong.", steps: ["Unplug USB and check all six signals against the pin table, CS and MISO first.", "Check the orientation of the ribbon cable.", "Plug in again and measure 3.3 V at VDD and VDDIO.", "The firmware reads the ID only once at start: press RESET after every change."] },
    starting: { title: "Still starting", place: 0, row: "sensor-unavailable", cause: "The sensor is set up right after a restart. This takes well under a second.", steps: ["Repeat status.", "If it stays like this, press RESET and read the firmware log on UART0."] },
    setup: { title: "The sensor answered, but its setup failed", place: 2, row: "sensor-unavailable", cause: "The ID was read at 1 MHz. A later step at 5 MHz failed, or the FIFO could not be switched off after a recording.", steps: ["Press RESET. The state stays unavailable until then.", "If it returns, shorten the wires and check the supply. The log on UART0 names the step."] },
    fifo: { title: "The sensor FIFO ran full", place: 1, row: "fifo-overrun", cause: "The XIAO read the sensor more than about 19 ms too late. This is a problem inside the node, not of the PC.", steps: ["Record again.", "If it returns, note what ran at the time (Wi-Fi, store stress, shell commands) and report it with the reply of status."] },
    spi: { title: "Reading the sensor failed", place: 2, row: "spi-errors", cause: "A transfer failed, the register check at the start found a wrong value, or the FIFO delivered nothing for 100 ms.", steps: ["Read the text behind the recorder's message, it names the case.", "Check supply and wires and shorten the jumpers.", "Test with spi clock 3 on the shell while nothing records. Below 2 MHz the node cannot read fast enough."] },
    tag: { title: "A sample arrived damaged", place: 3, row: "fifo-tag-errors", cause: "Every sample carries a tag with sensor, parity and position. One of them was wrong, so the recording ended.", steps: ["Flash the current firmware: versions before 2026-12-09 had this fault because of the INT1 output.", "Check and shorten the SPI wires."] },
    dropped: { title: "The receiver paused too long", place: 4, row: "dropped-blocks", cause: "The capture ring holds about 307 ms. The PC or the Wi-Fi took no data for longer than that.", steps: ["USB: plug the board directly into the PC, close heavy programs and other tabs.", "Wi-Fi: move the node closer to the access point or select mode monitor.", "Look at peak in the line Buffer: near 128 means that it was close."] },
    held: { title: "The recording ended, the PC has not taken the rest", place: 6, row: "state-finished", cause: "After the end the last frames wait for the program on the data port. Normally this state is over at once.", steps: ["Close the program that holds the data port.", "If the state stays, press RESET."] },
  };
  const model = {
    PLACES, STATES, COUNTERS, FINDINGS,
    diagnose({ id, state, counter }) {
      if (state === "initialising") return "starting";
      if (id !== "0x7B") return "wires";
      if (state === "unavailable") return "setup";
      if (counter !== "none") return counter;
      return state === "finished" ? "held" : state === "recording" ? "healthy" : "ready";
    },
    possible: ({ state, counter }) => state !== "recording" || counter === "none",
    reply: ({ id, state, counter }) => [`  Sensor   id ${id}, +/-2 g`, `  State    ${state}`, `  Errors   ${COUNTERS.map((c) => `${c} ${c === counter ? 1 : 0}`).join(", ")}`],
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("status-check", (host, kit) => {
    const { el } = kit, seen = { id: "0x7B", state: "idle", counter: "dropped" }, picks = {};
    /* A counter ends the recording, so "recording" shows only zeros: the older choice gives way. */
    const set = (key) => (v) => {
      seen[key] = v;
      if (!model.possible(seen)) { const [other, value] = key === "state" ? ["counter", "none"] : ["state", "idle"]; seen[other] = value; picks[other].value = value; }
      draw();
    };
    const chain = el("ol", { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(98px,1fr));gap:6px;margin:0;padding:0;list-style:none" }), reply = el("div", { style: "margin:14px 0 0;padding:10px 12px;border:1px solid var(--line);font:min(13.5px, 3vw)/1.6 var(--mono);white-space:pre;overflow-x:auto" });
    const verdict = el("div", { "aria-live": "polite", style: "margin-top:14px" });
    function draw() {
      const key = model.diagnose(seen), f = FINDINGS[key], bad = !f.ok;
      chain.replaceChildren(...PLACES.map((name, i) => el("li", { style: `margin:0;padding:7px 8px;font:14px/1.3 var(--din);border:${i === f.place ? "2px solid var(--alert);color:var(--alert);font-weight:600" : "1px solid var(--line);color:var(--soft)"}` }, name, i === f.place ? el("span", { style: "display:block;font-size:13px" }, "look here") : null)));
      reply.replaceChildren(...model.reply(seen).map((line, i) => { const wrong = bad && [seen.id !== "0x7B", ["unavailable", "finished", "initialising"].includes(seen.state), seen.counter !== "none"][i]; return el("div", { style: wrong ? "color:var(--alert);font-weight:600" : "color:var(--ink)" }, line); }));
      verdict.replaceChildren(el("p", { style: `font:600 18px/1.3 var(--din);${bad ? "color:var(--alert)" : ""}` }, f.title), el("p", { style: "margin-top:4px" }, f.cause),
        el("ol", { style: "margin:8px 0 0;padding-left:22px" }, f.steps.map((s) => el("li", { style: "margin:0 0 3px" }, s))), el("p", { style: "margin-top:8px" }, el("a", { href: `#${f.row}` }, "Go to this row of the table")));
    }
    kit.layout(host, {
      title: "Read your status reply",
      controls: [kit.choice({ label: "Sensor id", options: [["0x7B", "0x7B"], ["0x00", "0x00"], ["0xFF", "0xFF"], ["0x3D", "other"]], value: seen.id, input: set("id") }),
        picks.state = kit.choice({ label: "State", options: STATES.map((s) => [s, s]), value: seen.state, input: set("state") }),
        picks.counter = kit.choice({ label: "Counter that is not 0", options: [["none", "all 0"], ...COUNTERS.map((c) => [c, c])], value: seen.counter, input: set("counter") })],
      picture: [chain, reply], results: [verdict],
      note: "Type status on the shell port and set the three lines as on your screen. The counters belong to the last recording and stay until the next one starts. The causes follow from the firmware, the remedies from the bench tests of this project.",
    });
    /* Between a phone and a wide page the box needs less than the height kept for a phone. */
    const box = host.closest("[data-widget]"), fit = () => { const w = box.clientWidth; box.style.minHeight = w > 440 && w <= 678 ? "760px" : ""; };
    new ResizeObserver(fit).observe(chain);
    draw();
  });
})();
