// A Web Serial port with the behaviour of the XIAO: the shell port as in main/shell.cpp, or the
// data port, which starts a recording 350 ms after it was opened.
import { readFileSync } from "node:fs";
import { crc32 } from "node:zlib";

export const PROMPT = "iis3dwb> ";
export const EXAMPLES = Object.fromEntries(JSON.parse(readFileSync(
  new URL("./fixtures/xyz_setup_v1.json", import.meta.url), "utf8")).examples.map((e) => [e.name, e]));
export const scenario = (describe, read, status) => ({
  describe: EXAMPLES[describe].reply, read: EXAMPLES[read].reply, status: EXAMPLES[status].reply,
});
export const MONITORING = scenario("describe", "read-monitoring", "status-event");
export const NO_SENSOR = scenario("describe-unknown-sensor", "read-unknown-sensor", "status-no-sensor");

const GREETING = "\r\n\x1b[1mIIS3DWB vibration logger\x1b[0m\x1b[2m - XIAO ESP32S3, data on the other USB port"
  + "\x1b[0m\r\nType \x1b[1mhelp\x1b[0m for commands.\r\n\x1b[1m\x1b[36miis3dwb>\x1b[0m ";
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export class FakePort {
  // answer(line): the reply text without the prompt, or null for no reply at all.
  constructor({ role = "shell", answer = () => "error unknown command, type help\r\n", greeting = GREETING, chunk = 7, busy = false } = {}) {
    Object.assign(this, { role, answer, greeting, chunk, busy });
    this.lines = []; // complete lines the node received
    this.frames = []; // requests that came in a frame
    this.recordings = 0;
    this.opens = this.closes = 0;
    this.readable = this.writable = null;
  }

  async open() {
    if (this.busy) throw new DOMException("Failed to open serial port.", "NetworkError");
    this.opens++;
    let typed = "", frame = null;
    this.readable = new ReadableStream({ start: (c) => { this.out = c; }, cancel: () => { this.out = null; } });
    this.writable = new WritableStream({
      write: (bytes) => {
        for (const ch of new TextDecoder().decode(bytes)) {
          if (frame) { // machine mode: no echo until all bytes are there
            frame.text += ch;
            if (frame.text.length < frame.length) continue;
            const { text, sum } = frame;
            frame = null;
            this.frames.push(text);
            const reply = crc32(Buffer.from(text)).toString(16).padStart(8, "0") === sum ? this.answer(`setup ${text}`)
              : '{"protocol":1,"requestId":null,"op":null,"ok":false,"error":"badChecksum"}\r\n';
            if (reply !== null) this.send(reply + PROMPT);
            continue;
          }
          if (ch !== "\r") { typed += ch; this.send(ch); continue; }
          this.send("\r\n");
          this.lines.push(typed);
          const header = /^setup frame (\d+) ([0-9a-f]{8})$/.exec(typed);
          if (header) { frame = { text: "", length: Number(header[1]), sum: header[2] }; typed = ""; continue; }
          const reply = this.answer(typed);
          typed = "";
          if (reply !== null) this.send(reply + PROMPT);
        }
      },
    });
    if (this.role === "shell") this.timer = setTimeout(() => this.send(this.greeting), 50);
    else this.timer = setTimeout(() => { this.recordings++; this.out?.enqueue(new Uint8Array([0xaa, 0xe0, 0, 28])); }, 350);
  }

  async setSignals() {}

  // Splits the text, because USB does not keep lines together.
  send(text) {
    const bytes = new TextEncoder().encode(text);
    for (let i = 0; i < bytes.length; i += this.chunk) this.out?.enqueue(bytes.slice(i, i + this.chunk));
  }

  unplug() {
    this.out.error(new DOMException("The device has been lost.", "NetworkError"));
    this.out = this.readable = null;
  }

  async close() {
    if (this.readable?.locked || this.writable?.locked) throw new TypeError("Cannot close a locked port");
    clearTimeout(this.timer);
    await pause(5);
    this.readable = this.writable = this.out = null;
    this.closes++;
  }
}

// Answers like the firmware: from the example with the same request, else from the scenario.
export function firmware(node = MONITORING) {
  return (line) => {
    if (!line.startsWith("setup {")) return "error unknown command, type help\r\n";
    const request = JSON.parse(line.slice(6));
    const { requestId, ...rest } = request;
    const example = Object.values(EXAMPLES).find((e) => {
      const { requestId: _, ...other } = e.request;
      return e.reply.deviceId === node.describe.deviceId && e.request.requestId && !e.reply.ok && JSON.stringify(other) === JSON.stringify(rest);
    });
    const reply = example?.reply ?? node[request.op];
    return `${JSON.stringify({ ...reply, requestId })}\r\n`;
  };
}
