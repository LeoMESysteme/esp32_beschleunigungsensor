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
    this.writing = false; // while a request changes the node
    this.capturing = false; // that request starts or stops a capture
    this.writes = 0;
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
        this.change({ state: this.node ? "lost" : "idle", busy: false, writing: false, error });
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
    if (!transport || !this.node || this.busy || this.writing) return;
    clearTimeout(this.timer);
    this.change({ busy: true });
    const { writes } = this;
    let next;
    try {
      next = { node: await readNode(transport, this.node.describe.deviceId), error: null };
    } catch (error) { next = { error }; }
    // A write began meanwhile: this reading may hold values from before it.
    if (this.transport !== transport || this.writes !== writes) return;
    this.change({ busy: false, ...next });
    this.schedule();
  }

  // Sends one apply for changes that were checked against baseRev, then reads the node again. It
  // never repeats the request: after a lost reply only the reading can tell what arrived.
  // Returns the record for writeOutcome(), or null when nothing was sent.
  // changes: every value the person reviewed. request: how they are sent, from planRequest().
  // op: apply, or connection.apply for data format and output, from splitDraft().
  async write(changes, baseRev, request = { changes }, op = "apply") {
    const { transport, node } = this;
    if (!transport || !node || this.writing) return null;
    const { deviceId, bootId } = node.describe;
    const record = { deviceId, bootId, baseRev, changes: { ...changes }, request, reply: null, error: null, answeredAt: null };
    // The node remembers the last ID over a restart, so an ID must not come from a counter.
    const requestId = `w-${[...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("")}`;
    clearTimeout(this.timer);
    this.writes++;
    this.change({ writing: true, capturing: false, busy: false });
    try {
      record.reply = await transport.request({ op, requestId, deviceId, baseRev, ...request }, { timeoutMs: WRITE_TIMEOUT_MS });
    } catch (error) { record.error = error; }
    record.answeredAt = Date.now();
    await this.readBack(transport, deviceId);
    return record;
  }

  // Starts or stops the node's own capture, steps: ["start"], ["stop"] or both for a new capture.
  // Then reads the node again. A lost reply is not repeated: a program may have joined meanwhile.
  // Returns the record for captureOutcome(), or null when nothing was sent.
  async control(steps) {
    const { transport, node } = this;
    if (!transport || !node || this.writing) return null;
    const { deviceId } = node.describe, record = { deviceId, steps, step: "", stopped: false, reply: null, error: null, answeredAt: null };
    clearTimeout(this.timer);
    this.writes++;
    this.change({ writing: true, capturing: true, busy: false });
    try {
      for (const step of steps) {
        Object.assign(record, { step, reply: null });
        record.reply = await transport.request({ op: `acquisition.${step}`, deviceId }, { timeoutMs: WRITE_TIMEOUT_MS });
        // After a stop another program may go on with the capture. Then nothing starts.
        if (!record.reply.ok || (step === "stop" && record.reply.acquisition.owner !== null)) break;
        record.stopped = step === "stop";
      }
    } catch (error) { record.error = error; }
    record.answeredAt = Date.now();
    await this.readBack(transport, deviceId);
    return record;
  }

  // The end of a request that changed the node.
  async readBack(transport, deviceId) {
    if (this.transport !== transport) return;
    let next;
    try {
      next = { node: await readNode(transport, deviceId), error: null };
    } catch (error) { next = { error }; }
    if (this.transport !== transport) return;
    this.change({ writing: false, ...next });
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
    this.change({ state: "idle", node: null, error: null, busy: false, writing: false });
    await transport?.close();
  }

  change(values) {
    Object.assign(this, values);
    this.onChange();
  }
}

// The node replies when the change is saved, and gives up after 3 s.
const WRITE_TIMEOUT_MS = 8000;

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
   steps: stops of the slider inside the limits. least: smallest value besides 0, which the node
   checks but does not describe. shell: the command that sets the value. */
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
      label: "Recurring impacts", least: 2, text: zeroIsOff((v) => `${n(v)} σ`), help: "Rule B: lets impacts that recur in normal operation stay below the trigger.",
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
  // No thousands comma in an editable decimal value: typed back, 1,125 is a decimal comma there.
  const text = field.type === "integer" || field.effect === "fixed" ? n(value) : n(value).replaceAll(",", "");
  return field.unit ? `${text} ${unitText(field.unit)}` : text;
}

function allowedText(field, look) {
  const text = (value) => valueText(field, look, value);
  if (field.effect === "fixed") return "";
  if (field.type === "boolean") return "On, off";
  if (field.options) return field.options.map(text).join(", ");
  if (field.max === null || field.max === undefined) return field.min === null || field.min === undefined ? "No limit" : `From ${text(field.min)}`;
  const [from, to] = [text(look.least ?? field.min), text(field.max)].map((t) => t.split(" "));
  return `${look.least ? `${text(0)}, or ` : ""}${from[1] === to[1] ? from[0] : from.join(" ")} to ${to.join(" ")}`;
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

// When a waiting value comes into use. One that needs the next capture holds back all others.
const waitsFor = ({ describe, read }, key) => (read.activation?.waiting === "nextCapture" ? "nextCapture" : describe.fields[key].effect);
const whenText = ({ status }, when) => (when === "nextWindow" && status.acquisition.state !== "recording" ? "as soon as a capture runs" : WHEN[when] ?? "later");

// draft: { key: value } planned on the page, unknown to the node.
// [{ name, rows: [{ key, label, help, more, up, down, value, shown, set, active, origin, changed,
//    allowed, effect, pending, planned, editable, options, stops, note }] }]
// value, shown: what is wanted, from the draft or the node. A setting without a set value shows the active one.
export function settingGroups(node, draft = {}) {
  const { describe, read, status } = node;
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
          : planned ? (pending ? `Set to ${set}, ${active} in use` : `Now ${set}`)
            : value.suspended === "monitoringProfile" ? "Paused while monitoring"
              : value.suspended ? `Paused: ${value.suspended}`
                : pending ? `${active} in use until ${UNTIL[waitsFor(node, key)] ?? "later"}`
                  : active === UNKNOWN && set !== UNKNOWN && !fixed && status.acquisition.samples ? "Not confirmed by the node" : "",
      };
    }),
  })).filter((group) => group.rows.length);
}

// What each preset is meant for, by its name in the firmware. A preset without an entry shows only
// the summary of the node.
const PRESET_USE = {
  "machine": "Machines that stay in one place, such as motors, pumps, fans and gearboxes",
  "rail-carbody": "Car body and cabinets of rail vehicles: equipment vibration up to a few hundred Hz",
  "rail-bogie": "Bogie frames of rail vehicles: excitation by wheel and track",
  "rail-axlebox": "Trials on axle boxes only. For regular use take a sensor for larger shocks",
};
export const SPEED_NOTE = "No preset is tied to a speed. The node learns the normal level at the speed the machine runs, so let it learn again after a lasting change of speed or load.";

// planned: name of the preset in the plan of the page.
// { now, detail, changed: rows that differ from the preset, list: [{ name, summary, warning, mark, inUse }] }
export function presetView(node, planned = null) {
  const { matches, lastApplied } = node.read.preset;
  const changed = matches ? [] : settingGroups(node).flatMap((g) => g.rows.filter((row) => row.changed && row.transferable).map((row) => ({ ...row, topic: g.name })));
  return {
    now: matches ?? "Own settings",
    detail: matches ? (lastApplied === matches ? "As applied" : "Same values as this preset") : lastApplied ? `Changed after ${lastApplied}` : "No preset applied",
    lastApplied, changed,
    list: Object.entries(node.describe.presets ?? {}).map(([name, { summary: text, warning }]) => ({
      name, use: PRESET_USE[name] ?? "", summary: text.replaceAll("+/-", "±"), warning: warning?.replaceAll("+/-", "±") ?? "",
      inUse: name === matches,
      mark: name === matches ? "In use" : name === planned ? "Planned" : name === lastApplied ? "Applied, then changed" : "",
    })),
  };
}

/* The line under the header: what a person checks first. level: ok, warn, bad or "".
   group: the node itself, or the machine it watches. A fault of the data must not look like one
   of the machine. */
export const NODE = "Node", MACHINE = "Machine";
const SENSOR_STATES = {
  ok: ["Ready", "ok"], initialising: ["Starting", "warn"], notDetected: ["Not detected", "bad"],
  unknown: ["Unsupported sensor", "bad"], failed: ["Failed, restart the node", "bad"],
};
const PHASES = { off: ["Triggers off", "warn"], learning: ["Learning", "warn"], armed: ["Armed", "ok"], event: ["Event active", "bad"] };
const hex = (id) => `0x${id.toString(16).toUpperCase().padStart(2, "0")}`;

export function summary({ describe, read, status }) {
  const { sensor, learning, acquisition, trigger, events } = status;
  const [sensorText, sensorLevel] = SENSOR_STATES[sensor.state] ?? [sensor.state, "warn"];
  const problems = quality(status), frames = lostFrames(status);
  const [phase, phaseLevel] = PHASES[learning.phase] ?? [learning.phase, "warn"];
  const band = learning.bandSource === "restored" ? "Band restored after restart" : learning.bandSource ? "Band learned since start" : "";
  const progress = `${n(learning.learnedWindows)} of ${n(learning.learnWindows)} windows`, limit = clipping({ read, status });
  const running = acquisition.state === "recording";
  // Before the first capture "off" is only the start value. monitor.enabled tells whether triggers are on.
  const measured = learning.phase !== null && (running || learning.phase !== "off");
  return [
    {
      group: NODE, label: "Sensor", value: sensorText, level: sensorLevel,
      detail: sensor.type ? `${sensor.type}, ID ${hex(sensor.id)}` : sensor.id === null ? "No answer on SPI" : `ID ${hex(sensor.id)}`,
    },
    {
      group: NODE, label: "Capture", value: CAPTURE_STATES[acquisition.state] ?? acquisition.state,
      level: running ? "ok" : describe.measurement.available ? "" : "bad",
      detail: !describe.measurement.available ? reason(describe.measurement.reason)
        : running ? PROFILES[acquisition.profile] ?? acquisition.profile ?? "" : "No measurement runs",
    },
    {
      group: NODE, label: "Data quality", level: problems.length ? "bad" : limit || frames ? "warn" : acquisition.samples ? "ok" : "",
      value: problems.length ? problems.join(", ") : limit ? `${limit.axes} at the range limit` : frames || (acquisition.samples ? "No errors" : "No capture yet"),
      detail: frames && !problems.length && !limit ? "Since the node started" : acquisition.samples ? (running ? "Current capture" : "Last capture") : "Counted during a capture",
    },
    // Without a capture the phase is the one of the last capture, and nothing is monitored.
    !measured ? { group: MACHINE, label: "Monitoring", value: "Not started", level: "", detail: band || "Starts with a capture" }
      : !running ? {
        group: MACHINE, label: "Monitoring", value: "Paused", level: "", detail: learning.phase === "learning" ? `Learned ${progress}` : `Last state: ${phase.toLowerCase()}`,
      } : {
        group: MACHINE, label: "Monitoring", value: phase, level: phaseLevel,
        detail: learning.phase === "learning" ? `${leftText({ read, status })}, ${progress}` : `${band}${learning.thresholdsHeld ? ", thresholds held" : ""}`,
        progress: learning.phase === "learning" ? learned(learning) : null,
      },
    {
      group: MACHINE, label: "Last event", value: trigger ? triggerText(trigger) : events ? UNKNOWN : "None", level: "",
      detail: trigger ? `${since(status, trigger)}, ${n(events)} since start` : `${n(events)} since start`,
    },
  ];
}

export const learned = ({ learnedWindows, learnWindows }) => (learnWindows ? Math.min(1, learnedWindows / learnWindows) : 0);

const inUse = (read, key) => read.fields[key]?.active ?? read.fields[key]?.set ?? null;
const windowSeconds = (read) => (inUse(read, "processing.window_samples") / inUse(read, "processing.rate_hz")) || 1;
// Time in round figures. The node counts only windows it can use, so the rest may take longer.
const rough = (seconds) => (seconds < 90 ? `${n(Math.max(10, Math.ceil(seconds / 10) * 10))} s`
  : seconds < 5400 ? `${n(Math.ceil(seconds / 60))} min` : seconds < 172800 ? `${n(Math.ceil(seconds / 1800) / 2)} h` : `${n(Math.ceil(seconds / 43200) / 2)} d`);
export function learningLeft({ read, status: { learning } }) {
  return Math.max(0, learning.learnWindows - learning.learnedWindows) * windowSeconds(read);
}
function leftText(node) {
  const left = learningLeft(node);
  return left ? `About ${rough(left)} left` : "Almost ready";
}

// Directions whose deflection reached the measuring range in the last window, or null.
const GRAVITY = 9.80665;
function clipping({ read, status: { window, acquisition } }) {
  const range = inUse(read, "range_g");
  if (!window || !range || acquisition.state !== "recording") return null;
  const axes = ["X", "Y", "Z"].filter((_, i) => window.peak[i] >= 0.95 * range * GRAVITY);
  return axes.length ? { axes: axes.join(", "), range } : null;
}

/* An event in words: what was unusual, by how much, and against which normal range. null without
   an event since the start. */
const UNUSUAL = {
  rms: { above: ["The vibration", "is stronger than normal"], below: ["The vibration", "is weaker than normal. The machine may have stopped or run without load"] },
  peak: { above: ["The strongest deflection", "is larger than normal, as from a knock"], below: ["The strongest deflection", "is smaller than normal"] },
  kurtosis: { above: ["The vibration", "is more spiky than normal, as with impacts"], below: ["The vibration", "is less spiky than normal"] },
};
const RHYTHM = {
  rhythmMissing: "An impact of the learned rhythm did not come.", rhythmExtra: "An additional impact came between those of the learned rhythm.",
  rhythmStrength: "The regular impacts have changed their strength.",
};
// Operating time behind the normal range. A continuous band uses only the windows of its memory.
function bandBasis({ read, status: { learning } }) {
  const windows = inUse(read, "monitor.mode") === "fixed" ? learning.bandWindows : Math.min(learning.bandWindows, inUse(read, "monitor.horizon_s") / windowSeconds(read) || Infinity);
  return windows ? `${rough(windows * windowSeconds(read))} of operation` : "";
}
export function explainTrigger({ read, status: { trigger, learning } }) {
  if (!trigger) return null;
  const { axis, feature, value, threshold, reason: why } = trigger;
  if (!axis) return RHYTHM[why] ?? triggerText(trigger);
  const [what, how] = UNUSUAL[feature]?.[why === "below" ? "below" : "above"] ?? ["A value", "is unusual"];
  const unit = feature === "kurtosis" ? "" : " m/s²", name = FEATURES[feature] ?? feature;
  const lines = [why === "sustained"
    ? `The level between the usual impacts in direction ${axis.toUpperCase()} stayed high for longer than while learning.`
    : `${what} in direction ${axis.toUpperCase()} ${how}.`];
  lines.push(`${name.replace(/^./, (c) => c.toUpperCase())} ${n(value)}${unit}, the trigger is at ${n(threshold)}${unit}.`);
  const floor = inUse(read, `monitor.floor_${feature}`);
  if (why === "above" && floor > 0 && Math.abs(threshold - floor) <= 1e-4 * floor) {
    lines.push("This is the lowest trigger from the settings, the learned range lies below it.");
  } else if (learning.bandSource) {
    const time = bandBasis({ read, status: { learning } }), basis = time && `, from ${time}`;
    lines.push(learning.bandSource === "restored" ? `The normal range was learned before the last restart${basis}.` : `The normal range was learned since the start${basis}.`);
  }
  return lines.join(" ");
}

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
  const problems = quality(status), limit = clipping(node);
  if (trigger?.active && acquisition.state === "recording") {
    add("bad", "Event active", `${explainTrigger(node)} It started ${since(status, trigger)}.${problems.length ? " Data is missing in this capture, so check the node before the machine." : ""}`, "Trigger");
  }
  if (problems.length) add("bad", problems.join(", "), `Data of the ${acquisition.state === "recording" ? "current" : "last"} capture is missing or damaged. This is a fault of the node or its connection, not of the machine.`);
  if (lostFrames(status)) add("warn", lostFrames(status), "Since the node started, the receiver was too slow for some raw data of events. Those recordings have gaps.");
  if (limit) add("warn", `${limit.axes} at the range limit`, `The last second reached ±${n(limit.range)} g. Stronger shocks are cut off. Choose a larger measuring range.`, "Measurement");
  if (learning.phase === "learning" && acquisition.state === "recording") {
    add("", "Learning what is normal", `${leftText(node)}. The node reports no events yet. Keep the machine in normal operation. A fault that is present now would be learned as normal.`, "Learning");
  }
  // Older firmware does not count them and stays off after an error.
  if (acquisition.errorStops) {
    add("warn", `${n(acquisition.errorStops)} measurement${acquisition.errorStops === 1 ? "" : "s"} broken off`,
      `Since the node started, last reason: ${acquisition.lastError ?? "unknown"}. ${acquisition.restarting ? "The node waits to measure again. " : ""}Nothing was monitored for a while each time.`);
  }
  if (read.stored.errors) add("bad", "Saving failed", `${n(read.stored.errors)} write error${read.stored.errors === 1 ? "" : "s"}. Settings may be lost after a restart.`);
  // A preset can leave a dozen values waiting. They wait for the same moment, so they share a line.
  const waiting = settingGroups(node).flatMap(({ name, rows }) => rows.filter((row) => row.pending).map((row) => ({ ...row, name, when: whenText(node, waitsFor(node, row.key)) })));
  if (waiting.length > 2) add("warn", `${waiting.length} settings wait`, `Saved, but not in use yet: ${waiting.map((row) => row.label).join("; ")}. In use ${waiting[0].when}.`);
  else for (const row of waiting) add("warn", `${row.label} waits`, `${row.active} is in use, ${row.set} ${row.when}.`, row.name);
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

// The node watches the machine: it measures, has learned what is normal and may trigger.
const PREVIEW_REFUSED = {
  sensorNotDetected: "The node finds no sensor. Check its wiring.", sensorInitialising: "The sensor is still starting. Try again in a moment.",
  sensorFailed: "The sensor does not answer as expected. Check its wiring, then restart the node.",
  sensorUnknown: "The node finds a sensor that it does not support.",
  sensorNotReady: "The sensor is not ready. Read the node again and look at its sensor state.",
  gsvmulti: "The data port sends text for GSVmulti. Close GSVmulti, then change the data format to Monitoring.",
  tcpOutput: "The data goes out by Wi-Fi. Disconnect the Wi-Fi receiver and stop the capture, then change the data output to USB.", restoring: "The node is still loading its settings. Try again in a moment.",
};
const PROFILE_NAMES = { monitoring: "Monitoring", full: "Full rate" };
// Reply of preview.start or an acquisition request with ok false: what stands in the way and what to do.
export function previewRefusal({ error, reason, owner, next, profile }, what = "the preview") {
  if (error === "busy" && next === "preview.start" && PROFILE_NAMES[profile]) {
    return `The node is already measuring with the profile ${PROFILE_NAMES[profile]}. Choose ${PROFILE_NAMES[profile]} to see that measurement.`;
  }
  if (error === "busy" && owner === "preview") return "Another preview is open. Close it, or wait a few seconds.";
  if (error === "busy" && owner === "classic") return "Another program uses the data port of the node. Close it, then start again.";
  return PREVIEW_REFUSED[reason] ?? (error === "busy" ? "The node is busy. Try again in a moment." : `The node refused ${what}: ${reason ?? error}.`);
}

/* The node's own capture. Firmware without the two requests needs shell commands. */
export const canCapture = ({ describe }) => describe.operations?.["acquisition.start"] === true && describe.operations?.["acquisition.stop"] === true;
// What the page can do with the capture now: "start", "stop" or "", and why not.
export function captureControl(node) {
  const { describe, status: { acquisition, data } } = node, { owner } = acquisition;
  if (!canCapture(node)) return { action: "", text: "" };
  if (owner === "autonomous") return { action: "stop", text: "" };
  if (!owner && acquisition.restarting) return { action: "stop", text: "The last capture ended with an error. The node waits to start the next one." };
  if (owner === "preview") return { action: "", text: "The USB preview runs this capture. It ends with the preview." };
  if (owner) return { action: "", text: "Another program runs this capture. Close it to end the capture." };
  if (!describe.measurement.available) return { action: "", text: PREVIEW_REFUSED[describe.measurement.reason] ?? "The node cannot measure now." };
  if (data.mode === "gsvmulti") return { action: "", text: "The data port sends text for GSVmulti. Choose another data format first." };
  return { action: "start", text: "" };
}
// What became of a record of NodeSession.control(), judged by the last reading of the node.
export function captureOutcome(record, node) {
  const { deviceId, steps = [], step, stopped, reply, error, answeredAt } = record;
  const known = !!node && node.describe.deviceId === deviceId && node.at >= answeredAt;
  const measures = known && !!node.status.acquisition.owner;
  const now = known ? `The node ${measures ? "measures" : "does not measure"} now.` : "The next reading shows whether the node measures. Connect again if the connection is lost.";
  const before = stopped && step === "start" ? "The earlier capture was stopped." : "";
  if (!reply) return { level: "warn", title: "No answer", text: [error?.message, before, "The request is not repeated.", now].filter(Boolean).join(" ") };
  if (!reply.ok) return { level: "bad", title: step === "start" ? "The capture did not start" : "The capture did not stop", text: [previewRefusal(reply, "the request"), before, now].filter(Boolean).join(" ") };
  const { owner } = reply.acquisition;
  if (step === "start") return known && !measures ? { level: "bad", title: "The capture ended again", text: "Read the node again and look at the data quality." } : { level: "ok", title: "The node measures", text: "It goes on when you disconnect." };
  if (owner === null) return { level: "ok", title: "The capture has ended", text: "The node watches nothing until the next start." };
  if (owner === "autonomous") return { level: "warn", title: "The capture has not ended yet", text: "Read the node again in a moment." };
  // A restart ends here, because a new capture could not start beside the other program.
  if (steps.includes("start")) return { level: "bad", title: "No new capture started", text: `${owner === "preview" ? "The USB preview" : "Another program"} shares the earlier capture and goes on with it until it closes. After that the node measures nothing. Close ${owner === "preview" ? "the preview" : "that program"}, then start the capture again.` };
  return { level: "warn", title: "The capture goes on", text: owner === "preview" ? "The USB preview shares it. It ends with the preview." : "Another program shares it. It ends when that program closes." };
}

export const watching = ({ read, status }) => status.acquisition.state === "recording" && status.learning.phase === "armed"
  && read.fields["monitor.enabled"]?.set !== false;

// Of the capture. The node counts lost event frames since its start instead, so they stay apart.
const lostFrames = ({ losses }) => (losses.eventFrames ? `${n(losses.eventFrames)} lost event frame${losses.eventFrames === 1 ? "" : "s"}` : "");
function quality({ errors, losses }) {
  return [
    [errors.fifoOverruns, "FIFO overrun"], [errors.spi, "SPI error"], [errors.tag, "tag error"],
    [losses.blocks, "lost block"], [losses.windows, "lost window"],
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

// The value of a typed text, or null: "2 h", "90", "99.5 %", "3,5 spreads", "off". A comma is a
// decimal separator, except in whole numbers, where the page itself writes thousands: "3,690 s" is 3690 s.
export function parseValue(key, field, typed) {
  const text = typed.trim().toLowerCase();
  const plain = field.type === "integer" ? text.replace(/^[1-9]\d{0,2}(?:,\d{3})+(?![\d,])/, (grouped) => grouped.replaceAll(",", "")) : text;
  const match = /^±?\s*(\d+(?:[.,]\d+)?|[.,]\d+)\s*(.*)$/.exec(plain);
  if (!match) return /^off$/i.test(typed.trim()) && field.min === 0 && lookOf(key).text?.(0) === "Off" ? 0 : null;
  const unit = match[2], own = (field.unit ?? "").toLowerCase();
  let factor = 1;
  if (own === "s") factor = unit ? FACTORS[unit] : 1;
  else if (own === "hz") factor = unit === "hz" ? 1 : unit === "khz" ? 1e3 : 1e6; // shown in MHz
  else if (lookOf(key).text === percent) factor = unit && unit !== "%" ? undefined : 0.01;
  else if (unit && ![own, own.replace("2", "²"), own.replace(/s$/, ""), own.replace("sigma", "σ")].includes(unit)) return null;
  return factor === undefined ? null : Number((Number(match[1].replace(",", ".")) * factor).toPrecision(9));
}

// Why the node would not take the value, or "".
export function valueError(key, field, value) {
  const allowed = () => `Allowed: ${allowedText(field, lookOf(key))}`;
  if (field.options) return field.options.includes(value) ? "" : allowed();
  if (field.type === "boolean") return typeof value === "boolean" ? "" : allowed();
  if (typeof value !== "number" || !Number.isFinite(value)) return allowed();
  if (value < (field.min ?? -Infinity) || value > (field.max ?? Infinity) || (value !== 0 && value < lookOf(key).least)) return allowed();
  return field.type === "integer" && !Number.isInteger(value) ? "Use a whole number" : "";
}

// The node keeps numbers in single precision and sends seven digits.
const same = (a, b) => a === b || (typeof a === "number" && typeof b === "number" && Math.abs(a - b) <= 1e-6 * Math.max(Math.abs(a), Math.abs(b)));

// Without the values the node already has. The rest belongs to this node only.
export function pruneDraft({ describe, read }, draft) {
  return Object.fromEntries(Object.entries(draft).filter(([key, value]) => describe.fields[key]?.writable && !same(read.fields[key]?.set, value)));
}

/* A preset in the plan. Its values are planned like any others, so the review lists each of them.
   The node also gets the name, or it would still name the preset before as the one applied last. */
// All or nothing: { draft, problems }. The draft holds the values the node does not have yet.
export function presetPlan(node, name) {
  const values = node.describe.presets?.[name]?.values, { fields } = node.describe;
  if (!values) return { draft: null, problems: [`This firmware does not tell the values of ${name}.`] };
  const open = Object.keys(values).filter((key) => !same(node.read.fields[key]?.set, values[key]));
  const problems = open.filter((key) => !fields[key]?.writable || fields[key].blocked).map((key) => `${lookOf(key).label} cannot be changed on this node now.`);
  return { draft: problems.length ? null : Object.fromEntries(open.map((key) => [key, values[key]])), problems };
}
// The preset of a plan, or null once none of its values is planned any more. An own value for one of
// its settings does not count.
export const plannedPreset = ({ describe }, draft, preset) => (Object.entries(describe.presets?.[preset]?.values ?? {})
  .some(([key, value]) => Object.hasOwn(draft, key) && same(draft[key], value)) ? preset : null);
// The members of validate and apply for a plan. The node takes the preset first and the changes on
// top, so a value of the preset that is not wanted has to be among the changes. The result is
// always the set values with the draft, as reviewed.
export function planRequest(node, draft, preset = null) {
  const name = plannedPreset(node, draft, preset);
  if (!name) return { changes: draft };
  const { values } = node.describe.presets[name], changes = {};
  for (const key of new Set([...Object.keys(values), ...Object.keys(draft)])) {
    const want = Object.hasOwn(draft, key) ? draft[key] : node.read.fields[key]?.set;
    if (!Object.hasOwn(values, key) || !same(want, values[key])) changes[key] = want;
  }
  return Object.keys(changes).length ? { preset: name, changes } : { preset: name };
}

// These settings start the learning anew.
const RELEARN = ["monitor.learn_s", "monitor.mode", "monitor.impact_z"];
// What the changes mean: { changes: [{ key, label, from, to, when, command }], notes: [{ level, text, key }], commands, relearns }
export function reviewDraft(node, draft, preset = null) {
  const { describe, read, status } = node, has = (key) => Object.hasOwn(draft, key);
  const want = (key) => (has(key) ? draft[key] : read.fields[key]?.set);
  const rows = settingGroups(node, draft).flatMap((g) => g.rows);
  const changes = rows.filter((row) => row.planned).map((row) => ({
    key: row.key, label: row.label, from: row.set, to: row.shown, when: row.effect,
    command: lookOf(row.key).shell?.(row.value) ?? "",
  }));
  const notes = [], note = (key, level, text) => notes.push({ key, level, text });
  const request = planRequest(node, draft, preset);
  if (request.preset) {
    const { values, warning } = describe.presets[request.preset], own = Object.keys(request.changes ?? {}).filter((key) => Object.hasOwn(values, key))
      .map((key) => `${lookOf(key).label} (${valueText(describe.fields[key], lookOf(key), request.changes[key])})`);
    note("", "", `These are the values of the preset ${request.preset}${own.length ? `, but with other values for: ${own.join("; ")}` : ""}. The other settings of the preset are in the node already.`);
    if (warning) note("range_g", "warn", `${warning.replaceAll("+/-", "±").replace(/^./, (c) => c.toUpperCase())}.`);
  }
  if (want("data.mode") === "gsvmulti" && want("data.output") === "tcp" && (has("data.mode") || has("data.output"))) {
    note("data.output", "bad", "GSVmulti works over USB only. Choose USB or another data format.");
  }
  if (has("data.output") && want("data.output") === "tcp") {
    note("data.output", "", "Wi-Fi has to be set up with wifi set on the shell port. The USB preview of this page works only with USB.");
  }
  if ((has("monitor.post_s") || has("monitor.max_s")) && want("monitor.post_s") > want("monitor.max_s")) {
    note("monitor.post_s", "warn", "The quiet time is longer than the longest event, so the time limit ends every event first.");
  }
  if (has("sensor.spi_clock_hz") && want("sensor.spi_clock_hz") >= 1e7) note("sensor.spi_clock_hz", "warn", "10 MHz has no timing margin. Watch the data quality.");
  const relearns = RELEARN.some(has);
  if (relearns) note(RELEARN.find(has), "warn", `The node learns anew. It reports no events for ${duration(want("monitor.learn_s"))}. Let the machine run normally during this time.`);
  if (has("range_g") && !relearns) note("range_g", "", "The learned band stays in use. After a restart the node does not load a band that was saved with another range.");
  if (want("monitor.rhythm_threshold") > 0 && has("monitor.rhythm_threshold")) {
    note("monitor.rhythm_threshold", "", "The impact rhythm replaces the peak and kurtosis triggers. RMS stays active. Confirm the normal rhythm with trigger accept.");
  }
  // The node takes a write as a whole, so the slowest value holds back the others.
  const effects = changes.filter(({ key }) => !key.startsWith("data.")).map(({ key }) => describe.fields[key].effect);
  const held = effects.includes("nextCapture") || read.activation?.waiting === "nextCapture";
  if (status.acquisition.state === "recording" && held && effects.includes("nextWindow")) {
    note("", "", "A capture runs. The node takes over waiting values together, so these wait for the next capture.");
  }
  const stops = changes.some(({ key }) => /^(data\.|sensor\.spi_)/.test(key)) && status.acquisition.state === "recording";
  const own = stops && status.acquisition.owner === "autonomous"; // the shell can stop only this one
  if (stops) {
    note("", "warn", `Data format, data output and SPI change only without a capture. ${own ? (canConnect(node) && canCapture(node) ? "Select Stop capture under Capture and memory first. The shell commands do it by themselves." : "The commands stop the capture of the node first.") : "Close the program that receives the measurement first."}`);
  }
  // GSVmulti needs USB at every moment, so the output changes first towards USB and last away from it.
  const first = want("data.output") === "usb" ? "data.output" : "data.mode", last = first === "data.mode" ? "data.output" : "data.mode";
  const order = (key) => (key === first ? -2 : key === last ? -1 : 0);
  // The shell works line by line. After "preset" it would hold an undone value for a moment, and one
  // of the learning settings would cost the learned range. Such a plan goes without the preset.
  const byName = request.preset && Object.keys(request.changes ?? {}).every(has), sent = byName ? request.changes ?? {} : draft;
  const commands = rows.filter(({ key }) => Object.hasOwn(sent, key)).sort((a, b) => order(a.key) - order(b.key))
    .map(({ key }) => lookOf(key).shell?.(sent[key])).filter(Boolean);
  if (byName) commands.unshift(`preset ${request.preset}`);
  if (own) {
    commands.unshift("acquisition stop");
    if (want("data.mode") !== "gsvmulti") commands.push("acquisition start"); // GSVmulti refuses it
  }
  return { changes, notes, commands, relearns, available: describe.operations?.validate === true };
}

export const canWrite = ({ describe }) => describe.operations?.apply === true && describe.operations?.validate === true;
// Data format and output have their own request, because they need a free data port.
export const canConnect = (node) => canWrite(node) && node.describe.operations["connection.apply"] === true;
// What the page writes now and with which operation, what it writes after that, and what older
// firmware takes only from the shell.
export function splitDraft(draft, node) {
  const part = (connection) => Object.fromEntries(Object.entries(draft).filter(([key]) => key.startsWith("data.") === connection));
  const settings = part(false), connection = part(true);
  if (!canConnect(node)) return { op: "apply", write: settings, next: {}, shell: connection };
  return Object.keys(settings).length ? { op: "apply", write: settings, next: connection, shell: {} }
    : { op: "connection.apply", write: connection, next: {}, shell: {} };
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
  badChecksum: "did not arrive complete", incomplete: "did not arrive complete",
};
const BUSY = { // the reason of a refused connection.apply
  dataPortOpen: "cannot change while a program is connected to the data port. Close that program, then write again",
  capture: "cannot change while a capture runs or a preview is open", queueFull: "cannot change at the moment. Write again",
};
function refusal({ error, field, reason }) {
  return `${lookOf(field ?? "").label || "The change"} ${(error === "busy" ? BUSY[reason] : null) ?? CHECK_ERRORS[error] ?? `was refused: ${error}`}.`;
}
// Asks the node whether it would take the draft. { level: ok, warn, bad or "", text, key, writable, busy }
// writable: the node takes the part the page can write, in one piece and on the revision that was read.
export async function checkDraft(request, node, draft, preset = null) {
  const { deviceId } = node.describe, { configRev } = node.read, { write, next, shell } = splitDraft(draft, node);
  const single = canWrite(node) && Object.keys(write).length > 0;
  const messages = single ? [{ op: "validate", deviceId, baseRev: configRev, ...planRequest(node, write, preset) }] : [];
  let writable = false;
  try {
    for (const message of [...messages, ...checkRequests(deviceId, single ? { ...next, ...shell } : draft)]) {
      const reply = await request(message);
      if (reply.ok && message === messages[0]) {
        if (reply.configRev !== configRev) return { level: "warn", text: "The settings of the node have changed. Read the node again.", key: "" };
        writable = true;
      }
      if (reply.ok) continue;
      if (reply.error === "notSupported" || reply.error === "unknownOperation") return { level: "", text: "This node cannot check changes. The page checked the limits only.", key: "" };
      const busy = reply.error === "busy";
      return { level: busy ? "warn" : "bad", text: refusal(reply), key: reply.field ?? "", ...(writable && { writable }), ...(busy && { busy, open: true }) };
    }
    return { level: "ok", text: "The node accepts these values.", key: "", ...(writable && { writable }) };
  } catch (error) { return { level: "warn", text: `Not checked. ${error.message}`, key: "", open: true }; }
}

// A review, its check and the confirmation of a healthy machine belong to one node, boot and revision.
export const reviewBasis = ({ describe, read }) => `${describe.deviceId} ${describe.bootId} ${read.configRev}`;
// The answer of the node to a check also depends on whether a capture runs.
export const checkBasis = (node) => `${reviewBasis(node)} ${node.status.acquisition.owner} ${node.status.acquisition.state}`;
// Whether an earlier write leaves the way free. An open answer has to be settled by a reading first.
export const answered = (outcome) => !outcome || outcome.settled || outcome.level === "ok";
// The write button. check: from checkDraft() with the draft and the checkBasis() it was made for. healthy:
// the basis for which the person confirmed that the machine runs normally.
export function mayWrite({ state, writing, error, node }, { draft, check, healthy, outcome }) {
  if (state !== "connected" || writing || error || !node || !answered(outcome)) return false;
  const basis = reviewBasis(node), { write } = splitDraft(draft, node);
  if (!Object.keys(write).length || !check?.writable || check.draft !== draft || check.basis !== checkBasis(node)) return false;
  return healthy === basis || !reviewDraft(node, write).relearns;
}

/* What became of a write. record: from NodeSession.write(). node: the last reading.
   { level: ok, warn or bad, title, text, settled }. Success needs a reading made after the reply
   that shows every value. settled: a later reading does not change the answer. */
const SAVE_PROBLEMS = { timeout: "the memory did not answer in time", blocked: "saving is blocked", unavailable: "the memory cannot be used" };
export function writeOutcome(record, node) {
  const { deviceId, bootId, baseRev, changes, request = {}, reply, error } = record, keys = Object.keys(changes);
  const wanted = { ...request.changes, ...changes }; // also the values that a preset must not change
  const names = (list) => list.map((key) => lookOf(key).label).join("; ");
  const nothing = (text, level = "bad") => ({ level, title: "Nothing was written", text, settled: true });
  if (reply && !reply.ok && reply.error !== "notSaved") {
    if (reply.error === "staleRevision") return nothing("The settings of the node were changed by something else in the meantime. Review the changes again.", "warn");
    if (reply.error === "wrongDevice") return nothing("Another node answered. Disconnect, then connect again.");
    return nothing((reply.problems ?? [reply]).map(refusal).join(" "));
  }
  if (!node || node.describe.deviceId !== deviceId || node.at < record.answeredAt) {
    const known = reply?.ok ? "The node took the changes, but they were not read back." : `It is not known whether the changes arrived. ${error?.message ?? ""}`.trim();
    return { level: "warn", title: "Not confirmed", text: `${known} The page compares the values at the next reading.`, settled: false };
  }
  const { read } = node, missing = Object.keys(wanted).filter((key) => !same(read.fields[key]?.set, wanted[key]));
  const renamed = !!request.preset && read.preset.lastApplied !== request.preset;
  const rebooted = node.describe.bootId !== bootId;
  if (missing.length || renamed) {
    if (!reply && keys.every((key) => missing.includes(key)) && read.configRev === baseRev) return nothing(`The changes did not reach the node. ${error?.message ?? ""}`.trim());
    return { level: "bad", title: "The node has other values", text: `Different from your changes: ${[...missing.map((key) => lookOf(key).label), ...(renamed ? ["name of the preset"] : [])].join("; ")}. ${rebooted ? "The node has restarted since. " : ""}Check the values and review the changes again.`, settled: true };
  }
  const count = `${keys.length} setting${keys.length === 1 ? "" : "s"}`;
  // The node may finish a save after it answered that it could not wait for it any longer.
  const savedLater = read.stored.savedRev >= (reply?.configRev ?? Infinity);
  if ((reply && !reply.ok && !savedLater) || read.stored.unsavedChanges) {
    const why = reply?.reason ?? read.stored.problem;
    return { level: "bad", title: "In use, but not saved", text: `The node could not save ${count}${why ? `: ${SAVE_PROBLEMS[why] ?? why}` : ""}. A restart brings the earlier values back.`, settled: true };
  }
  const waiting = keys.filter((key) => read.pending.includes(key)), from = whenText(node, read.activation?.waiting);
  const use = !waiting.length ? "" : ` Not in use yet: ${names(waiting)}. In use ${from}.`;
  return { level: "ok", title: `${count} written and read back`, text: `Saved as revision ${read.configRev}.${use}`, settled: !waiting.length };
}

/* Profile file: the transferable settings of one node as a plan for another one. It holds no device
   ID, no network data and no learned band. docs/xyz-setup.md describes the format. */
export const PROFILE_FORMAT = "xyz-setup-profile", PROFILE_VERSION = 1, PROFILE_BYTES = 65536;
const transferable = ({ describe }) => Object.keys(describe.fields).filter((key) => describe.fields[key].transferable);
const labels = (keys) => keys.map((key) => lookOf(key).label).join("; ");

// The set values of the last reading, without the plan of the page. null: a value is not known.
export function saveProfile(node) {
  const { describe, read } = node, keys = transferable(node);
  if (!keys.length || !describe.sensor.type || keys.some((key) => (read.fields[key]?.set ?? null) === null)) return null;
  return {
    format: PROFILE_FORMAT, formatVersion: PROFILE_VERSION, sensor: describe.sensor.type,
    preset: read.preset.matches ?? null, firmware: describe.firmware.version,
    settings: Object.fromEntries(keys.map((key) => [key, { value: read.fields[key].set, unit: describe.fields[key].unit }])),
  };
}

// All or nothing: { draft, problems, notes }. With a problem the draft is null, so a file is never
// taken over in part. notes name what the file leaves open.
export function loadProfile(text, node) {
  const refuse = (...problems) => ({ draft: null, problems, notes: [] }), { describe } = node;
  const object = (value) => typeof value === "object" && value !== null && !Array.isArray(value);
  let file;
  try { file = JSON.parse(text.replace(/^\uFEFF/, "")); } catch { return refuse("The file is damaged or is no profile."); }
  if (!object(file) || file.format !== PROFILE_FORMAT) return refuse("The file is no profile of this page.");
  if (file.formatVersion !== PROFILE_VERSION) return refuse("The profile has another format version. Use the page that saved it.");
  if (!object(file.settings) || !Object.keys(file.settings).length) return refuse("The profile holds no settings.");
  if (!describe.sensor.type || file.sensor !== describe.sensor.type) {
    return refuse(`The profile belongs to the sensor ${typeof file.sensor === "string" ? file.sensor.slice(0, 32) : "?"}, this node has ${describe.sensor.type ?? "no known sensor"}.`);
  }
  const problems = [], draft = {};
  for (const [key, entry] of Object.entries(file.settings)) {
    const field = Object.hasOwn(describe.fields, key) ? describe.fields[key] : null, name = field ? lookOf(key).label : key.slice(0, 64);
    if (!field) problems.push(`${name} is unknown to this node.`);
    else if (!field.transferable) problems.push(`${name} belongs to one node and cannot come from a profile.`);
    else if (field.blocked || !field.writable) problems.push(`${name} cannot be changed on this node now.`);
    else if (!object(entry) || !Object.hasOwn(entry, "value") || entry.unit !== field.unit) problems.push(`${name} has another unit or form.`);
    else {
      const error = valueError(key, field, entry.value);
      if (error) problems.push(`${name} does not fit. ${error}.`); else draft[key] = entry.value;
    }
  }
  if (problems.length) return refuse(...problems);
  const missing = transferable(node).filter((key) => !Object.hasOwn(draft, key));
  return { draft: pruneDraft(node, draft), problems, notes: missing.length ? [`Not in the profile, the node keeps its value: ${labels(missing)}.`] : [] };
}

/* Support file: what the page read last, for a question to somebody who is not at the node. It never
   names the node: only the members listed here are taken, and IDs and addresses are removed from
   them once more. docs/xyz-setup.md describes the file. */
export const SUPPORT_FORMAT = "xyz-setup-support", SUPPORT_VERSION = 1;
const SUPPORT_PARTS = {
  describe: ["firmware", "sensor", "measurement", "operations", "fields", "presets"],
  read: ["configRev", "activeRev", "stored", "preset", "pending", "activation", "fields"],
  status: ["uptimeUs", "sensor", "acquisition", "preview", "data", "errors", "losses", "learning", "events", "trigger", "window"],
};
const ENVELOPE = ["protocol", "requestId", "op", "ok", "deviceId", "bootId"]; // of every reply
const PRIVATE_KEY = /ssid|passw|secret|token|address|host|deviceid|bootid|requestid|previewid|^(ip|mac)$/i;
const PRIVATE_TEXT = /\b[0-9a-f]{2}(?:[:-][0-9a-f]{2}){5}\b|\besp-[0-9a-f]{12}\b|(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{1,4}\b|\b\d{1,3}(?:\.\d{1,3}){3}\b/gi;

export function supportFile(node, { simulated = false } = {}) {
  const { deviceId, bootId } = node.describe, omitted = [];
  const ids = [deviceId, deviceId.replace(/^esp-/, ""), bootId].filter(Boolean);
  const clean = (value) => {
    if (typeof value === "string") return ids.reduce((text, id) => text.replaceAll(id, "(removed)"), value).replace(PRIVATE_TEXT, "(removed)");
    if (Array.isArray(value)) return value.map(clean);
    if (typeof value !== "object" || value === null) return value;
    return Object.fromEntries(Object.entries(value).filter(([key]) => !PRIVATE_KEY.test(key)).map(([key, inner]) => [key, clean(inner)]));
  };
  const parts = Object.fromEntries(Object.entries(SUPPORT_PARTS).map(([part, keys]) => {
    omitted.push(...Object.keys(node[part]).filter((key) => !keys.includes(key) && !ENVELOPE.includes(key)).map((key) => `${part}.${key}`));
    return [part, clean(Object.fromEntries(keys.filter((key) => Object.hasOwn(node[part], key)).map((key) => [key, node[part][key]])))];
  }));
  return {
    format: SUPPORT_FORMAT, formatVersion: SUPPORT_VERSION, readAt: new Date(node.at).toISOString(), simulated, protocol: node.describe.protocol,
    state: summary(node).map(({ label, value, detail }) => clean(`${label}: ${value}. ${detail}`)),
    findings: findings(node).map(({ title, text }) => clean(`${title}. ${text}`)),
    omitted, ...parts,
  };
}

/* First start: the way from a connected node to one that watches its machine. A step that needs
   other settings has a plan for the review of the page: { preset } or { changes }. A step that
   needs a capture has the steps for NodeSession.control(). Firmware without these requests gets
   shell commands.
   choices: preset, healthy and copied are what the person chose, confirmed and took along. bootId
   and learned recognise a new learning run. events is the count when the knock test began.
   [{ id, title, done, text, commands, plan, capture, ... }]. The first step that is not done is the current one. */
export const GUIDE_START = { preset: null, healthy: false, copied: false, bootId: null, learned: 0, events: null };
export function guideSteps(node, choices) {
  const { describe, read, status } = node, { sensor, acquisition, learning, window, events, trigger } = status;
  const running = acquisition.state === "recording", problems = quality(status), limit = clipping(node);
  const sensorProblem = findings(node).find(({ title }) => /^(Unsupported sensor|Sensor )/.test(title));
  const start = [...(read.fields["data.mode"]?.set === "gsvmulti" ? ["mode monitor"] : []), "acquisition start"];
  // The shell stops only a capture of the node itself. One of a program or of the preview ends there.
  const preview = running && acquisition.owner === "preview", foreign = running && !preview && acquisition.owner !== "autonomous";
  const restart = !running || preview ? start : foreign ? [] : ["acquisition stop", ...start];
  const close = foreign ? " Another program runs this capture. Close it first, then the node can start its own."
    : preview ? " The USB preview runs this capture. Stop the preview first." : "";

  // Turns a step into a plan where the page can write the values.
  const byPage = (step, plan) => { if (canWrite(node)) Object.assign(step, { plan, commands: [], confirm: false }); };

  // Commands that only start or renew the capture. The page has buttons for the same.
  const capture = (step, commands) => {
    if (commands[0] === "mode monitor" && canConnect(node)) Object.assign(step, { plan: { changes: { "data.mode": "monitor" } }, commands: [], confirm: false, text: "The data port is set to text for GSVmulti, so the node cannot monitor. Change the data format first." });
    else if (!canCapture(node) || commands[0] === "mode monitor" || !commands.length) step.commands = commands;
    else if (!preview) step.capture = running ? ["stop", "start"] : ["start"];
  };

  const signal = { id: "signal", title: "Check the signal", done: false, commands: [] };
  if (sensorProblem) signal.text = `${sensorProblem.title}. ${sensorProblem.text}`;
  else if (!running) { signal.text = "Start a measurement in the node, so that values arrive."; capture(signal, start); }
  else if (!window) signal.text = "The capture has started. The first values arrive within a few seconds.";
  else if (problems.length) {
    signal.text = `${problems.join(", ")} in this capture. Check cable, wiring and power, then start a new capture.${close}`;
    capture(signal, restart);
  } else if (limit) signal.text = `${limit.axes} reached ±${n(limit.range)} g in the last second. Choose a larger measuring range or a preset for stronger vibration.`;
  else {
    signal.done = true;
    signal.text = `Values arrive without errors. RMS X ${window.rms[0].toFixed(3)}, Y ${window.rms[1].toFixed(3)}, Z ${window.rms[2].toFixed(3)} m/s².`;
  }

  // Own changes after the preset are allowed, or a larger range would lead back to the preset.
  const { matches, lastApplied } = read.preset, chosen = choices.preset;
  const preset = { id: "preset", title: "Choose a preset", done: false, commands: [], choose: true };
  if (!chosen) preset.text = "Choose what the node is mounted on. The preset sets measuring range, learning and triggers.";
  else if (matches !== chosen && lastApplied !== chosen) {
    const values = describe.presets?.[chosen]?.values;
    preset.text = `${chosen} is not in the node yet.${close}`;
    preset.commands = [...(running && !foreign && !preview ? ["acquisition stop"] : []), `preset ${chosen}`, ...(foreign ? [] : start)];
    preset.confirm = !values || RELEARN.some((key) => Object.hasOwn(values, key) && values[key] !== read.fields[key]?.set);
    if (canWrite(node)) {
      const { problems } = presetPlan(node, chosen);
      preset.text = `${chosen} is not in the node yet. ${problems.length ? problems.join(" ") : "Review its values, then write them."}`;
      byPage(preset, problems.length ? null : { preset: chosen });
    }
  } else if (running && read.pending.includes("range_g")) {
    preset.text = `The preset is set. Its measuring range applies from the next capture.${close}`;
    capture(preset, restart);
  } else {
    const own = matches === chosen ? [] : presetView(node).changed.map((row) => row.label.toLowerCase());
    preset.done = true;
    preset.text = `${chosen} is in the node${own.length ? `, with own values for ${own.join(", ")}` : ""}.`;
  }

  const ready = running && !preview && (learning.phase === "armed" || learning.phase === "event");
  const learn = { id: "learn", title: "Learn normal operation", done: ready && choices.healthy, commands: [], confirm: true };
  if (learn.done) learn.text = "The node knows the normal range and watches for unusual windows.";
  else if (read.fields["monitor.enabled"]?.set === false) { learn.text = "Event triggers are off, so the node would never report an event."; learn.commands = ["trigger on"]; learn.confirm = false; byPage(learn, { changes: { "monitor.enabled": true } }); }
  else if (!running || preview) { learn.text = `The node learns only while its own capture runs.${close}`; capture(learn, start); }
  else {
    learn.again = "baseline reset";
    if (ready) learn.text = `The node already has a normal range${learning.bandSource === "restored" ? " from before the last restart" : ""}. Confirm it, or let the node learn again.`;
    else {
      learn.text = `${leftText(node)}. ${foreign ? "Another program runs this capture. Keep it open until the node is ready." : "You can close this page meanwhile. Unplug the computer only if the node has its own supply."}`;
      learn.progress = learned(learning);
    }
  }

  const tested = choices.bootId === describe.bootId && choices.events !== null && events > choices.events;
  const knock = {
    id: "knock", title: "Test with a knock", done: tested, commands: [],
    text: tested ? `The node reported an event. ${trigger ? explainTrigger(node) : ""}`.trim()
      : "Knock once, firmly, on the machine near the sensor. An event should appear here within about 10 s. If nothing comes, knock harder: usual impacts of the machine stay below the trigger.",
  };

  const steps = [signal, preset, learn, knock];
  // A step counts only after the ones before it.
  for (let i = 1; i < steps.length; ++i) steps[i].done &&= steps[i - 1].done;
  const autostart = read.fields["acquisition.autostart"]?.set, all = knock.done, { stored } = read;
  const hand = {
    id: "hand", title: "Hand over", done: all && autostart !== false && choices.copied, commands: autostart === false ? ["acquisition autostart on"] : [],
    text: [all ? "The node is ready." : "The steps before this one are not finished. The summary shows the state now.",
      autostart === false ? "It does not start by itself after a power cut. Turn that on before you leave." : "Copy the summary for your records."].join(" "),
    summary: [
      ["Node", describe.deviceId], ["Firmware", describe.firmware.version], ["Preset", matches ?? (lastApplied ? `${lastApplied}, changed` : "Own settings")],
      ["Sensor", sensor.type ?? UNKNOWN], ["Normal range", !learning.bandSource ? "Not learned" : learning.phase === "learning" ? "Still learning" : `Learned from ${bandBasis(node)}`],
      ["Healthy run confirmed", choices.healthy ? "Yes" : "No"], ["Knock test", knock.done ? "Event reported" : "Not done"],
      ["Starts by itself", autostart === undefined ? UNKNOWN : autostart ? "Yes" : "No"],
      ["Settings", stored.unsavedChanges ? "Not saved yet" : stored.settings ? "Saved" : "Defaults"],
    ],
  };
  if (autostart === false) byPage(hand, { changes: { "acquisition.autostart": true } });
  steps.push(hand);
  return steps;
}

// Follows the node after a reading. A restart or a new learning run needs a new confirmation and a
// new knock test, which counts the events from the moment the node is ready.
export function followNode(node, choices) {
  const { bootId } = node.describe, { events, learning } = node.status;
  let next = { ...choices, bootId, learned: learning.learnedWindows };
  if (choices.bootId !== null && (choices.bootId !== bootId || learning.learnedWindows < choices.learned)) next = { ...next, healthy: false, copied: false, events: null };
  if (next.events === null && guideSteps(node, next)[2].done) next.events = events;
  return next;
}

// A node that has never measured and has nothing saved.
export const isFirstStart = ({ read, status }) => status.learning.phase === null && !status.acquisition.samples && !read.stored.settings;
