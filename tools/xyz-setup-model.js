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

/* Presentation of the settings. Type, limits, unit and effect come from the node. A setting
   that is missing here appears with its key in the last group. */
const percent = (v) => `${n(v * 100)} %`;
const zeroIsOff = (text) => (v) => (v === 0 ? "Off" : text(v));
const GROUPS = {
  "Measurement": {
    "range_g": { label: "Measuring range", text: (v) => `±${n(v)} g` },
    "spectrum.interval_s": { label: "Spectrum interval", text: zeroIsOff(duration) },
  },
  "Event detection": {
    "monitor.enabled": { label: "Event triggers" },
    "monitor.drop": { label: "Drop triggers" },
    "monitor.mode": { label: "Learning mode", names: { continuous: "Continuous", fixed: "Fixed" } },
    "monitor.learn_s": { label: "Learning time" },
    "monitor.horizon_s": { label: "Learning horizon" },
    "monitor.quantile": { label: "Normal range up to quantile", text: percent },
    "monitor.k": { label: "Margin above the normal range" },
    "monitor.floor_rms": { label: "Lowest trigger level, RMS" },
    "monitor.floor_peak": { label: "Lowest trigger level, peak" },
    "monitor.floor_kurtosis": { label: "Lowest trigger level, kurtosis" },
    "monitor.rhythm_threshold": { label: "Impact rhythm threshold", text: zeroIsOff((v) => `${n(v)} m/s²`) },
  },
  "Event recording": {
    "monitor.pre_s": { label: "Time before the event" },
    "monitor.post_s": { label: "Quiet time that ends an event" },
    "monitor.max_s": { label: "Longest event" },
  },
  "Connection": {
    "data.mode": { label: "Data format", names: { raw: "Full rate", monitor: "Monitoring", gsvmulti: "GSVmulti" } },
    "data.output": { label: "Data output", names: { usb: "USB", tcp: "Wi-Fi (TCP)" } },
  },
  "Sensor bus and processing": {
    "sensor.spi_clock_hz": { label: "SPI clock", text: (v) => `${n(v / 1e6)} MHz` },
    "sensor.spi_burst": { label: "SPI transfer", names: { dma: "DMA", poll: "Polling" } },
    "processing.resampler": { label: "Resampler", names: { dsp: "ESP-DSP", plain: "Plain loop" } },
    "sensor.rate_hz": { label: "Sensor rate" },
    "processing.rate_hz": { label: "Processing rate" },
    "processing.window_samples": { label: "Window length" },
    "spectrum.fft_size": { label: "FFT length" },
    "spectrum.fft_hop": { label: "FFT step" },
  },
};
const OTHER = "Other settings";

const EFFECTS = { now: "At once", nextWindow: "Next 1 s window", nextCapture: "Next capture", fixed: "Cannot change" };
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

// [{ name, rows: [{ key, label, set, active, origin, allowed, effect, note }] }]
export function settingGroups({ describe, read }) {
  const groups = Object.entries(GROUPS).map(([name, looks]) => ({ name, looks, keys: Object.keys(looks) }));
  const known = new Set(groups.flatMap((g) => g.keys));
  groups.push({ name: OTHER, looks: {}, keys: Object.keys(describe.fields).filter((key) => !known.has(key)) });
  return groups.map(({ name, looks, keys }) => ({
    name,
    rows: keys.filter((key) => describe.fields[key]).map((key) => {
      const field = describe.fields[key], value = read.fields[key] ?? {}, look = looks[key] ?? { label: key };
      const fixed = field.effect === "fixed";
      return {
        key,
        label: look.label,
        set: fixed ? "" : valueText(field, look, value.set),
        active: valueText(field, look, value.active),
        origin: ORIGINS[value.origin] ?? value.origin ?? UNKNOWN,
        allowed: allowedText(field, look),
        effect: EFFECTS[field.effect] ?? field.effect,
        pending: read.pending.includes(key),
        note: field.blocked ? `Blocked: ${reason(field.blocked)}`
          : value.suspended === "monitoringProfile" ? "Paused while monitoring"
            : value.suspended ? `Paused: ${value.suspended}`
              : read.pending.includes(key) ? "Not active yet" : "",
      };
    }),
  })).filter((group) => group.rows.length);
}

/* The line under the header: what a person checks first. level: ok, warn, bad or "". */
const SENSOR_STATES = {
  ok: ["Ready", "ok"], initialising: ["Starting", "warn"], notDetected: ["Not detected", "bad"],
  unknown: ["Unsupported sensor", "bad"], failed: ["Failed, restart the node", "bad"],
};
const PHASES = { off: ["Triggers off", "warn"], learning: ["Learning", "warn"], armed: ["Armed", "ok"], event: ["Event active", "bad"] };
const hex = (id) => `0x${id.toString(16).toUpperCase().padStart(2, "0")}`;

export function summary({ describe, read, status }) {
  const { sensor, learning, acquisition } = status;
  const [sensorText, sensorLevel] = SENSOR_STATES[sensor.state] ?? [sensor.state, "warn"];
  const { matches, lastApplied } = read.preset;
  const range = settingGroups({ describe, read }).flatMap((g) => g.rows).find((row) => row.key === "range_g");
  const problems = quality(status);
  const [phase, phaseLevel] = PHASES[learning.phase] ?? [learning.phase, "warn"];
  const band = learning.bandSource === "restored" ? "Band restored after restart" : learning.bandSource ? "Band learned since start" : "";
  const progress = `${n(learning.learnedWindows)} of ${n(learning.learnWindows)} windows`;
  return [
    { label: "Node", value: describe.deviceId, detail: `Firmware ${describe.firmware.version}`, level: "" },
    {
      label: "Sensor", value: sensorText, level: sensorLevel,
      detail: sensor.type ? `${sensor.type}, ID ${hex(sensor.id)}` : sensor.id === null ? "No answer on SPI" : `ID ${hex(sensor.id)}`,
    },
    {
      label: "Preset", value: matches ?? "Own settings", level: "",
      detail: lastApplied === null ? "None applied yet" : lastApplied === matches ? "As applied" : `Changed after ${lastApplied}`,
    },
    range && {
      label: "Measuring range", value: range.active === UNKNOWN ? range.set : range.active, level: range.pending ? "warn" : "",
      detail: range.pending ? `${range.set} from the next capture` : range.active === UNKNOWN ? "Not active yet" : "Active",
    },
    {
      label: "Data quality", level: problems.length ? "bad" : acquisition.samples ? "ok" : "",
      value: problems.length ? problems.join(", ") : acquisition.samples ? "No errors" : "No capture yet",
      detail: acquisition.samples ? (acquisition.state === "recording" ? "Current capture" : "Last capture") : "Counted during a capture",
    },
    // Without a capture the phase is the one of the last capture, and nothing is monitored.
    learning.phase === null ? { label: "Monitoring", value: "Not started", level: "", detail: band || "Starts with a capture" }
      : acquisition.state !== "recording" ? {
        label: "Monitoring", value: "Paused", level: "", detail: learning.phase === "learning" ? `Learned ${progress}` : `Last state: ${phase.toLowerCase()}`,
      } : {
        label: "Monitoring", value: phase, level: phaseLevel,
        detail: learning.phase === "learning" ? progress : `${band}${learning.thresholdsHeld ? ", thresholds held" : ""}`,
        progress: learning.phase === "learning" && learning.learnWindows ? Math.min(1, learning.learnedWindows / learning.learnWindows) : null,
    },
  ].filter(Boolean);
}

function quality({ errors, losses }) {
  return [
    [errors.fifoOverruns, "FIFO overrun"], [errors.spi, "SPI error"], [errors.tag, "tag error"],
    [losses.blocks, "lost block"], [losses.windows, "lost window"], [losses.eventFrames, "lost event frame"],
  ].filter(([count]) => count).map(([count, name]) => `${n(count)} ${name}${count === 1 ? "" : "s"}`);
}

/* Side column */
const CAPTURE_STATES = {
  idle: "Idle", starting: "Starting", recording: "Recording", finished: "Finishing", unavailable: "Not possible",
};
const TRIGGER_REASONS = {
  above: "above", below: "below", rhythmMissing: "Expected impact missing", rhythmExtra: "Additional impact", rhythmStrength: "Impact strength changed",
};
const FEATURES = { rms: "RMS", peak: "peak", kurtosis: "kurtosis" };

export function captureRows({ describe, status }) {
  const { acquisition } = status, { measurement, operations } = describe;
  return [
    ["State", `${CAPTURE_STATES[acquisition.state] ?? acquisition.state}${measurement.available ? "" : `: ${reason(measurement.reason)}`}`],
    ["Type", { full: "Full rate", monitoring: "Monitoring" }[acquisition.profile] ?? acquisition.profile ?? UNKNOWN],
    ["Samples", n(acquisition.samples)],
    ["Estimated rate", acquisition.rateHz === null ? UNKNOWN : `${n(acquisition.rateHz)} Hz`],
    ["Node running for", age(status.uptimeUs / 1e6)],
    ["Preview", operations["preview.start"] ? "Available" : "Not in this firmware"],
  ];
}

export function storedRows({ read: { stored } }) {
  return [
    ["Settings", !stored.settings ? "Nothing saved, defaults" : stored.unsavedChanges ? "Change not saved yet" : "Saved"],
    ["Learned band", stored.band ? "Saved" : "Not saved"],
    ["Write errors", n(stored.errors)],
  ];
}

export function eventRows({ status }) {
  const { trigger, events, learning } = status;
  const rows = [["Since start", n(events)]];
  if (learning.rhythm !== "off") rows.push(["Impact rhythm", learning.rhythm]);
  if (!trigger) return rows;
  const unit = trigger.feature === "kurtosis" ? "" : " m/s²";
  rows.push(["Last reason", trigger.axis
    ? `${trigger.axis.toUpperCase()} ${FEATURES[trigger.feature] ?? trigger.feature} ${n(trigger.value)} ${TRIGGER_REASONS[trigger.reason] ?? trigger.reason} ${n(trigger.threshold)}${unit}`
    : TRIGGER_REASONS[trigger.reason] ?? trigger.reason]);
  rows.push(["Last start", `${age((status.uptimeUs - trigger.measuredAtUs) / 1e6)} ago${trigger.active ? ", still active" : ""}`]);
  return rows;
}

// [[name, x, y, z]], null before the first window
export function windowRows({ status: { window } }) {
  if (!window) return null;
  const cells = (values, digits) => values.map((v) => (v === null ? UNKNOWN : v.toFixed(digits)));
  return [["RMS", ...cells(window.rms, 3)], ["Peak", ...cells(window.peak, 3)], ["Kurtosis", ...cells(window.kurtosis, 2)]];
}
