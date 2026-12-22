// Looks for pictures with fewer pixels than the screen shows: every page with pictures, on four desktop and laptop screens.
//   node site/sharp.mjs            (needs site/dist; starts site/serve.py itself with SITE_PYTHON or python)
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const SCREENS = [[1920, 1080, 1], [2560, 1440, 1.5], [3840, 2160, 1], [1440, 900, 2.5]], ENOUGH = 1.05;
const EDGE = process.env.EDGE ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", PORT = 8397, DEBUG = 9397;
const here = fileURLToPath(new URL(".", import.meta.url)), root = `http://127.0.0.1:${PORT}/`, profile = mkdtempSync(join(tmpdir(), "sharp-"));
const dist = process.env.SITE_DIST ?? join(here, "dist"), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const server = spawn(process.env.SITE_PYTHON ?? "python", ["-X", "utf8", join(here, "serve.py"), String(PORT)], { stdio: "ignore" });
spawn(EDGE, ["--headless=new", "--no-first-run", `--remote-debugging-port=${DEBUG}`, `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });
let version;
for (let i = 0; i < 60 && !version; i++) version = await fetch(`http://127.0.0.1:${DEBUG}/json/version`).then((r) => r.json(), () => sleep(250));

async function connect(url) {
    const ws = new WebSocket(url), waiting = new Map();
    let id = 0;
    await new Promise((r) => { ws.onopen = r; });
    ws.onmessage = ({ data }) => { const m = JSON.parse(data); waiting.get(m.id)?.(m.result); waiting.delete(m.id); };
    return (method, params = {}) => new Promise((r) => { waiting.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
}
// Runs in the page. The size a picture is drawn with follows from its box and object-fit; its real width from the file itself.
const LOOK = `(async () => {
  const all = [...document.images].filter((i) => i.getClientRects().length), out = [];
  for (const i of all) i.loading = "eager";
  for (let n = 0; n < 60 && !all.every((i) => i.complete && i.currentSrc); n++) await new Promise((r) => setTimeout(r, 50));
  if (!all.every((i) => i.complete && i.currentSrc)) return null;
  for (const i of all) {
    if (!i.currentSrc || /\\.svg/.test(i.currentSrc)) continue;
    const b = i.getBoundingClientRect(), file = await createImageBitmap(await (await fetch(i.currentSrc)).blob()), x = b.width / file.width, y = b.height / file.height;
    const k = { cover: Math.max(x, y), contain: Math.min(x, y) }[getComputedStyle(i).objectFit] ?? x;
    const set = (i.closest("picture")?.querySelector("source") ?? i).srcset, most = Math.max(0, ...[...set.matchAll(/ (\\d+)w/g)].map((m) => +m[1]));
    out.push([new URL(i.currentSrc).pathname.slice(1), file.width, k * devicePixelRatio, most <= file.width && !i.dataset.full && !/shots/.test(i.currentSrc)]);
  }
  return out;
})()`;
const pages = readdirSync(dist, { recursive: true }).map((f) => String(f).replace(/\\/g, "/")).filter((f) => f.endsWith(".html") && !f.startsWith("source/")
    && /<img[^>]+\.(avif|webp|jpe?g|png)/.test(readFileSync(join(dist, f), "utf8")));
const jobs = SCREENS.flatMap((s) => pages.map((p) => [s, p, 0])), few = new Map(), seen = new Set();
async function work() {
    for (let job; (job = jobs.shift());) {
        const [[width, height, deviceScaleFactor], page, again] = job;
        const tab = await (await fetch(`http://127.0.0.1:${DEBUG}/json/new?about:blank`, { method: "PUT" })).json(), send = await connect(tab.webSocketDebuggerUrl);
        await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor, mobile: false });
        await send("Page.navigate", { url: root + page });
        await sleep(600);
        const found = (await Promise.race([send("Runtime.evaluate", { expression: LOOK, awaitPromise: true, returnByValue: true }), sleep(12000)]))?.result?.value;
        await fetch(`http://127.0.0.1:${DEBUG}/json/close/${tab.id}`);
        if (!found) {                                               // a busy computer: once more, then it counts as an error
            if (again > 2) few.set(page, { stretch: 0, text: `${page} gave no answer at ${width} x ${height}, scale ${deviceScaleFactor}` });
            else jobs.push([job[0], page, again + 1]);
            continue;
        }
        for (const [file, pixels, stretch, whole] of found) {
            seen.add(file);
            if (stretch > ENOUGH && stretch > (few.get(file)?.stretch ?? 0)) few.set(file, { stretch, text: `${file}: ${pixels} pixels, shown ${stretch.toFixed(2)} times larger on ${page} at ${width} x ${height}, scale ${deviceScaleFactor}`, whole });
        }
    }
}
await Promise.all([work(), work(), work()]);
const missing = [...few.values()].filter((f) => !f.whole), limit = [...few.values()].filter((f) => f.whole);
console.log(`${pages.length} pages on ${SCREENS.length} screens, ${seen.size} picture files, ${missing.length} without enough pixels`);
for (const f of missing) console.log("  " + f.text);
for (const f of limit) console.log("  source has no more: " + f.text);
await (await connect(version.webSocketDebuggerUrl))("Browser.close");
server.kill();
await sleep(500);
try { rmSync(profile, { recursive: true, force: true }); } catch { /* Edge still closes files */ }
process.exit(missing.length ? 1 : 0);
