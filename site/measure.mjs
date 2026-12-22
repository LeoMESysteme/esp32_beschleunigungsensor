// Measures the built site in a headless Edge: page weight, load time, frame times and console errors.
//   node site/measure.mjs            (needs site/dist; starts site/serve.py itself with SITE_PYTHON or python)
// Four times slower CPU for the frame times stands for a weak laptop or a phone.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const EDGE = process.env.EDGE ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", PORT = 8399, DEBUG = 9399;
const here = fileURLToPath(new URL(".", import.meta.url)), root = `http://127.0.0.1:${PORT}/`, profile = mkdtempSync(join(tmpdir(), "site-"));
const DIST = process.env.SITE_DIST ? pathToFileURL(`${process.env.SITE_DIST}/`) : new URL("dist/", import.meta.url);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const server = spawn(process.env.SITE_PYTHON ?? "python", ["-X", "utf8", join(here, "serve.py"), String(PORT)], { stdio: "ignore" });
spawn(EDGE, ["--headless=new", "--no-first-run", `--remote-debugging-port=${DEBUG}`, `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });

let targets;
for (let i = 0; i < 60 && !targets; i++) targets = await fetch(`http://127.0.0.1:${DEBUG}/json`).then((r) => r.json(), () => sleep(250));
const socket = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => { socket.onopen = r; });
let id = 0, bytes = 0, requests = 0, outside = [], problems = [];
const waiting = new Map();
socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { waiting.get(m.id)(m.result ?? m.error); waiting.delete(m.id); }
    if (m.method === "Network.loadingFinished") { bytes += m.params.encodedDataLength; requests++; }
    if (m.method === "Network.requestWillBeSent" && !/^(data|blob|file|about):/.test(m.params.request.url) && !m.params.request.url.startsWith(root)) outside.push(m.params.request.url);
    if (m.method === "Runtime.exceptionThrown") problems.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") problems.push(`${m.params.entry.text} ${m.params.entry.url ?? ""}`);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") problems.push(m.params.args.map((a) => a.value).join(" "));
};
const send = (method, params = {}) => new Promise((r) => { waiting.set(++id, r); socket.send(JSON.stringify({ id, method, params })); });
const run = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result?.value;
for (const domain of ["Page", "Network", "Runtime", "Log"]) await send(`${domain}.enable`);
await send("Network.setCacheDisabled", { cacheDisabled: true });
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

async function open(url, wait = 700) {
    bytes = requests = 0;
    await send("Page.navigate", { url });
    for (let i = 0; i < 100 && (await run("document.readyState")) !== "complete"; i++) await sleep(50);
    await sleep(wait);
}
const FRAMES = `(act, ms) => new Promise((done) => { const t = [], begin = performance.now(); const f = (now) => { t.push(now); act((now - begin) / ms);
  if (now - begin < ms) requestAnimationFrame(f); else { const d = t.slice(1).map((v, i) => v - t[i]).sort((a, b) => a - b);
  done({ fps: Math.round(1000 * d.length / (t.at(-1) - t[0])), p95: +d[Math.floor(d.length * .95)].toFixed(1), worst: +d.at(-1).toFixed(1) }); } }; requestAnimationFrame(f); })`;
const pages = [["index.html", "Home"], ["README.html", "Overview page"], ["docs/firmware/order-analysis-explained.html", "Docs page with figures"],
    ["CHANGELOG.html", "Changelog"], ["board.html", "Board"], ["energy.html", "Energy"], ["bearing.html", "Bearing"], ["tools.html", "Tools"], ["hardware/v1/layout.html", "Copper layers"], ["tools/hybrid-lernset.html", "Learned set"]];
console.log("page | kB sent | requests | first paint ms | loaded ms | layout shift");
for (const [url, name] of pages) {
    await open(root + url);
    const t = await run(`(() => { const n = performance.getEntriesByType("navigation")[0]; return new Promise((r) => { let s = 0; new PerformanceObserver((l) => l.getEntries().forEach((e) => { s += e.value; })).observe({ type: "layout-shift", buffered: true });
      setTimeout(() => r([Math.round(performance.getEntriesByName("first-contentful-paint")[0]?.startTime), Math.round(n.loadEventEnd), +s.toFixed(3)]), 60); }); })()`);
    console.log([name, Math.round(bytes / 1000), requests, ...t].join(" | "));
}
await send("Emulation.setCPUThrottlingRate", { rate: 4 });
console.log("action, CPU 4 times slower | frames per s | 95 % ms | worst ms");
const actions = [
    ["index.html", "scroll home", "(q) => scrollTo(0, q * (document.documentElement.scrollHeight - innerHeight))"],
    ["docs/firmware/order-analysis-explained.html", "scroll docs page", "(q) => scrollTo(0, q * 9000)"],
    ["board.html", "zoom to a connector", "(() => { let done; return () => { if (!done) { done = 1; location.hash = 'P4'; } }; })()"],
    ["board.html", "wheel zoom on the board", "(() => { const s = document.getElementById('stage'), b = s.getBoundingClientRect(); return (q) => s.dispatchEvent(new WheelEvent('wheel', { deltaY: q < .5 ? -40 : 40, clientX: b.x + b.width * .45, clientY: b.y + b.height * .5, bubbles: true, cancelable: true })); })()"],
    ["board.html", "change the board view", "(() => { let n = 0; return (q) => { const k = Math.floor(q * 3); if (k > n) { n = k; document.querySelector(`[data-view=${['case', 'top', 'bottom'][k % 3]}]`).click(); } }; })()"],
    ["board.html", "point at parts", "(() => { const h = [...document.querySelectorAll('.layer.on .hit')]; let n = -1; return (q) => { const k = Math.floor(q * 20); if (k > n) { n = k; h[(k * 7) % h.length].dispatchEvent(new PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse' })); } }; })()"],
    ["hardware/v1/layout.html", "wheel zoom on the copper", "(() => { const s = document.querySelector('.stage'), b = s.getBoundingClientRect(); return (q) => s.dispatchEvent(new WheelEvent('wheel', { deltaY: q < .5 ? -40 : 40, clientX: b.x + b.width * .45, clientY: b.y + b.height * .5, bubbles: true, cancelable: true })); })()"],
    ["energy.html", "drag the interval", "(() => { const s = document.querySelector('input[type=range]'); return (q) => { s.value = +s.min + (s.max - s.min) * Math.min(1, q); s.dispatchEvent(new Event('input', { bubbles: true })); }; })()"],
    ["bearing.html", "turning bearing", "() => {}"],
];
for (const [url, name, act] of actions) {
    await open(root + url);
    const f = await run(`(${FRAMES})(${act}, 2000)`);
    console.log([name, f?.fps, f?.p95, f?.worst].join(" | "));
}
await send("Emulation.setCPUThrottlingRate", { rate: 1 });
await open(root + "index.html");
console.log("search: index " + await run(`(async () => { const b = performance.now(); document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "/", bubbles: true })); while (!window.SEARCH && performance.now() - b < 5000) await new Promise((r) => setTimeout(r, 5)); return Math.round(performance.now() - b) + " ms, dialog open: " + !!document.querySelector("dialog[open]"); })()`));
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
await open(root + "bearing.html");
console.log("reduced motion: " + await run(`(async () => { const a = document.getElementById("shaft").getAttribute("transform"); await new Promise((r) => setTimeout(r, 400)); return a === document.getElementById("shaft").getAttribute("transform") ? "bearing stands still" : "BEARING TURNS"; })()`));
const web = [...problems];
problems = [];
for (const [url] of pages) await open(new URL(url, DIST).href, 250);
console.log("from disk: " + (await run("location.protocol")) + `, ${problems.length} errors`);
problems.push(...web);
console.log(`console errors: ${problems.length}, requests to other hosts: ${outside.length}`);
for (const p of [...new Set([...problems, ...outside])]) console.log("  " + p);
await send("Browser.close");
server.kill();
await sleep(500);
try { rmSync(profile, { recursive: true, force: true }); } catch { /* Edge still closes files */ }
process.exit(problems.length || outside.length ? 1 : 0);
