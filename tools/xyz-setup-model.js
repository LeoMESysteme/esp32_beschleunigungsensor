// Session and display values of the setup page, without any access to the document.
// docs/xyz-setup-protocol.md explains the replies.

/* Session: connect, read in a fixed interval, keep the last values after a loss. */
export class NodeSession {
  // onChange() runs after every change of the members below.
  constructor(onChange = () => {}, { intervalMs = 5000 } = {}) {
    this.onChange = onChange;
    this.intervalMs = intervalMs;
    this.state = "idle"; // idle, connecting, connected, lost
    this.transport = null;
    this.node = null; // { describe, read, status, at }
    this.error = null;
    this.busy = false;
    this.attempt = 0;
  }

  // open(): a promise of the transport. It may fail with the reason for the person.
  async connect(open) {
    await this.disconnect();
    const attempt = ++this.attempt;
    this.change({ state: "connecting", node: null, error: null });
    let transport = null;
    try {
      transport = await open();
      if (attempt !== this.attempt) { await transport.close(); return; }
      this.transport = transport;
      transport.onLost = (error) => {
        if (this.transport !== transport) return;
        clearTimeout(this.timer);
        this.transport = null;
        this.change({ state: this.node ? "lost" : "idle", busy: false, error });
      };
      const node = await readNode(transport);
      if (this.transport !== transport) return;
      this.change({ state: "connected", node });
      this.schedule();
    } catch (error) {
      if (attempt !== this.attempt) return;
      this.transport = null;
      await transport?.close();
      // The person closed the port list without a choice.
      this.change({ state: "idle", error: error.name === "NotFoundError" ? null : error });
    }
  }

  // A failed reading keeps the last values. The next one may succeed.
  async refresh() {
    const { transport } = this;
    if (!transport || !this.node || this.busy) return;
    clearTimeout(this.timer);
    this.change({ busy: true });
    let next;
    try {
      next = { node: await readNode(transport, this.node.describe.deviceId), error: null };
    } catch (error) { next = { error }; }
    if (this.transport !== transport) return;
    this.change({ busy: false, ...next });
    this.schedule();
  }

  schedule() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.refresh(), this.intervalMs);
  }

  async disconnect() {
    const { transport } = this;
    this.attempt++;
    clearTimeout(this.timer);
    this.transport = null;
    this.change({ state: "idle", node: null, error: null, busy: false });
    await transport?.close();
  }

  change(values) {
    Object.assign(this, values);
    this.onChange();
  }
}

// The three replies belong together: same node, no restart in between.
async function readNode(transport, deviceId, retry = true) {
  const ask = async (op, target) => {
    const reply = await transport.request(target ? { op, deviceId: target } : { op });
    if (!reply.ok) throw new Error(REFUSED[reply.error] ?? `The node refused "${op}": ${reply.error}.`);
    return reply;
  };
  const describe = await ask("describe", deviceId);
  const read = await ask("read", describe.deviceId);
  const status = await ask("status", describe.deviceId);
  if (read.bootId !== describe.bootId || status.bootId !== describe.bootId) {
    if (retry) return readNode(transport, deviceId, false);
    throw new Error("The node restarts again and again. Check its power supply.");
  }
  return { describe, read, status, at: Date.now() };
}

const REFUSED = {
  wrongDevice: "Another node answers on this port. Disconnect, then connect again.",
};

/* Values as text. null always means that the node does not know the value. */
export const UNKNOWN = "—";
const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });
const n = (value) => number.format(value);
const unitText = (unit) => unit.replace("m/s2", "m/s²");

export function duration(seconds) {
  // One day reads as 24 h, as in the presets.
  for (const [size, unit, from] of [[86400, "d", 172800], [3600, "h", 3600], [60, "min", 60]]) {
    if (seconds >= from && seconds % size === 0) return `${n(seconds / size)} ${unit}`;
  }
  return `${n(seconds)} s`;
}

const age = (seconds) => (seconds < 120 ? `${n(Math.round(seconds))} s`
  : seconds < 7200 ? `${Math.round(seconds / 60)} min` : `${(seconds / 3600).toFixed(1)} h`);

/* Presentation of the settings, by topic. Type, limits, unit and effect come from the node. A
   setting that is missing here appears with its key in the last topic.
   help, more: what it is, for the info card. up, down: what a larger or smaller value does.
   steps: stops of the slider inside the limits. shell: the command that sets the value. */
const percent = (v) => `${n(v * 100)} %`;
const zeroIsOff = (text) => (v) => (v === 0 ? "Off" : text(v));
const onOff = (v) => (v ? "on" : "off");
const time = (v) => { // 2h for the shell
  const [size, unit] = [[86400, "d"], [3600, "h"], [60, "m"], [1, "s"]].find(([step]) => v % step === 0);
  return `${v / size}${unit}`;
};
const GROUPS = {
  "Measurement": {
    "range_g": {
      label: "Measuring range", text: (v) => `±${n(v)} g`, help: "The largest acceleration the sensor can show. Stronger shocks are cut off.",
      more: "1 g is the pull of gravity. It always acts on the sensor and uses up part of the range.",
      up: "room for strong shocks", down: "weak vibration is resolved better", shell: (v) => `range ${v}`,
    },
    "spectrum.interval_s": {
      label: "Spectrum interval", text: zeroIsOff(duration), help: "Time over which the node averages one frequency spectrum.",
      more: "A spectrum shows how strong each vibration frequency is. The monitoring profile computes none, so the interval waits for a full-rate capture.",
      up: "calmer spectra, fewer of them", down: "faster, but noisier", steps: [0, 1, 2, 5, 10, 30, 60, 300, 600, 1800, 3600], shell: (v) => `spectrum ${v}`,
    },
  },
  "Learning": {
    "monitor.mode": {
      label: "Learning mode", names: { continuous: "Continuous", fixed: "Fixed" }, help: "Whether the node keeps learning after it is armed.",
      more: "Continuous follows a machine whose normal level drifts slowly. It can also learn a slowly growing fault as normal. Fixed keeps the first result.",
      shell: (v) => `trigger mode ${v}`,
    },
    "monitor.learn_s": {
      label: "Learning time", help: "How long the node listens to normal operation before it can report events.",
      more: "Let the machine run normally during this time, in every operating state it has. A change starts the learning anew.",
      up: "more operating states are known", down: "ready sooner, more false events",
      steps: [30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 28800, 43200, 86400, 172800, 259200, 604800], shell: (v) => `trigger learn ${time(v)}`,
    },
    "monitor.horizon_s": {
      label: "Memory", help: "How far back the continuous learning looks. Older windows drop out.",
      more: "The shell calls it horizon. It has no effect in the fixed mode.",
      up: "follows slowly, remembers rare states", down: "adapts quickly, forgets rare states",
      steps: [60, 300, 600, 1800, 3600, 7200, 14400, 28800, 43200, 86400], shell: (v) => `trigger horizon ${time(v)}`,
    },
  },
  "Trigger": {
    "monitor.enabled": {
      label: "Event triggers", help: "Whether unusual windows start an event.", more: "Learning continues while the triggers are off.", shell: (v) => `trigger ${onOff(v)}`,
    },
    "monitor.drop": {
      label: "Drop triggers", help: "Whether an unusually low level also starts an event.",
      more: "Useful when a machine must not stop or run empty. Turn it off when pauses are normal.", shell: (v) => `trigger drop ${onOff(v)}`,
    },
    "monitor.k": {
      label: "Margin", help: "Distance from the normal range to the trigger.",
      more: "Counted in spreads: one spread is the learned width of the normal fluctuation. An event ends at half the margin.",
      up: "fewer events, weak faults are missed", down: "more events, also harmless ones", steps: [0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 15, 20], shell: (v) => `trigger k ${v}`,
    },
    "monitor.quantile": {
      label: "Normal range", text: percent, help: "Share of the learned windows below the upper edge of the normal range.",
      more: "The lower edge leaves out the same share at the other end.",
      up: "rare strong windows count as normal", down: "only the usual level counts as normal",
      steps: [0.9, 0.95, 0.97, 0.98, 0.985, 0.99, 0.995, 0.998, 0.999], shell: (v) => `trigger quantile ${Number((v * 100).toFixed(4))}`,
    },
    "monitor.impact_z": {
      label: "Recurring impacts", text: zeroIsOff((v) => `${n(v)} σ`), help: "Rule B: lets impacts that recur in normal operation stay below the trigger.",
      more: "For machines that knock or clatter in normal operation. The node learns how strong these impacts usually are and triggers only on a clearly harder one, or when the level between the impacts rises for longer than it did while learning. A single impact must then be several times the learned impact level. Off uses the plain normal range. A change starts the learning anew.",
      up: "only much harder impacts count", down: "weaker extra impacts count too", steps: [0, 2, 3, 4, 5, 6, 8], shell: (v) => (v > 0 ? `trigger impact ${v}` : "trigger impact off"),
    },
    "monitor.floor_rms": {
      label: "Min. trigger, RMS", help: "The RMS trigger is never below this vibration level.",
      more: "RMS is the average strength of the vibration. On a very quiet machine the learned range is tiny, and this limit stops false events.",
      up: "quiet machines stay silent", down: "weak changes are reported", steps: [0, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 1.5, 2, 3, 5, 10], shell: (v) => `trigger floor rms ${v}`,
    },
    "monitor.floor_peak": {
      label: "Min. trigger, peak", help: "The peak trigger is never below this deflection.",
      more: "The peak is the strongest deflection within one second. Single knocks show here first.",
      up: "light knocks are ignored", down: "light knocks are reported", steps: [0, 0.2, 0.5, 1, 2, 3, 5, 10, 20, 50, 100], shell: (v) => `trigger floor peak ${v}`,
    },
    "monitor.floor_kurtosis": {
      label: "Min. trigger, kurtosis", help: "The kurtosis trigger is never below this spikiness.",
      more: "Kurtosis is about 1.5 for a pure sine, 3 for random noise and much higher with impacts, such as from a damaged bearing.",
      up: "only clear impacts count", down: "slight impacts count too", steps: [0, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30], shell: (v) => `trigger floor kurt ${v}`,
    },
    "monitor.rhythm_threshold": {
      label: "Impact rhythm", text: zeroIsOff((v) => `${n(v)} m/s²`), help: "Experimental: watches regular impacts and reports missing or extra ones.",
      more: "For machines that knock regularly, such as a press. The value is the strength from which an impact counts. While it is on, the rhythm replaces the peak and kurtosis triggers. RMS stays active.",
      up: "only strong impacts count", down: "weak impacts count too", steps: [0, 1, 2, 5, 10, 20, 30, 50, 75, 100], shell: (v) => `trigger rhythm ${v}`,
    },
  },
  "Event recording": {
    "monitor.pre_s": {
      label: "Before the trigger", help: "Raw data kept from before the event.", more: "It shows how the event began.",
      up: "more of the history", down: "smaller recordings", shell: (v) => `trigger pre ${v}`,
    },
    "monitor.post_s": {
      label: "Quiet time", help: "The event ends after this time without an unusual window.", more: "The raw data includes the quiet time.",
      up: "knocks in a row become one event", down: "each knock is its own event", steps: [1, 2, 3, 4, 5, 8, 10, 15, 20, 30, 45, 60], shell: (v) => `trigger post ${v}`,
    },
    "monitor.max_s": {
      label: "Longest event", help: "A longer event is ended here.", more: "The time counts from the trigger.",
      up: "long events stay in one piece", down: "smaller recordings", steps: [1, 2, 5, 10, 15, 20, 30, 45, 60, 120, 180, 300, 600], shell: (v) => `trigger max ${v}`,
    },
  },
  "Connection": {
    "acquisition.autostart": {
      label: "Start monitoring after boot", names: { true: "On", false: "Off" },
      help: "Starts autonomous monitoring after settings are restored at the next boot.",
      shell: (v) => `acquisition autostart ${v ? "on" : "off"}`,
    },
    "data.mode": {
      label: "Data format", names: { raw: "Full rate", monitor: "Monitoring", gsvmulti: "GSVmulti" }, help: "What the node sends to the receiver of the measurement.",
      more: "Full rate sends every sample, for recordings and XYZ Live. Monitoring sends values once per second and the raw data of events, for long runs. GSVmulti sends 10 text lines per second.",
      shell: (v) => `mode ${v}`,
    },
    "data.output": {
      label: "Data output", names: { usb: "USB", tcp: "Wi-Fi" }, help: "The way the measurement leaves the node.",
      more: "The shell calls Wi-Fi tcp. This page always uses the shell port on USB.", shell: (v) => `output ${v}`,
    },
  },
  "Sensor bus and processing": {
    "sensor.spi_clock_hz": {
      label: "SPI clock", text: (v) => `${n(v / 1e6)} MHz`, help: "Speed of the connection between sensor and node.", more: "10 MHz has no timing margin.",
      up: "data arrives faster", down: "safer with long wires", steps: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((v) => v * 1e6), shell: (v) => `spi clock ${v / 1e6}`,
    },
    "sensor.spi_burst": {
      label: "SPI transfer", names: { dma: "DMA", poll: "Polling" }, help: "How the node fetches the samples. DMA takes less computing time.", shell: (v) => `spi ${v}`,
    },
    "processing.resampler": {
      label: "Resampler", names: { dsp: "ESP-DSP", plain: "Plain loop" }, help: "Code that converts the sensor rate to the processing rate.", more: "ESP-DSP is faster. The plain loop is for comparisons.",
      shell: (v) => `resampler ${v}`,
    },
    "sensor.rate_hz": { label: "Sensor rate", help: "Nominal samples per second of the sensor." },
    "processing.rate_hz": { label: "Processing rate", help: "Samples per second of windows, spectra and event data." },
    "processing.window_samples": { label: "Window length", help: "Samples that form one RMS, peak and kurtosis value." },
    "spectrum.fft_size": { label: "FFT length", help: "Samples in one spectrum. It sets the frequency resolution." },
    "spectrum.fft_hop": { label: "FFT step", help: "Samples from one spectrum to the next." },
  },
};
const OTHER = "Other settings";

const EFFECTS = { now: "At once", nextWindow: "Next 1 s window", nextCapture: "Next capture", fixed: "Cannot change" };
const WHEN = { now: "at once", nextWindow: "from the next 1 s window", nextCapture: "from the next capture" };
const UNTIL = { now: "now", nextWindow: "the next 1 s window", nextCapture: "the next capture" };
const ORIGINS = { preset: "Preset", default: "Default", custom: "Changed", fixed: "Firmware" };
const SENSOR_REASONS = {
  sensorUnknown: "unsupported sensor", sensorNotDetected: "no sensor", sensorInitialising: "sensor is starting", sensorFailed: "sensor failed",
};
const reason = (code) => SENSOR_REASONS[code] ?? code;

function valueText(field, look, value) {
  if (value === null || value === undefined) return UNKNOWN;
  if (look.text) return look.text(value);
  if (typeof value === "boolean") return value ? "On" : "Off";
  if (typeof value === "string") return look.names?.[value] ?? value;
  if (field.unit === "s") return duration(value);
  return field.unit ? `${n(value)} ${unitText(field.unit)}` : n(value);
}

function allowedText(field, look) {
  const text = (value) => valueText(field, look, value);
  if (field.effect === "fixed") return "";
  if (field.type === "boolean") return "On, off";
  if (field.options) return field.options.map(text).join(", ");
  if (field.max === null || field.max === undefined) return field.min === null || field.min === undefined ? "No limit" : `From ${text(field.min)}`;
  const [from, to] = [text(field.min), text(field.max)].map((t) => t.split(" "));
  return `${from[1] === to[1] ? from[0] : from.join(" ")} to ${to.join(" ")}`;
}

// Stops of the slider: the steps inside the limits, the limits and the value that is set.
function stops(field, look, set) {
  if (field.type !== "integer" && field.type !== "number") return null;
  const { min, max } = field, whole = field.type === "integer" && min !== undefined && max - min <= 20;
  const steps = look.steps ?? (whole ? Array.from({ length: max - min + 1 }, (_, i) => min + i) : null);
  if (!steps) return null;
  const inside = steps.filter((v) => (min ?? v) <= v && v <= (max ?? v));
  return [...new Set([...inside, min, max, set].filter((v) => typeof v === "number"))].sort((a, b) => a - b);
}

// draft: { key: value } planned on the page, unknown to the node.
// [{ name, rows: [{ key, label, help, more, up, down, value, shown, set, active, origin, changed,
//    allowed, effect, pending, planned, editable, options, stops, note }] }]
// value, shown: what is wanted, from the draft or the node. A setting without a set value shows the active one.
export function settingGroups({ describe, read, status }, draft = {}) {
  const groups = Object.entries(GROUPS).map(([name, looks]) => ({ name, looks, keys: Object.keys(looks) }));
  const known = new Set(groups.flatMap((g) => g.keys));
  groups.push({ name: OTHER, looks: {}, keys: Object.keys(describe.fields).filter((key) => !known.has(key)) });
  return groups.map(({ name, looks, keys }) => ({
    name,
    rows: keys.filter((key) => describe.fields[key]).map((key) => {
      const field = describe.fields[key], value = read.fields[key] ?? {}, look = looks[key] ?? { label: key };
      const fixed = field.effect === "fixed", pending = read.pending.includes(key), planned = Object.hasOwn(draft, key);
      const text = (v) => valueText(field, look, v), set = fixed ? "" : text(value.set), active = text(value.active);
      const wanted = planned ? draft[key] : (fixed ? null : value.set) ?? value.active ?? null;
      return {
        key, set, active, pending, planned,
        label: look.label,
        help: look.help ?? "", more: look.more ?? "", up: look.up ?? "", down: look.down ?? "",
        value: wanted, shown: text(wanted),
        origin: ORIGINS[value.origin] ?? value.origin ?? UNKNOWN,
        changed: value.origin === "custom",
        transferable: !!field.transferable,
        allowed: allowedText(field, look),
        effect: EFFECTS[field.effect] ?? field.effect,
        editable: !!field.writable && !field.blocked && wanted !== null,
        options: (field.type === "boolean" ? [true, false] : field.options)?.map((v) => ({ value: v, text: text(v) })) ?? null,
        stops: stops(field, look, value.set),
        note: field.blocked ? `Blocked: ${reason(field.blocked)}`
          : planned ? `Now ${pending ? active : set}`
            : value.suspended === "monitoringProfile" ? "Paused while monitoring"
              : value.suspended ? `Paused: ${value.suspended}`
                : pending ? `${active} in use until ${UNTIL[field.effect] ?? "later"}`
                  : active === UNKNOWN && set !== UNKNOWN && !fixed && status.acquisition.samples ? "Not confirmed by the node" : "",
      };
    }),
  })).filter((group) => group.rows.length);
}

// { now, detail, changed: rows that differ from the preset, list: [{ name, summary, warning, mark }] }
export function presetView(node) {
  const { matches, lastApplied } = node.read.preset;
  const changed = matches ? [] : settingGroups(node).flatMap((g) => g.rows.filter((row) => row.changed && row.transferable).map((row) => ({ ...row, topic: g.name })));
  return {
    now: matches ?? "Own settings",
    detail: matches ? (lastApplied === matches ? "As applied" : "Same values as this preset") : lastApplied ? `Changed after ${lastApplied}` : "No preset applied",
    lastApplied, changed,
    list: Object.entries(node.describe.presets ?? {}).map(([name, { summary: text, warning }]) => ({
      name, summary: text.replaceAll("+/-", "±"), warning: warning?.replaceAll("+/-", "±") ?? "",
      mark: name === matches ? "In use" : name === lastApplied ? "Applied, then changed" : "",
    })),
  };
}

/* The line under the header: what a person checks first. level: ok, warn, bad or "". */
const SENSOR_STATES = {
  ok: ["Ready", "ok"], initialising: ["Starting", "warn"], notDetected: ["Not detected", "bad"],
  unknown: ["Unsupported sensor", "bad"], failed: ["Failed, restart the node", "bad"],
};
const PHASES = { off: ["Triggers off", "warn"], learning: ["Learning", "warn"], armed: ["Armed", "ok"], event: ["Event active", "bad"] };
const hex = (id) => `0x${id.toString(16).toUpperCase().padStart(2, "0")}`;

export function summary({ describe, status }) {
  const { sensor, learning, acquisition, trigger, events } = status;
  const [sensorText, sensorLevel] = SENSOR_STATES[sensor.state] ?? [sensor.state, "warn"];
  const problems = quality(status);
  const [phase, phaseLevel] = PHASES[learning.phase] ?? [learning.phase, "warn"];
  const band = learning.bandSource === "restored" ? "Band restored after restart" : learning.bandSource ? "Band learned since start" : "";
  const progress = `${n(learning.learnedWindows)} of ${n(learning.learnWindows)} windows`;
  const running = acquisition.state === "recording";
  // Before the first capture "off" is only the start value. monitor.enabled tells whether triggers are on.
  const measured = learning.phase !== null && (running || learning.phase !== "off");
  return [
    {
      label: "Sensor", value: sensorText, level: sensorLevel,
      detail: sensor.type ? `${sensor.type}, ID ${hex(sensor.id)}` : sensor.id === null ? "No answer on SPI" : `ID ${hex(sensor.id)}`,
    },
    {
      label: "Capture", value: CAPTURE_STATES[acquisition.state] ?? acquisition.state,
      level: running ? "ok" : describe.measurement.available ? "" : "bad",
      detail: !describe.measurement.available ? reason(describe.measurement.reason)
        : running ? PROFILES[acquisition.profile] ?? acquisition.profile ?? "" : "No measurement runs",
    },
    {
      label: "Data quality", level: problems.length ? "bad" : acquisition.samples ? "ok" : "",
      value: problems.length ? problems.join(", ") : acquisition.samples ? "No errors" : "No capture yet",
      detail: acquisition.samples ? (running ? "Current capture" : "Last capture") : "Counted during a capture",
    },
    // Without a capture the phase is the one of the last capture, and nothing is monitored.
    !measured ? { label: "Monitoring", value: "Not started", level: "", detail: band || "Starts with a capture" }
      : !running ? {
        label: "Monitoring", value: "Paused", level: "", detail: learning.phase === "learning" ? `Learned ${progress}` : `Last state: ${phase.toLowerCase()}`,
      } : {
        label: "Monitoring", value: phase, level: phaseLevel,
        detail: learning.phase === "learning" ? progress : `${band}${learning.thresholdsHeld ? ", thresholds held" : ""}`,
        progress: learning.phase === "learning" ? learned(learning) : null,
      },
    {
      label: "Last event", value: trigger ? triggerText(trigger) : events ? UNKNOWN : "None", level: "",
      detail: trigger ? `${since(status, trigger)}, ${n(events)} since start` : `${n(events)} since start`,
    },
  ];
}

export const learned = ({ learnedWindows, learnWindows }) => (learnWindows ? Math.min(1, learnedWindows / learnWindows) : 0);

/* What a person should look at, most important first: [{ level, title, text, topic }]. topic: the
   group of settings that belongs to it. */
export function findings(node) {
  const { describe, read, status } = node, { sensor, acquisition, learning, trigger } = status;
  const list = [], add = (level, title, text, topic = "") => list.push({ level, title, text, topic });
  const problem = {
    notDetected: "Check the wiring and the 3.3 V supply, then restart the node.",
    unknown: "This firmware cannot measure with it. The trigger settings still work.",
    failed: "Restart the node. If it fails again, check the wiring.",
  }[sensor.state];
  if (problem) add("bad", sensor.state === "unknown" ? `Unsupported sensor, ID ${hex(sensor.id)}` : `Sensor ${sensor.state === "failed" ? "failed" : "not detected"}`, problem);
  if (trigger?.active && acquisition.state === "recording") add("bad", "Event active", `${triggerText(trigger)}. It started ${since(status, trigger)}.`, "Trigger");
  const problems = quality(status);
  if (problems.length) add("bad", problems.join(", "), `Data of the ${acquisition.state === "recording" ? "current" : "last"} capture is missing or damaged.`);
  if (read.stored.errors) add("bad", "Saving failed", `${n(read.stored.errors)} write error${read.stored.errors === 1 ? "" : "s"}. Settings may be lost after a restart.`);
  const groups = settingGroups(node);
  for (const { name, rows } of groups) {
    for (const row of rows) if (row.pending) add("warn", `${row.label} waits`, `${row.active} is in use, ${row.set} ${WHEN[describe.fields[row.key].effect] ?? "later"}.`, name);
  }
  const set = (key) => read.fields[key]?.set;
  if (set("monitor.enabled") === false) add("warn", "Event triggers are off", "The node learns but reports no events.", "Trigger");
  if (set("monitor.post_s") > set("monitor.max_s")) {
    add("warn", "Quiet time is longer than the longest event", "The time limit ends every event first.", "Event recording");
  }
  const preset = describe.presets?.[read.preset.matches ?? read.preset.lastApplied];
  if (preset?.warning) add("warn", `Limit of ${read.preset.matches ?? read.preset.lastApplied}`, `${preset.warning.replaceAll("+/-", "±").replace(/^./, (c) => c.toUpperCase())}.`, "Preset");
  if (!problem && describe.measurement.available && acquisition.state !== "recording") {
    add("", "Nothing is monitored at the moment", learning.phase === null ? "The node has not measured since it started." : "No capture runs.");
  }
  return list;
}

function quality({ errors, losses }) {
  return [
    [errors.fifoOverruns, "FIFO overrun"], [errors.spi, "SPI error"], [errors.tag, "tag error"],
    [losses.blocks, "lost block"], [losses.windows, "lost window"], [losses.eventFrames, "lost event frame"],
  ].filter(([count]) => count).map(([count, name]) => `${n(count)} ${name}${count === 1 ? "" : "s"}`);
}

/* Side column */
const PROFILES = { full: "Full rate", monitoring: "Monitoring" };
const CAPTURE_STATES = {
  idle: "Idle", starting: "Starting", recording: "Recording", finished: "Finishing", unavailable: "Not possible",
};
const TRIGGER_REASONS = {
  above: "above", below: "below", sustained: "sustained above", rhythmMissing: "Expected impact missing", rhythmExtra: "Additional impact", rhythmStrength: "Impact strength changed",
};
const FEATURES = { rms: "RMS", peak: "peak", kurtosis: "kurtosis" };

export function captureRows({ status: { acquisition, learning, uptimeUs } }) {
  return [
    ["Samples", n(acquisition.samples)],
    ["Estimated rate", acquisition.rateHz === null ? UNKNOWN : `${n(acquisition.rateHz)} Hz`],
    learning.rhythm !== "off" && ["Impact rhythm", learning.rhythm],
    ["Node running for", age(uptimeUs / 1e6)],
  ].filter(Boolean);
}

export function storedRows({ read: { stored } }) {
  return [
    ["Settings", !stored.settings ? "Nothing saved, defaults" : stored.unsavedChanges ? "Change not saved yet" : "Saved"],
    ["Learned band", stored.band ? "Saved" : "Not saved"],
    ["Write errors", n(stored.errors)],
  ];
}

function triggerText({ axis, feature, value, reason: why, threshold }) {
  if (!axis) return TRIGGER_REASONS[why] ?? why;
  return `${axis.toUpperCase()} ${FEATURES[feature] ?? feature} ${n(value)} ${TRIGGER_REASONS[why] ?? why} ${n(threshold)}${feature === "kurtosis" ? "" : " m/s²"}`;
}
const since = (status, trigger) => `${age((status.uptimeUs - trigger.measuredAtUs) / 1e6)} ago`;

// [[name, x, y, z]], null before the first window
export function windowRows({ status: { window } }) {
  if (!window) return null;
  const cells = (values, digits) => values.map((v) => (v === null ? UNKNOWN : v.toFixed(digits)));
  return [["RMS", ...cells(window.rms, 3)], ["Peak", ...cells(window.peak, 3)], ["Kurtosis", ...cells(window.kurtosis, 2)]];
}

/* Draft: values planned on the page. Nothing here changes the node. */
const lookOf = (key) => Object.values(GROUPS).find((looks) => looks[key])?.[key] ?? { label: key };
const FACTORS = { s: 1, sec: 1, m: 60, min: 60, h: 3600, d: 86400 };

// The value of a typed text, or null: "2 h", "90", "99.5 %", "3,5 spreads", "off".
export function parseValue(key, field, typed) {
  const match = /^±?\s*(\d+(?:[.,]\d+)?|[.,]\d+)\s*(.*)$/.exec(typed.trim().toLowerCase());
  if (!match) return /^off$/i.test(typed.trim()) && field.min === 0 && lookOf(key).text?.(0) === "Off" ? 0 : null;
  const unit = match[2], own = (field.unit ?? "").toLowerCase();
  let factor = 1;
  if (own === "s") factor = unit ? FACTORS[unit] : 1;
  else if (own === "hz") factor = unit === "hz" ? 1 : unit === "khz" ? 1e3 : 1e6; // shown in MHz
  else if (lookOf(key).text === percent) factor = unit && unit !== "%" ? undefined : 0.01;
  else if (unit && ![own, own.replace("2", "²"), own.replace(/s$/, "")].includes(unit)) return null;
  return factor === undefined ? null : Number((Number(match[1].replace(",", ".")) * factor).toPrecision(9));
}

// Why the node would not take the value, or "".
export function valueError(key, field, value) {
  const allowed = () => `Allowed: ${allowedText(field, lookOf(key))}`;
  if (field.options) return field.options.includes(value) ? "" : allowed();
  if (field.type === "boolean") return typeof value === "boolean" ? "" : allowed();
  if (typeof value !== "number" || !Number.isFinite(value)) return allowed();
  if (value < (field.min ?? -Infinity) || value > (field.max ?? Infinity)) return allowed();
  return field.type === "integer" && !Number.isInteger(value) ? "Use a whole number" : "";
}

// Without the values the node already has. The rest belongs to this node only.
export function pruneDraft({ describe, read }, draft) {
  return Object.fromEntries(Object.entries(draft).filter(([key, value]) => describe.fields[key]?.writable && read.fields[key]?.set !== value));
}

// What the changes mean: { changes: [{ key, label, from, to, when, command }], notes: [{ level, text, key }], commands }
export function reviewDraft(node, draft) {
  const { describe, read, status } = node, has = (key) => Object.hasOwn(draft, key);
  const want = (key) => (has(key) ? draft[key] : read.fields[key]?.set);
  const changes = settingGroups(node, draft).flatMap((g) => g.rows).filter((row) => row.planned).map((row) => ({
    key: row.key, label: row.label, from: row.pending ? row.active : row.set, to: row.shown, when: row.effect,
    command: lookOf(row.key).shell?.(row.value) ?? "",
  }));
  const notes = [], note = (key, level, text) => notes.push({ key, level, text });
  if (want("data.mode") === "gsvmulti" && want("data.output") === "tcp" && (has("data.mode") || has("data.output"))) {
    note("data.output", "bad", "GSVmulti works over USB only. Choose USB or another data format.");
  }
  if ((has("monitor.post_s") || has("monitor.max_s")) && want("monitor.post_s") > want("monitor.max_s")) {
    note("monitor.post_s", "warn", "The quiet time is longer than the longest event, so the time limit ends every event first.");
  }
  if (has("sensor.spi_clock_hz") && want("sensor.spi_clock_hz") >= 1e7) note("sensor.spi_clock_hz", "warn", "10 MHz has no timing margin. Watch the data quality.");
  if (has("monitor.learn_s") || has("monitor.mode")) note("monitor.learn_s", "warn", `The node learns anew. It reports no events for ${duration(want("monitor.learn_s"))}. Let the machine run normally during this time.`);
  if (has("range_g")) note("range_g", "", "The learned band stays in use. After a restart the node does not load a band that was saved with another range.");
  if (want("monitor.rhythm_threshold") > 0 && has("monitor.rhythm_threshold")) {
    note("monitor.rhythm_threshold", "", "The impact rhythm replaces the peak and kurtosis triggers. RMS stays active. Confirm the normal rhythm with trigger accept.");
  }
  if (changes.some(({ key }) => /^(data\.|sensor\.spi_)/.test(key)) && status.acquisition.state === "recording") {
    note("", "warn", "Data format, data output and SPI change only without a capture. Close the program that receives the measurement first.");
  }
  // GSVmulti needs USB at every moment, so the output changes first towards USB and last away from it.
  const first = want("data.output") === "usb" ? "data.output" : "data.mode", last = first === "data.mode" ? "data.output" : "data.mode";
  const order = (key) => (key === first ? -2 : key === last ? -1 : 0);
  const commands = [...changes].sort((a, b) => order(a.key) - order(b.key)).map((c) => c.command).filter(Boolean);
  return { changes, notes, commands, available: describe.operations?.validate === true };
}

// One request line holds 224 characters. Data format and output depend on each other and stay together.
export function checkRequests(deviceId, draft, limit = 224) {
  const message = (changes) => ({ op: "validate", deviceId, changes });
  const length = (changes) => `setup ${JSON.stringify({ ...message(changes), requestId: "q00000" })}`.length;
  const entries = Object.entries(draft).sort(([a], [b]) => Number(b.startsWith("data.")) - Number(a.startsWith("data.")));
  const parts = [];
  for (const [key, value] of entries) {
    const part = parts.at(-1);
    if (part && length({ ...part, [key]: value }) <= limit) part[key] = value; else parts.push({ [key]: value });
  }
  return parts.map(message);
}

const CHECK_ERRORS = {
  busy: "cannot change while a capture runs", blocked: "needs a working sensor", conflict: "does not fit another setting",
  readOnly: "cannot be changed", unknownField: "is unknown to this firmware", wrongType: "has the wrong form", outOfRange: "is outside the limits", notAllowed: "is not an allowed value",
};
// Asks the node whether it would take the draft. { level: ok, warn, bad or "", text, key }
export async function checkDraft(request, node, draft) {
  try {
    for (const message of checkRequests(node.describe.deviceId, draft)) {
      const reply = await request(message);
      if (reply.ok) continue;
      if (reply.error === "notSupported" || reply.error === "unknownOperation") return { level: "", text: "This node cannot check changes. The page checked the limits only.", key: "" };
      const key = reply.field ?? "", text = `${lookOf(key).label || "The change"} ${CHECK_ERRORS[reply.error] ?? `was refused: ${reply.error}`}.`;
      return { level: reply.error === "busy" ? "warn" : "bad", text, key };
    }
    return { level: "ok", text: "The node accepts these values.", key: "" };
  } catch (error) { return { level: "warn", text: `Not checked. ${error.message}`, key: "" }; }
}
