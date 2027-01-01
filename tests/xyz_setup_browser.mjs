// Opens the built setup page in an installed Chrome or Edge without a window and operates it with
// real mouse and key input. The page talks to a FakePort in this process through its normal USB
// code: only navigator.serial is replaced, because the port chooser needs a person.
//
// It uses the DevTools protocol over the WebSocket of Node, so it needs no package. XYZ_BROWSER
// names another browser, XYZ_SETUP_PAGE another page (tests/mutate_xyz_setup_page.mjs).
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { SimulatedTransport } from "../tools/xyz-setup-transport.js";
import { FakePort, PROMPT } from "./xyz_setup_fake_port.mjs";

const PAGE = process.env.XYZ_SETUP_PAGE ?? fileURLToPath(new URL("../tools/xyz-setup.html", import.meta.url));
const WAIT_MS = process.env.XYZ_BAIL ? 6000 : 12000; // on an idle PC everything arrives long before
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export function findBrowser() {
  if (process.env.XYZ_BROWSER) return process.env.XYZ_BROWSER;
  const roots = [process.env.ProgramFiles, process.env["ProgramFiles(x86)"], process.env.LOCALAPPDATA].filter(Boolean);
  const paths = [
    ...roots.flatMap((root) => [join(root, "Google/Chrome/Application/chrome.exe"), join(root, "Microsoft/Edge/Application/msedge.exe")]),
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/microsoft-edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ];
  return paths.find((path) => existsSync(path)) ?? null;
}

// A node on the shell port with the rules of the simulated node. The test sees every request and
// can disturb the answers.
export class FakeNode {
  constructor(scenario, { deviceId } = {}) {
    const text = JSON.stringify(scenario);
    this.simulated = new SimulatedTransport(JSON.parse(deviceId ? text.replaceAll(scenario.describe.deviceId, deviceId) : text));
    this.requests = [];
    this.readable = true; // false: describe, read and status get no valid answer
    this.silent = ""; // an operation that gets no answer at all
    this.garbled = ""; // an operation that is carried out, but whose answer arrives damaged
    this.dropped = ""; // an operation that is not carried out and gets a damaged answer
    this.slow = ""; // an operation whose answer waits in this.held for page.release()
    this.held = null;
  }

  get read() { return this.simulated.scenario.read; }
  get status() { return this.simulated.scenario.status; }
  count(op) { return this.requests.filter((request) => request.op === op).length; }
  // The steps of the capture requests, in order.
  get captures() { return this.requests.filter(({ op }) => op.startsWith("acquisition.")).map(({ op }) => op.slice(12)); }
  get applies() { return this.requests.filter(({ op }) => op === "apply"); }

  // What another program changes in the node.
  set(changes) { this.simulated.change({ op: "apply", baseRev: this.read.configRev, changes }); }

  answer(line) {
    if (!line.startsWith("setup {")) return "error unknown command, type help\r\n";
    const request = JSON.parse(line.slice(6)), { op, requestId, deviceId } = request;
    this.requests.push(request);
    if (op === this.silent) return null;
    if (op === this.dropped) return "error damaged\r\n";
    const { describe } = this.simulated.scenario, known = ["describe", "read", "status"].includes(op);
    if (known && !this.readable) return "error no answer\r\n";
    const head = { protocol: 1, requestId, op, deviceId: describe.deviceId, bootId: describe.bootId };
    let reply = { ...head, ok: false, error: "unknownOperation" };
    if (deviceId !== undefined && deviceId !== describe.deviceId) reply.error = "wrongDevice";
    else if (known) reply = { ...this.simulated.scenario[op], requestId };
    else if (describe.operations[op] && op.startsWith("acquisition.")) reply = { ...head, ok: false, ...this.simulated.control(op) };
    else if (describe.operations[op] && ["validate", "apply", "connection.apply"].includes(op)) reply = { ...head, ok: false, ...this.simulated.change(request) };
    if (op === this.slow) { this.held = `${JSON.stringify(reply)}\r\n`; return null; }
    return op === this.garbled ? "error damaged\r\n" : `${JSON.stringify(reply)}\r\n`;
  }
}

// Runs in the page before its own scripts.
const SERIAL = `(() => {
  let port = null;
  class Port {
    async open() {
      port = this;
      this.readable = new ReadableStream({ start: (c) => { this.out = c; }, cancel: () => { this.out = null; } });
      this.writable = new WritableStream({ write: (bytes) => { __toNode("w" + new TextDecoder().decode(bytes)); } });
      __toNode("o");
    }
    async setSignals() {}
    async close() { this.out = this.readable = this.writable = null; __toNode("c"); }
  }
  window.__fromNode = (text) => port?.out?.enqueue(new TextEncoder().encode(text));
  window.__unplug = () => {
    const { out } = port;
    port.out = port.readable = null;
    out.error(new DOMException("The device has been lost.", "NetworkError"));
  };
  Object.defineProperty(navigator, "serial", { value: { requestPort: async () => new Port() } });
})();`;

// Runs in the page: finds a control by its CSS selector, its accessible name or its text.
const FIND = `(what) => {
  const shown = (el) => el.getClientRects().length > 0;
  if (/^[#.\\[]/.test(what)) return document.querySelector(what);
  return [...document.querySelectorAll("button, label, summary")]
    .find((el) => shown(el) && (el.getAttribute("aria-label") ?? el.textContent).trim() === what) ?? null;
}`;

class Page {
  constructor(browser, sessionId) {
    Object.assign(this, { browser, sessionId });
    this.node = null;
    this.port = null;
    this.errors = [];
  }

  send(method, params = {}) { return this.browser.send(method, params, this.sessionId); }

  async run(expression) {
    const { result, exceptionDetails } = await this.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? exceptionDetails.text);
    return result.value;
  }

  // Waits until the expression is true in the page.
  async until(expression, what = expression) {
    for (const end = Date.now() + WAIT_MS; Date.now() < end; await pause(20)) if (await this.run(`!!(${expression})`)) return;
    throw new Error(`The page did not show: ${what}\n${await this.text("#sheet")}`);
  }

  has(selector) { return this.run(`!!document.querySelector(${JSON.stringify(selector)})`); }
  text(selector) { return this.run(`document.querySelector(${JSON.stringify(selector)})?.textContent ?? null`); }
  value(selector) { return this.run(`document.querySelector(${JSON.stringify(selector)}).value`); }
  shows(text, selector = "#sheet") {
    return this.until(`document.querySelector(${JSON.stringify(selector)})?.textContent.includes(${JSON.stringify(text)})`, `"${text}" in ${selector}`);
  }

  enabled(what) {
    return this.run(`(() => { const el = (${FIND})(${JSON.stringify(what)}); return !!el && !el.disabled && !el.closest("[inert]"); })()`);
  }

  // A real mouse click in the middle of the control. A control that is missing, disabled or covered
  // cannot be clicked. clickCount 2 is the second half of a double click.
  async click(what, clickCount = 1) {
    let state;
    for (const end = Date.now() + WAIT_MS; Date.now() < end; await pause(20)) {
      state = await this.run(`(() => {
        const el = (${FIND})(${JSON.stringify(what)});
        if (!el) return "missing";
        if (el.disabled || el.closest("[inert]")) return "disabled";
        for (const block of ["center", "start"]) { // the bar at the lower edge can cover the middle
          el.scrollIntoView({ block, behavior: "instant" });
          const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
          const hit = document.elementFromPoint(x, y);
          if (el.contains(hit)) return { x, y };
        }
        return "covered";
      })()`);
      if (typeof state === "object") break;
    }
    if (typeof state !== "object") throw new Error(`"${what}" is ${state}`);
    for (const type of ["mousePressed", "mouseReleased"]) {
      await this.send("Input.dispatchMouseEvent", { type, ...state, button: "left", clickCount });
    }
  }

  async key(key) {
    const code = { Enter: 13, Escape: 27, ArrowRight: 39 }[key];
    await this.send("Input.dispatchKeyEvent", { type: "keyDown", key, code: key, windowsVirtualKeyCode: code, ...(key === "Enter" && { text: "\r" }) });
    await this.send("Input.dispatchKeyEvent", { type: "keyUp", key, code: key, windowsVirtualKeyCode: code });
  }

  // Replaces the text of a field.
  async type(selector, text) {
    await this.click(selector);
    await this.run(`document.querySelector(${JSON.stringify(selector)}).select()`);
    await this.send("Input.insertText", { text });
  }

  async connect(node) {
    this.node = node;
    await this.click("#btnConnect");
    await this.until(`document.querySelector("#connectText").textContent === "Disconnect"`, "a connected node");
  }
  disconnect() { return this.click("#btnConnect"); }
  unplug() { return this.run("__unplug()"); }

  // Waits for the answer that the node holds back.
  async holds() {
    for (const end = Date.now() + WAIT_MS; Date.now() < end; await pause(10)) if (this.node.held) return;
    throw new Error("The node got no request to hold back");
  }
  release() {
    this.port.send(this.node.held + PROMPT);
    this.node.held = null;
  }

  // Lets time pass in which the page may do something by itself.
  passes(ms) { return pause(ms); }

  // Waits until the node has got so many requests of this operation.
  async arrives(op, count) {
    for (const end = Date.now() + WAIT_MS; Date.now() < end; await pause(10)) if (this.node.count(op) >= count) return;
    throw new Error(`The node got ${this.node.count(op)} of ${count} requests "${op}"`);
  }

  // Reads the node again and waits until the page shows it: the time since the start is in it.
  async refresh() {
    this.node.status.uptimeUs += 86400e6;
    const row = `document.querySelector('[data-key="Node running for"]').textContent`, before = await this.run(row);
    await this.click("#btnRefresh");
    await this.until(`${row} !== ${JSON.stringify(before)}`, "a newer reading");
  }

  async chooseFile(path) {
    const { root } = await this.send("DOM.getDocument");
    const { nodeId } = await this.send("DOM.querySelector", { nodeId: root.nodeId, selector: "#profileFile" });
    await this.send("DOM.setFileInputFiles", { nodeId, files: [path] });
  }

  // The next file of the page that arrives in the download folder: { name, path, text }.
  async download(action) {
    const before = new Set(readdirSync(this.browser.downloads));
    await action();
    for (const end = Date.now() + WAIT_MS; Date.now() < end; await pause(30)) {
      const name = readdirSync(this.browser.downloads).find((file) => !before.has(file) && /^xyz-.*\.json$/.test(file));
      if (name) return { name, path: join(this.browser.downloads, name), text: readFileSync(join(this.browser.downloads, name), "utf8") };
    }
    throw new Error("No file was saved");
  }

  // The serial line between the page and the fake port.
  async serial(message) {
    const kind = message[0], text = message.slice(1);
    if (kind === "o") {
      const { node } = this, port = new FakePort({ answer: (line) => node.answer(line), chunk: 512 });
      this.port = port;
      await port.open();
      port.input = port.writable.getWriter();
      const reader = port.readable.getReader(), decoder = new TextDecoder();
      void (async () => {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) return;
          if (this.port === port) await this.run(`__fromNode(${JSON.stringify(decoder.decode(value))})`).catch(() => {});
        }
      })();
    } else if (kind === "w") await this.port?.input.write(new TextEncoder().encode(text));
    else { clearTimeout(this.port?.timer); this.port = null; }
  }

  async close() {
    clearTimeout(this.port?.timer);
    this.port = null;
    await this.browser.send("Target.closeTarget", { targetId: this.targetId });
    this.browser.pages.delete(this.sessionId);
  }
}

export class Browser {
  static async start(path) {
    const browser = new Browser();
    browser.folder = mkdtempSync(join(tmpdir(), "xyz-setup-page-"));
    browser.downloads = mkdtempSync(join(browser.folder, "downloads-"));
    browser.process = spawn(path, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${join(browser.folder, "profile")}`,
      "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking", "--disable-sync",
      // Chrome would save models of its own into the download folder.
      "--disable-component-update", "--disable-features=OptimizationGuideModelDownloading,OptimizationHintsFetching,OptimizationTargetPrediction,OptimizationHints",
      "--force-prefers-reduced-motion", "--window-size=1280,1000", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
    try {
      const url = await new Promise((resolve, reject) => {
        let log = "";
        const timer = setTimeout(() => reject(new Error(`The browser did not start:\n${log}`)), 20000);
        browser.process.once("error", reject);
        browser.process.once("exit", () => reject(new Error(`The browser ended:\n${log}`)));
        browser.process.stderr.on("data", (data) => {
          log += data;
          const found = /DevTools listening on (ws:\S+)/.exec(log);
          if (found) { clearTimeout(timer); resolve(found[1]); }
        });
      });
      browser.socket = new WebSocket(url);
      await new Promise((resolve, reject) => { browser.socket.onopen = resolve; browser.socket.onerror = () => reject(new Error("No connection to the browser")); });
      browser.socket.onclose = () => {
        for (const { reject, method } of browser.waiting.values()) reject(new Error(`${method}: the browser has ended`));
        browser.waiting.clear();
      };
      browser.socket.onmessage = ({ data }) => browser.receive(JSON.parse(data));
      await browser.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: browser.downloads });
      return browser;
    } catch (error) { await browser.close(); throw error; }
  }

  constructor() { this.count = 0; this.waiting = new Map(); this.pages = new Map(); }

  send(method, params = {}, sessionId) {
    return new Promise((resolve, reject) => {
      if (this.socket.readyState !== 1) throw new Error(`${method}: the browser has ended`);
      const id = ++this.count;
      this.waiting.set(id, { resolve, reject, method });
      this.socket.send(JSON.stringify({ id, method, params, ...(sessionId && { sessionId }) }));
    });
  }

  receive({ id, result, error, method, params, sessionId }) {
    if (id) {
      const job = this.waiting.get(id);
      this.waiting.delete(id);
      if (error) job.reject(new Error(`${job.method}: ${error.message}`)); else job.resolve(result);
      return;
    }
    const page = this.pages.get(sessionId);
    if (method === "Runtime.bindingCalled") void page?.serial(params.payload);
    if (method === "Runtime.exceptionThrown") page?.errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text);
  }

  // The setup page as a person finds it after opening the file.
  async open() {
    const { targetId } = await this.send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await this.send("Target.attachToTarget", { targetId, flatten: true });
    const page = new Page(this, sessionId);
    page.targetId = targetId;
    this.pages.set(sessionId, page);
    await page.send("Runtime.enable");
    await page.send("Page.enable");
    await page.send("Runtime.addBinding", { name: "__toNode" });
    await page.send("Page.addScriptToEvaluateOnNewDocument", { source: SERIAL });
    await page.send("Page.navigate", { url: pathToFileURL(PAGE).href });
    await page.until(`document.readyState === "complete" && document.querySelector("#scenarios")?.children.length`, "the setup page");
    return page;
  }

  async close() {
    const ended = this.process.exitCode !== null ? null : new Promise((resolve) => this.process.once("exit", resolve));
    try { if (this.socket?.readyState === 1) { this.socket.send(JSON.stringify({ id: 0, method: "Browser.close" })); } else this.process.kill(); } catch { this.process.kill(); }
    const timer = setTimeout(() => this.process.kill(), 5000);
    await ended;
    clearTimeout(timer);
    this.socket?.close();
    // Child processes of the browser let go of the profile a moment later.
    rmSync(this.folder, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 });
  }
}
