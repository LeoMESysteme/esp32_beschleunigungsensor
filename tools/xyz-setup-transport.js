// Connection between the setup page and a node: docs/xyz-setup-protocol.md.
//
// A transport has three members for the page:
//   request(message) -> Promise<reply>   one request at a time, in order. A reply with ok: false
//                                        is a reply. The promise only fails with TransportError.
//   onLost(error)                        called once if the connection ends by itself
//   close()                              ends the session and fails everything still waiting
// onFrame(bytes) is reserved for the preview. The firmware sends preview frames on the data port
// after preview.start; neither adapter opens the data port yet, and the simulated node has none,
// so it still refuses preview.start and preview.stop as notSupported.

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
    this.onLost = null;
    this.ended = null; // the error that ended the session
    this.counter = 0;
    this.queue = Promise.resolve();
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
  constructor(scenario, { delayMs = 60 } = {}) {
    super();
    this.scenario = scenario;
    this.delayMs = delayMs;
  }

  async exchange(message) {
    await new Promise((resolve) => setTimeout(resolve, this.delayMs));
    if (this.ended) throw this.ended;
    const { op, requestId, deviceId } = message;
    const node = this.scenario.describe;
    const refuse = (error) => ({
      protocol: PROTOCOL, requestId, op, ok: false, error, deviceId: node.deviceId, bootId: node.bootId,
    });
    if (deviceId !== undefined && deviceId !== node.deviceId) return refuse("wrongDevice");
    if (Object.hasOwn(this.scenario, op)) return { ...structuredClone(this.scenario[op]), requestId };
    return refuse(Object.hasOwn(node.operations, op) ? "notSupported" : "unknownOperation");
  }

  async close() {
    this.ended ??= new TransportError("closed", "The connection was closed.");
  }
}
