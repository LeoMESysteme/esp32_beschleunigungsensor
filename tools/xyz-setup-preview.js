// Frame layouts also used by XYZ Live. See docs/usb-schnittstellen.md.
const PREVIEW_STREAM_START = 32;
const PREVIEW_FINAL = 1;
const PREVIEW_PHASES = ["Off", "Learning", "Armed", "Event"];
const hexByte = (byte) => byte.toString(16).padStart(2, "0");

class PreviewFrames {
  constructor({ deviceId, bootId, profile }) {
    this.deviceId = deviceId;
    this.bootId = bootId;
    this.profile = profile;
    this.sequence = null;
    this.epoch = null;
    this.joined = false;
    this.ended = false;
    this.windows = 0;
    this.axes = null;
    this.raw = 0;
    this.eventSamples = 0;
    this.events = 0;
    this.gaps = 0;
    this.phase = "";
    this.parser = new Parser((...frame) => this.accept(...frame), () => this.gaps++);
  }

  feed(bytes) { this.parser.feed(bytes); }

  isClaimed(status) {
    return status.ok && status.deviceId === this.deviceId && status.bootId === this.bootId &&
      this.epoch !== null && status.acquisition?.epoch === this.epoch &&
      status.preview?.state === "streaming" && status.preview.profile === this.profile;
  }

  accept(type, bytes, offset, size) {
    if (this.ended) return;
    const body = offset + COMMON;
    const length = size - COMMON;
    const sequence = be32(bytes, offset + 4);
    if (type === T_ERROR) throw new Error(new TextDecoder().decode(bytes.subarray(body, body + length)));
    if (this.sequence === null) {
      if (sequence !== 0 || type !== T_INFO || decodeProfile(bytes, body, length) !== this.profile) {
        throw new Error("The data port did not send the requested preview INFO.");
      }
    } else if (this.epoch === null) {
      if (sequence !== 1 || type !== T_STATUS || length !== 48 ||
          bytes[body] !== PREVIEW_STREAM_START || bytes[body + 1] !== 1) {
        throw new Error("The data port did not confirm the preview claim.");
      }
      const device = "esp-" + Array.from(bytes.subarray(body + 4, body + 10), hexByte).join("");
      const boot = be32(bytes, body + 10).toString(16).padStart(8, "0");
      if (device !== this.deviceId || boot !== this.bootId) {
        throw new Error("The selected data port belongs to another node or boot.");
      }
      this.epoch = be32(bytes, body + 14);
      this.joined = bytes[body + 3] === 1;
    } else {
      if (sequence !== ((this.sequence + 1) >>> 0)) this.gaps++;
      if (type === T_STATS) {
        this.axes = statsAxes(bytes, body);
        this.windows++;
      } else if (type === T_RAW) {
        if (bytes[body] === 0) this.raw += be16(bytes, body + 2);
        if (bytes[body] === 1) this.eventSamples += be16(bytes, body + 2);
      } else if (type === T_EVENT && bytes[body] === 1) {
        this.events++;
      } else if (type === T_STATUS) {
        if (bytes[body] === PREVIEW_FINAL) this.ended = true;
        if (bytes[body] === 4 && length === 48) this.phase = PREVIEW_PHASES[bytes[body + 1]] ?? "";
      }
    }
    this.sequence = sequence;
  }
}

// A short deterministic stream for the page's offline simulator.
function demoPreviewFrames(profile, { deviceId, bootId }, { owner = "preview", epoch = 1 } = {}) {
  const info = new Uint8Array(profile === "full" ? 28 : 29);
  info[0] = profile === "full" ? 1 : 2;
  if (info.length === 29) info[28] = 1;
  const start = new Uint8Array(48);
  const shared = owner === "autonomous";
  start.set([PREVIEW_STREAM_START, 1, shared ? 2 : 3, shared ? 1 : 0]);
  start.set(deviceId.slice(4).match(/../g).map((byte) => parseInt(byte, 16)), 4);
  const startView = new DataView(start.buffer);
  startView.setUint32(10, parseInt(bootId, 16));
  startView.setUint32(14, epoch);
  const stats = new Uint8Array(84);
  const statsView = new DataView(stats.buffer);
  statsView.setUint32(0, 10000);
  for (const [axis, rms] of [0.12, 0.18, 0.27].entries()) statsView.setFloat32(24 + axis * 24, rms);
  return new Uint8Array([
    ...demoPreviewFrame(T_INFO, 0, info), ...demoPreviewFrame(T_STATUS, 1, start),
    ...demoPreviewFrame(T_STATS, 2, stats),
  ]);
}

function demoPreviewFrame(type, sequence, body) {
  const size = COMMON + body.length;
  const frame = new Uint8Array(size + 7);
  const view = new DataView(frame.buffer);
  frame.set([PREFIX, type]);
  view.setUint16(2, size);
  view.setUint32(4, 1);
  view.setUint32(8, sequence);
  frame.set(body, 4 + COMMON);
  view.setUint16(4 + size, crc16(frame, 1, size + 3));
  frame[frame.length - 1] = SUFFIX;
  return frame;
}
