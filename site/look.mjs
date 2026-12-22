// Looks at pages of the built site in a headless Edge, each in its own browser, so that several people or scripts can do it at once.
//   node site/look.mjs <page>[#anchor] [--at "css selector"] [--width 1440] [--height 900] [--dark] [--print] [--fit] [--do "javascript"] [--out picture.png]
// Prints console errors, requests to other hosts, boxes that are wider than the page and widgets whose reserved height does not fit.
// --fit measures the heights of the interactive figures of the page and writes them into the first line of their files.
// --at scrolls to an element and takes only that; --do runs before the picture, for example a click. --print shows the page as it goes to
// paper, an --out that ends in .pdf prints it. Needs site/dist or SITE_DIST.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { parseArgs } from "node:util";
import { pathToFileURL } from "node:url";

const { values: o, positionals: [page = "index.html"] } = parseArgs({ allowPositionals: true, options: {
    at: { type: "string" }, width: { type: "string", default: "1440" }, height: { type: "string", default: "900" }, dark: { type: "boolean" }, print: { type: "boolean" }, fit: { type: "boolean" }, do: { type: "string" }, out: { type: "string" } } });
const EDGE = process.env.EDGE ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", profile = mkdtempSync(join(tmpdir(), "look-"));
const DIST = process.env.SITE_DIST ? pathToFileURL(`${process.env.SITE_DIST}/`) : new URL("dist/", import.meta.url), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
spawn(EDGE, ["--headless=new", "--no-first-run", "--hide-scrollbars", "--remote-debugging-port=0", "--allow-file-access-from-files", `--user-data-dir=${profile}`, "about:blank"], { stdio: "ignore" });
let address;                                            // Edge hands over to another process, which writes its port into the profile
for (let i = 0; i < 120 && !address; i++) try { address = `127.0.0.1:${readFileSync(join(profile, "DevToolsActivePort"), "utf8").split("\n")[0].trim()}`; } catch { await sleep(250); }
if (!address) { console.log("PROBLEM Edge did not start"); process.exit(1); }
const problems = [], waiting = new Map();
let id = 0, code = 0;
try {
    const target = (await (await fetch(`http://${address}/json`)).json()).find((t) => t.type === "page"), socket = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((r) => { socket.onopen = r; });
    socket.onmessage = ({ data }) => {
        const m = JSON.parse(data), p = m.params;
        if (m.id) { waiting.get(m.id)(m.result ?? m.error); waiting.delete(m.id); }
        if (m.method === "Runtime.exceptionThrown") problems.push(`exception: ${p.exceptionDetails.exception?.description ?? p.exceptionDetails.text}`);
        if (m.method === "Log.entryAdded" && p.entry.level === "error") problems.push(`${p.entry.text} ${p.entry.url ?? ""}`);
        if (m.method === "Runtime.consoleAPICalled" && p.type === "error") problems.push(`console: ${p.args.map((a) => a.value ?? a.description).join(" ")}`);
        if (m.method === "Network.requestWillBeSent" && /^https?:/.test(p.request.url)) problems.push(`other host: ${p.request.url}`);
    };
    const send = (method, params = {}) => new Promise((r) => { waiting.set(++id, r); socket.send(JSON.stringify({ id, method, params })); });
    const run = async (expression) => { const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true }); if (r.exceptionDetails) problems.push(`--do: ${r.exceptionDetails.exception?.description}`); return r.result?.value; };
    const width = +o.width, height = +o.height;
    for (const domain of ["Page", "Network", "Runtime", "Log"]) await send(`${domain}.enable`);
    await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 720 });
    await send("Emulation.setEmulatedMedia", { media: o.print ? "print" : "", features: [{ name: "prefers-color-scheme", value: o.dark ? "dark" : "light" }] });
    await send("Page.navigate", { url: new URL(page, DIST).href });
    for (let i = 0; i < 200 && (await run("document.readyState")) !== "complete"; i++) await sleep(50);
    await run("document.fonts.ready.then(() => 0)");
    await run("(async () => { for (const w of document.querySelectorAll('[data-widget]')) { w.scrollIntoView({ block: 'center', behavior: 'instant' }); await new Promise((r) => setTimeout(r, 250)); } const to = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (to) to.scrollIntoView({ behavior: 'instant' }); else scrollTo(0, 0); })()");
    if (o.fit) {
        // Every control is tried once from the start, sliders at both ends: the box keeps the height of its tallest state.
        const tallest = `(async () => { const out = [], rest = () => new Promise((r) => setTimeout(r, 60)), say = (e, kind) => e.dispatchEvent(new Event(kind, { bubbles: true }));
            for (const w of document.querySelectorAll('.widget.on')) {
              const s = getComputedStyle(w), high = () => Math.ceil(w.querySelector('.widget-live').getBoundingClientRect().height + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom) + 2), first = high();
              let most = first; const see = async () => { await rest(); most = Math.max(most, high()); };
              for (const f of w.querySelectorAll('input[type=range]')) { const was = f.value; for (const v of [f.min, f.max, was]) { f.value = v; say(f, 'input'); await see(); } }
              for (const f of w.querySelectorAll('input[type=checkbox]')) for (let i = 0; i < 2; i++) { f.click(); await see(); }
              for (const f of w.querySelectorAll('select')) { const was = f.value; for (const o of f.options) { f.value = o.value; say(f, 'input'); say(f, 'change'); await see(); } f.value = was; say(f, 'input'); say(f, 'change'); await rest(); }
              for (const g of w.querySelectorAll('.seg')) { const was = [...g.children].findIndex((b) => b.getAttribute('aria-pressed') === 'true'); for (let i = 0; i < g.children.length; i++) { g.children[i].click(); await see(); } g.children[was]?.click(); await rest(); }
              out.push([w.dataset.widget, first, most]);
            } return out; })()`, heights = {};
        for (const [part, w] of [["height", 1440], ["middle", 1280], ["phone", 390]]) {      // the figure is wide, of middle width, and as on a phone
            await send("Emulation.setDeviceMetricsOverride", { width: w, height, deviceScaleFactor: 1, mobile: w < 720 });
            await sleep(900);
            for (const [name, first, most] of await run(tallest)) {
                (heights[name] ??= {})[part] = most;
                if (most > first + 60) console.log(`${name}, ${part}: ${first} px at the start, ${most} px in its tallest state`);
            }
        }
        for (const [name, now] of Object.entries(heights)) {
            const file = new URL(`theme/widgets/${name}.js`, import.meta.url), text = readFileSync(file, "utf8"), [line] = text.split("\n", 1);
            const said = Object.fromEntries([...line.matchAll(/(height|middle|phone) (\d+)/g)].map((m) => [m[1], +m[2]]));
            const next = line.replace(/height \d+.*phone \d+/, `height ${now.height}, middle ${now.middle}, phone ${now.phone}`);
            if (next !== line) writeFileSync(file, next + text.slice(line.length));
            console.log(`${name}: ${next === line ? "unchanged" : "was " + JSON.stringify(said)}, now ${JSON.stringify(now)}`);
        }
        await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: width < 720 });
    }
    if (o.at) await run(`document.querySelector(${JSON.stringify(o.at)}).scrollIntoView({ block: 'start', behavior: 'instant' }); scrollBy(0, -70)`);
    await sleep(700);
    if (o.do) { await run(o.do); await sleep(500); }
    if (!o.fit) problems.push(...await run(`(() => { const out = [], wide = document.documentElement.scrollWidth - innerWidth; if (wide > 1) out.push('page is ' + wide + ' px wider than the window');
        for (const w of document.querySelectorAll('[data-widget]')) { const s = getComputedStyle(w), want = parseFloat(s.minHeight), is = Math.round(w.getBoundingClientRect().height);
          if (${!!o.print}) continue; if (!w.classList.contains('on')) out.push('widget ' + w.dataset.widget + ' did not start'); else if (is > want + 40) out.push('widget ' + w.dataset.widget + ' is ' + is + ' px high, config.WIDGETS keeps ' + want);
          else { const free = Math.round(w.getBoundingClientRect().bottom - w.querySelector('.widget-live').getBoundingClientRect().bottom); if (free > 80) out.push('widget ' + w.dataset.widget + ' leaves ' + free + ' px empty'); } }
        return out; })()`) ?? []);
    if (o.out?.endsWith(".pdf")) {
        writeFileSync(o.out, Buffer.from((await send("Page.printToPDF", { printBackground: true })).data, "base64"));
        console.log(`paper: ${o.out}`);
    } else if (o.out) {
        const box = o.at ? await run(`(() => { const r = document.querySelector(${JSON.stringify(o.at)}).getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: Math.min(r.height, 3000), scale: 1 }; })()`) : null;
        const shot = await send("Page.captureScreenshot", { format: "png", ...(box ? { clip: box, captureBeyondViewport: true } : {}) });
        writeFileSync(o.out, Buffer.from(shot.data, "base64"));
        console.log(`picture: ${o.out}`);
    }
    await Promise.race([send("Browser.close"), sleep(2000)]);
} finally {
    for (let i = 0; i < 40; i++) try { rmSync(profile, { recursive: true, force: true }); break; } catch { await sleep(200); }
}
for (const p of problems) { console.log(`PROBLEM ${p}`); code = 1; }
if (!code) console.log(`${page}: no problems at ${o.width} px${o.dark ? ", dark" : ""}`);
process.exit(code);
