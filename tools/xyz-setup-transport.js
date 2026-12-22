// Connection between the setup page and a node: docs/xyz-setup-protocol.md.
//
// A transport has three members for the page:
//   request(message) -> Promise<reply>   one request at a time, in order. A reply with ok: false
//                                        is a reply. The promise only fails with TransportError.
//   onLost(error)                        called once if the connection ends by itself
//   close()                              ends the session and fails everything still waiting
// startPreview and stopPreview own a setup reservation and its data port. onFrame receives
// raw byte chunks, and onPreviewLost reports that the data connection ended.

export const PROTOCOL = 1;

const PROMPT = "iis3dwb> ";
const LINE_LIMIT = 224; // line buffer of the shell
const DATA_PREFIX = 0xaa; // first byte of every frame on the data port

export class TransportError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "TransportError";
    this.code = code;
  }
}

class Transport {
  constructor() {
    this.onFrame = null;
    this.onPreviewLost = null;
    this.onLost = null;
    this.preview = null;
    this.ended = null; // the error that ended the session
    this.counter = 0;
    this.queue = Promise.resolve();
  }

  async startPreview({ deviceId, profile }, choosePort) {
    if (this.ended) throw this.ended;
    if (this.preview) throw new TransportError("previewBusy", "A preview is already open.");
    const preview = { deviceId, id: null, stop: null };
    this.preview = preview;
    try {
      // The chooser runs on the click, and before the device's short reservation starts.
      const port = await choosePort?.();
      if (this.ended) throw this.ended;
      if (this.preview !== preview) throw new TransportError("closed", "The preview was cancelled.");
      if (port && port === this.port) {
        throw new TransportError("wrongPort", "Choose the other XIAO port for preview data.");
      }
      const reply = await this.request({ op: "preview.start", deviceId, profile });
      if (this.preview !== preview) {
        if (reply.ok && !this.ended) {
          await this.request({ op: "preview.stop", deviceId, previewId: reply.requestId });
        }
        throw new TransportError("closed", "The preview was cancelled.");
      }
      if (!reply.ok) {
        this.preview = null;
        return reply;
      }
      preview.id = reply.requestId;
      const token = reply.preview?.token;
      if (typeof token !== "string" || !/^[0-9a-f]{8}$/i.test(token)) {
        throw new TransportError("badPreview", "The node did not return a valid preview token.");
      }
      if (this.ended) throw this.ended;
      await this.openPreviewData(port, token, reply.preview.profile);
      // A stop during the claim releases the reservation and the data port: report no preview.
      if (this.preview !== preview || preview.stop) {
        throw new TransportError("closed", "The preview was cancelled.");
      }
      return reply;
    } catch (error) {
      if (this.preview === preview) await this.stopPreview().catch(() => {});
      throw error;
    }
  }

  async stopPreview() {
    const preview = this.preview;
    if (!preview) return;
    preview.stop ??= this.releasePreview(preview);
    return preview.stop;
  }

  async releasePreview(preview) {
    try {
      if (preview.id && !this.ended) {
        return await this.request({ op: "preview.stop", deviceId: preview.deviceId, previewId: preview.id });
      }
    } finally {
      await this.closePreviewData();
      this.preview = null;
    }
  }

  request(message) {
    const { op, requestId = `q${++this.counter}`, ...rest } = message;
    const full = { op, requestId, ...rest };
    const job = this.queue.then(async () => {
      if (this.ended) throw this.ended;
      const reply = await this.exchange(full);
      if (reply.protocol !== PROTOCOL) {
        throw new TransportError("unsupportedProtocol",
          `The node speaks setup protocol ${reply.protocol}, this page protocol ${PROTOCOL}. Use the page that belongs to the firmware.`);
      }
      return reply;
    });
    this.queue = job.catch(() => {});
    return job;
  }
}

const stripAnsi = (s) => s.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, "");
const toAscii = (s) => s.replace(/[^\x20-\x7e]/g, (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);

// The shell port (MI_02) through Web Serial.
export class UsbTransport extends Transport {
  // probeMs: the shell greets 50 ms after the port opens, the data port starts a recording after
  // 350 ms. A port that is silent for probeMs is closed before that, so a wrong choice starts
  // nothing.
  static async open(port, { probeMs = 200, greetingMs = 2000, timeoutMs = 3000 } = {}) {
    const transport = new UsbTransport(port, timeoutMs);
    try {
      await port.open({ baudRate: 115200, bufferSize: 16384 });
    } catch (e) {
      throw new TransportError("portBusy",
        "The port could not be opened. Close other programs or pages that use it, then connect again.");
    }
    try { await port.setSignals({ dataTerminalReady: true }); } catch { /* already set by open() */ }
    transport.writer = port.writable.getWriter();
    transport.loop = transport.readLoop();
    const greeted = await transport.waitFor(() => transport.received || transport.binary, probeMs)
      && !transport.binary
      && await transport.waitFor(() => transport.prompt || transport.binary, greetingMs)
      && !transport.binary;
    if (!greeted) {
      const lost = transport.ended;
      await transport.close();
      throw lost ?? new TransportError("wrongPort",
        "This is not the shell port. Connect again and choose the other XIAO port.");
    }
    return transport;
  }

  constructor(port, timeoutMs) {
    super();
    this.port = port;
    this.timeoutMs = timeoutMs;
    this.text = ""; // received after the last line end
    this.received = this.binary = this.prompt = false;
    this.current = null; // the request on the wire
    this.waiter = null;
    this.reader = this.writer = this.loop = null;
    this.previewData = null;
  }

  get supportsPreview() { return true; }

  async openPreviewData(port, token) {
    if (!port) throw new TransportError("wrongPort", "Choose the XIAO data port to preview.");
    const data = { port, opened: false, cancelled: false };
    this.previewData = data;
    let timer;
    try {
      await Promise.race([
        this.claimPreviewData(data, token),
        new Promise((_, reject) => {
          timer = setTimeout(() => {
            data.cancelled = true;
            reject(new TransportError("previewTimeout", "The data port did not accept the preview claim in time."));
          }, this.timeoutMs);
        }),
      ]);
    } finally {
      clearTimeout(timer);
    }
  }

  async claimPreviewData(data, token) {
    const { port } = data;
    try {
      await port.open({ baudRate: 115200, bufferSize: 65536 });
    } catch {
      throw new TransportError("portBusy", "The preview data port could not be opened.");
    }
    if (this.previewData !== data) {
      await port.close();
      throw new TransportError("closed", "The preview was cancelled.");
    }
    data.opened = true;
    if (data.cancelled || this.ended) return;
    await port.setSignals({ dataTerminalReady: true });
    if (data.cancelled || this.ended) return;
    data.reader = port.readable.getReader();
    data.loop = this.readPreviewData(data);
    const writer = port.writable.getWriter();
    data.writer = writer;
    try {
      await writer.write(new TextEncoder().encode(`PREVIEW ${token}\n`));
    } finally {
      data.writer?.releaseLock();
      data.writer = null;
    }
  }

  async readPreviewData(data) {
    try {
      for (;;) {
        const { value, done } = await data.reader.read();
        if (done) break;
        this.onFrame?.(value);
      }
    } catch { /* a disconnected or unreadable data port */ }
    finally { data.reader.releaseLock(); }
    if (this.previewData === data && !this.ended) {
      this.onPreviewLost?.(new TransportError("lostPreview", "The preview data connection ended."));
      this.stopPreview().catch(() => {});
    }
  }

  async closePreviewData() {
    const data = this.previewData;
    if (!data) return;
    this.previewData = null;
    data.cancelled = true;
    data.writer?.releaseLock();
    data.writer = null;
    try { await data.reader?.cancel(); } catch { /* port is gone */ }
    await data.loop;
    if (data.opened) {
      // close() aborts a claim write that is still pending. Do not wait for ever on a port that
      // never confirms it, so the page leaves "Closing preview".
      let timer;
      try {
        await Promise.race([data.port.close(),
          new Promise((resolve) => { timer = setTimeout(resolve, this.timeoutMs); })]);
      } catch { /* port already closed */ }
      finally { clearTimeout(timer); }
    }
  }

  async readLoop() {
    const decoder = new TextDecoder();
    // The browser replaces `readable` after a recoverable error and clears it when the port is gone.
    while (!this.ended && this.port.readable) {
      this.reader = this.port.readable.getReader();
      try {
        for (;;) {
          const { value, done } = await this.reader.read();
          if (done) break;
          this.receive(value, decoder);
        }
      } catch { /* decided by the loop condition */ } finally {
        this.reader.releaseLock();
      }
    }
    this.end(new TransportError("lost", "The USB connection was lost. Check the cable, then connect again."));
  }

  receive(bytes, decoder) {
    if (!bytes.length) return;
    this.received = true;
    if (bytes.includes(DATA_PREFIX)) this.binary = true;
    this.text += decoder.decode(bytes, { stream: true });
    for (let end; (end = this.text.indexOf("\n")) >= 0;) {
      this.line(stripAnsi(this.text.slice(0, end)).trimEnd());
      this.text = this.text.slice(end + 1);
    }
    this.prompt = stripAnsi(this.text) === PROMPT;
    if (this.prompt) this.replyEnd();
    this.waiter?.();
  }

  line(text) {
    const job = this.current;
    if (!job) return;
    if (!text.startsWith("{")) {
      if (text.includes(`"requestId":"${job.message.requestId}"`)) job.echoed = true;
      else if (job.echoed && text) job.other = text;
      return;
    }
    let reply = null;
    try { reply = JSON.parse(text); } catch { job.other = text; return; }
    // Anything else is the late reply to a request that timed out.
    if (reply.requestId === job.message.requestId || (reply.requestId === null && job.echoed)) job.reply = reply;
  }

  // The prompt ends every reply. Before the echo of this request it belongs to an earlier one.
  replyEnd() {
    const job = this.current;
    if (!job?.echoed) return;
    if (job.reply) this.settle(null, job.reply);
    else if (/unknown command/.test(job.other)) {
      this.settle(new TransportError("unsupportedFirmware",
        "This firmware has no setup command. Update the firmware of the node to use this page."));
    } else this.settle(new TransportError("badReply", `The node sent no valid reply: ${job.other.slice(0, 80) || "empty"}`));
  }

  settle(error, reply) {
    const job = this.current;
    if (!job) return;
    this.current = null;
    clearTimeout(job.timer);
    if (error) job.reject(error); else job.resolve(reply);
  }

  exchange(message) {
    const line = `setup ${toAscii(JSON.stringify(message))}`;
    if (line.length > LINE_LIMIT) {
      throw new TransportError("tooLong", `The request has ${line.length} characters, the shell accepts ${LINE_LIMIT}.`);
    }
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => this.settle(new TransportError("timeout",
        `The node did not answer within ${this.timeoutMs / 1000} s.`)), this.timeoutMs);
      this.current = { message, resolve, reject, timer, echoed: false, reply: null, other: "" };
      // A failed write also ends the read loop, which reports the loss.
      this.writer.write(new TextEncoder().encode(`${line}\r`)).catch(() => {});
    });
  }

  // True as soon as the condition holds, false after the time or when the session ends.
  waitFor(condition, ms) {
    return new Promise((resolve) => {
      const finish = (result) => { this.waiter = null; clearTimeout(timer); resolve(result); };
      const timer = setTimeout(() => finish(false), ms);
      this.waiter = () => { if (condition()) finish(true); else if (this.ended) finish(false); };
      this.waiter();
    });
  }

  end(error) {
    if (this.ended) return;
    this.ended = error;
    this.settle(error);
    this.waiter?.();
    if (error.code === "lost") {
      this.release();
      this.onLost?.(error);
    }
  }

  async release() {
    await this.closePreviewData();
    try { await this.reader?.cancel(); } catch { /* port is gone */ }
    await this.loop;
    try { this.writer?.releaseLock(); } catch { /* released */ }
    try { await this.port.close(); } catch { /* closed */ }
  }

  async close() {
    if (this.ended) return;
    this.end(new TransportError("closed", "The connection was closed."));
    await this.release();
  }
}

// Answers with the examples of the protocol, so the page works without a node. A scenario holds
// one reply for describe, read and status.
export class SimulatedTransport extends Transport {
  constructor(scenario, { delayMs = 60, previewFrames = null } = {}) {
    super();
    this.scenario = scenario;
    this.delayMs = delayMs;
    this.previewFrames = previewFrames;
    this.previewStream = null;
  }

  get supportsPreview() { return !!this.previewFrames; }

  async openPreviewData(_port, _token, profile) {
    const running = this.scenario.status.acquisition;
    const shared = running.owner === "autonomous";
    const acquisition = shared ? running : { ...running, owner: "preview", epoch: running.epoch + 1,
      state: "recording", profile };
    this.previewStream = { acquisition, preview: { state: "streaming", capture: shared ? "shared" : "own", profile } };
    this.onFrame?.(this.previewFrames(profile, this.scenario.describe, acquisition));
  }

  async closePreviewData() { this.previewStream = null; }

  async exchange(message) {
    await new Promise((resolve) => setTimeout(resolve, this.delayMs));
    if (this.ended) throw this.ended;
    const { op, requestId, deviceId } = message;
    const node = this.scenario.describe;
    const refuse = (error) => ({
      protocol: PROTOCOL, requestId, op, ok: false, error, deviceId: node.deviceId, bootId: node.bootId,
    });
    if (deviceId !== undefined && deviceId !== node.deviceId) return refuse("wrongDevice");
    if (this.supportsPreview && op === "preview.start") {
      const running = this.scenario.status.acquisition;
      const shared = running.owner === "autonomous";
      const profile = message.profile ?? (shared ? running.profile : "monitoring");
      if (shared && profile !== running.profile) {
        return { ...refuse("busy"), owner: running.owner, next: "preview.start", profile: running.profile };
      }
      return { ...refuse(null), ok: true, preview: {
        state: "reserved", profile, capture: shared ? "shared" : "own", token: "5f3e9a01",
      } };
    }
    if (this.supportsPreview && op === "preview.stop") {
      return { ...refuse(null), ok: true, preview: null };
    }
    if (op === "status" && this.previewStream) {
      return { ...structuredClone(this.scenario.status), ...this.previewStream, requestId };
    }
    if (Object.hasOwn(this.scenario, op)) return { ...structuredClone(this.scenario[op]), requestId };
    return refuse(Object.hasOwn(node.operations, op) ? "notSupported" : "unknownOperation");
  }

  async close() {
    this.ended ??= new TransportError("closed", "The connection was closed.");
  }
}
