/* Board overview: connections on the render, parts and nets on the board views, pictures of the case. All facts come from
   board-data.js, which site/board.py collects from hardware/v1. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const scene = $("scene"), pins = $("pins"), panel = $("panel"), tools = $("stage-tools"), foot = $("view-foot"), stage = $("stage");
  const lines = scene.querySelector(".leaders"), picture = scene.querySelector("picture"), first = picture.innerHTML;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const items = new Map(BOARD.items.map((i) => [i.id, i])), parts = BOARD.parts, [LEFT, HEIGHT] = BOARD.board;
  const TABS = ["connections", "parts", "case"];
  let tab = "connections", chosen = null, side = "F", show = "parts", query = "", shot = 0;

  const linkList = (links) => `<ul class="links">${links.map(([url, text]) => `<li><a href="${esc(url)}">${esc(text)}</a></li>`).join("")}</ul>`;
  const wire = (c) => c ? `<i class="wire ${c}"></i>` : "";

  // Picture of the stage. The old one stays until the new one is ready to paint.
  let wanted = "";
  async function setPicture(file, alt) {
    if (wanted === file) return;
    wanted = file;
    const next = document.createElement("picture");
    if (file) {
      const set = (k) => `${file}-900.${k} 900w, ${file}-1800.${k} 1800w`, sizes = "(min-width: 1100px) 68vw, 100vw";
      next.innerHTML = `<source type="image/avif" srcset="${set("avif")}" sizes="${sizes}"><img src="${file}-1800.webp" srcset="${set("webp")}" sizes="${sizes}" width="1800" height="1125" alt="${esc(alt)}">`;
    } else next.innerHTML = first;
    try { await next.querySelector("img").decode(); } catch (e) { /* the browser shows the alternative text */ }
    if (wanted === file) scene.querySelector("picture").replaceWith(next);
  }

  // Whole view: on a phone the connections fill the width with the case, so that the pins stay apart.
  const phone = matchMedia("(max-width: 860px)");
  const whole = () => tab === "connections" && phone.matches ? zoom(.494, .47, 1.5, true) : zoom(.5, .5, 1, true);

  // Moves (x, y), both from 0 to 1, towards the middle without showing an edge.
  function zoom(x, y, z, all = false) {
    const shift = (v) => Math.min(0, Math.max(100 - 100 * z, 50 - v * 100 * z));
    scene.style.transform = z === 1 ? "" : `translate(${shift(x)}%, ${shift(y)}%) scale(${z})`;
    scene.style.setProperty("--z", z);
    stage.classList.toggle("zoomed-in", !all);
    $("whole")?.toggleAttribute("hidden", all);
  }
  const wholeButton = '<button type="button" class="plain" id="whole" hidden>Whole view</button>';

  const table = (t) => `<table class="contacts${t.wires ? " wires" : ""}"><thead><tr>${t.head.map((h) => `<th scope="col">${esc(h) || '<span class="vh">Contact</span>'}</th>`).join("")}</tr></thead><tbody>${
    t.rows.map((r) => {
      const cells = t.wires ? [r[0], wire(r[1]) + esc(r[2]), ...r.slice(3).map(esc)] : r.map((c, i) => i === 1 && r.length === 5 ? null : esc(c)).filter((c) => c !== null);
      if (t.head.length === 3 && r.length === 5) cells.splice(1, 1);
      return `<tr${/^(unused|)$/i.test(String(r[3] ?? "x")) ? ' class="unused"' : ""}>${cells.map((c, i) => i ? `<td>${c}</td>` : `<th scope="row">${c}</th>`).join("")}</tr>`;
    }).join("")}</tbody></table>`;

  /* --- Connections --- */
  function connections() {
    setPicture("");
    pins.innerHTML = BOARD.items.map((i) => `<button type="button" class="pin pin-${i.id}" data-id="${i.id}" style="left:${i.pin[0] * 100}%;top:${i.pin[1] * 100}%"><b>${i.id === "USB" ? "USB-C" : i.id}</b>${i.id === "USB" ? "" : `<span>${esc(i.name)}</span>`}</button>`).join("");
    placeLabels(scene);
    tools.innerHTML = wholeButton;
    foot.innerHTML = "";
    const item = items.get(chosen);
    for (const p of pins.children) p.setAttribute("aria-pressed", p.dataset.id === chosen);
    if (!item) {
      whole();
      panel.innerHTML = `<h2>Connections</h2><p>Choose a connector or part for its contacts, wire colours and pages.</p>
        <ul class="choose">${BOARD.items.map((i) => `<li><button type="button" data-id="${i.id}"><b>${i.id === "USB" ? "USB-C" : i.id}</b> ${i.id === "USB" ? "Bench supply and data" : esc(i.name)}</button></li>`).join("")}</ul>`;
      return;
    }
    zoom(item.x, item.y, item.zoom * (phone.matches ? 1.25 : 1));
    const order = BOARD.items, at = order.indexOf(item);
    const danger = chosen === "P1" || chosen === "P2" ? '<p class="danger"><b>Same plug as ' + (chosen === "P1" ? "P2 battery" : "P1 speed") + ".</b> In P1 the battery is reversed and bypasses the fuse. Label both cables and connect the battery last.</p>" : "";
    const t = item.table;
    panel.innerHTML = `<h2>${chosen === "USB" ? "USB-C" : `${chosen} <span>${esc(item.name)}</span>`}</h2>${danger}
      ${item.words.map((w) => `<p>${esc(w)}</p>`).join("")}
      ${t ? t.long ? `<details class="pads"><summary>${t.rows.length} connected pads</summary>${table(t)}</details>` : table(t) : ""}
      ${linkList(item.links)}
      <div class="walk"><button type="button" class="plain" data-id="${order[(at + order.length - 1) % order.length].id}">Previous</button><button type="button" class="plain" data-id="${order[(at + 1) % order.length].id}">Next</button><button type="button" class="plain" data-id="">All connections</button></div>`;
  }

  /* --- Parts and nets --- */
  const viewName = () => show === "copper" ? (side === "F" ? "copper-top" : "copper-bottom") : side === "B" ? "bottom" : show === "dms" ? "dms" : "top";
  function boxOf(p, v) {
    const [x0, y0, x1, y1] = p.box, [mx, my] = v.mm, up = p.side === "B" ? [HEIGHT - y1, HEIGHT - y0] : [y0, y1];
    return [v.x + (x0 - LEFT) * mx, v.y + up[0] * my, (x1 - x0) * mx, (up[1] - up[0]) * my];
  }
  function matches() {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const net = Object.keys(parts).filter((r) => parts[r].pads.some((p) => p[1].toLowerCase() === q));
    if (net.length) return net;
    return Object.keys(parts).filter((r) => r.toLowerCase() === q).concat(Object.keys(parts).filter((r) => r.toLowerCase() !== q && (r.toLowerCase().startsWith(q) || parts[r].value.toLowerCase().includes(q)
      || parts[r].pads.some((p) => p[1].toLowerCase().includes(q)))));
  }
  function drawBoxes() {
    const v = BOARD.views[viewName()], hit = new Set(matches());
    pins.innerHTML = Object.keys(parts).filter((r) => parts[r].side === side).map((r) => {
      const [x, y, w, h] = boxOf(parts[r], v);
      return `<button type="button" tabindex="-1" class="box${r === chosen ? " on" : hit.has(r) ? " hit" : ""}" data-part="${r}" aria-label="${r}" style="left:${x.toFixed(2)}%;top:${y.toFixed(2)}%;width:${w.toFixed(2)}%;height:${h.toFixed(2)}%"><span>${r}</span></button>`;
    }).join("");
  }
  function listParts() {
    const q = query.trim(), found = matches();
    const names = q ? found : Object.keys(parts).filter((r) => parts[r].side === side && !/^(TP|H)\d/.test(r));
    const isNet = q && Object.values(parts).some((p) => p.pads.some((x) => x[1].toLowerCase() === q.toLowerCase()));
    $("found").innerHTML = `<p>${q ? `${found.length} ${found.length === 1 ? "part" : "parts"} ${isNet ? `on net ${esc(q.toUpperCase())}` : "found"}` : `${names.length} parts on ${side === "F" ? "top" : "the underside"}`}</p>
      <ul class="choose parts">${names.map((r) => `<li><button type="button" data-part="${r}"><b>${r}</b> ${esc(parts[r].value)}${parts[r].side === side ? "" : ` <i>${parts[r].side === "F" ? "top" : "underside"}</i>`}</button></li>`).join("")}</ul>`;
  }
  const fitted = { Fit: "fitted", DNP: "left empty", Mechanical: "mechanical" };
  function partsView() {
    const part = parts[chosen];
    if (part && part.side !== side) side = part.side;
    if (side === "B" && show === "dms") show = "parts";
    lines.innerHTML = "";
    const name = viewName();
    setPicture(BOARD.views[name].file, `Render of the carrier, ${side === "F" ? "top" : "underside"}${show === "copper" ? ", bare copper" : ""}`);
    const seg = (label, all, now) => `<div class="seg" role="group" aria-label="${label}">${all.map(([v, t]) => `<button type="button" data-set="${label}:${v}" aria-pressed="${v === now}">${t}</button>`).join("")}</div>`;
    tools.innerHTML = wholeButton;
    foot.innerHTML = seg("Side", [["F", "Top"], ["B", "Underside"]], side) + seg("Show", [["parts", side === "F" ? "SPI build" : "Parts"], ...(side === "F" ? [["dms", "DMS build"]] : []), ["copper", "Copper"]], show);
    drawBoxes();
    if (part) {
      const [x, y, w, h] = boxOf(part, BOARD.views[name]);
      zoom((x + w / 2) / 100, (y + h / 2) / 100, Math.max(1.5, Math.min(3, 26 / Math.max(w, h * .7))));
      const nets = part.pads.filter((p) => p[1]);
      panel.innerHTML = `<h2>${chosen} <span>${esc(part.value)}</span></h2>
        <p>${part.side === "F" ? "Top side" : "Underside"}. SPI build: ${fitted[part.spi] || esc(part.spi)}. DMS build: ${fitted[part.dms] || esc(part.dms)}.</p>
        ${nets.length ? `<table class="contacts"><thead><tr><th scope="col">Pad</th><th scope="col">Net</th></tr></thead><tbody>${nets.map(([n, net]) => `<tr><th scope="row">${esc(n)}</th><td><button type="button" class="net" data-net="${esc(net)}">${esc(net)}</button></td></tr>`).join("")}</tbody></table>
        <p class="fine">Choose a net to mark every part on it.</p>` : ""}
        ${items.has(chosen) ? `<p><a href="#${chosen}">Show ${chosen} in the open case</a></p>` : ""}
        <div class="walk"><button type="button" class="plain" data-part="">${query ? "Back to the results" : "All parts"}</button></div>`;
    } else {
      whole();
      panel.innerHTML = `<h2>Parts and nets</h2><label class="field">Part, value or net<input type="search" id="q" value="${esc(query)}" placeholder="U7, 82R, SENSOR_1" autocomplete="off" spellcheck="false"></label><div id="found"></div>`;
      listParts();
      $("q").oninput = (e) => {
        query = e.target.value;
        const found = matches();
        if (found.length && !found.some((r) => parts[r].side === side)) { side = parts[found[0]].side; const v = viewName(); setPicture(BOARD.views[v].file, "Render of the carrier"); foot.querySelectorAll('[data-set^="Side"]').forEach((b) => b.setAttribute("aria-pressed", b.dataset.set === "Side:" + side)); }
        drawBoxes(); listParts();
      };
    }
  }

  /* --- Case --- */
  function caseView() {
    const s = BOARD.scenes[shot];
    lines.innerHTML = pins.innerHTML = tools.innerHTML = foot.innerHTML = "";
    whole();
    setPicture(s.file, s.text);
    panel.innerHTML = `<h2>${esc(s.name)}</h2><p>${esc(s.text)}</p>${linkList([s.link])}
      <ul class="case-pictures">${BOARD.scenes.map((x, i) => `<li><button type="button" data-shot="${i}" aria-pressed="${i === shot}"><img src="${x.file}-900.webp" width="900" height="562" alt="" loading="lazy" decoding="async">${esc(x.name)}</button></li>`).join("")}</ul>`;
  }

  function draw() {
    for (const t of TABS) { const b = $("tab-" + t); b.setAttribute("aria-selected", t === tab); b.tabIndex = t === tab ? 0 : -1; }
    $("view").setAttribute("aria-labelledby", "tab-" + tab);
    stage.dataset.tab = tab;
    ({ connections, parts: partsView, case: caseView })[tab]();
  }

  // The address holds the state: #P4, #parts, #part-R15, #net-GND, #case-2.
  function read() {
    const h = decodeURIComponent(location.hash.slice(1));
    chosen = null;
    if (items.has(h)) { tab = "connections"; chosen = h; }
    else if (h.startsWith("part-") && parts[h.slice(5)]) { tab = "parts"; chosen = h.slice(5); }
    else if (h.startsWith("net-")) { tab = "parts"; query = h.slice(4); const f = matches(); if (f.length && !f.some((r) => parts[r].side === side)) side = parts[f[0]].side; }
    else if (h === "parts") tab = "parts";
    else if (/^case-\d$/.test(h) && BOARD.scenes[+h[5] - 1]) { tab = "case"; shot = +h[5] - 1; }
    else tab = "connections";
    draw();
  }
  function go(hash) {
    const from = document.activeElement, inPanel = panel.contains(from);
    history.replaceState(null, "", hash ? "#" + encodeURIComponent(hash) : location.pathname + location.search);
    read();
    if (inPanel) { const f = panel.querySelector("h2"); f.tabIndex = -1; f.focus({ preventScroll: true }); }
    else if (!from.isConnected) {                      // the pins are drawn anew; the keyboard stays where it was
      const same = Object.entries(from.dataset).map(([k, v]) => `[data-${k}="${CSS.escape(v)}"]`).join("");
      const heading = panel.querySelector("h2");
      heading.tabIndex = -1;
      (same && document.querySelector(".bench " + same) || heading).focus({ preventScroll: true });
    }
  }

  document.querySelector(".tabs").addEventListener("click", (e) => { const t = e.target.id.slice(4); if (TABS.includes(t)) { query = ""; go({ connections: "", parts: "parts", case: "case-1" }[t]); } });
  document.querySelector(".tabs").addEventListener("keydown", (e) => {
    const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!by) return;
    const next = $("tab-" + TABS[(TABS.indexOf(tab) + by + 3) % 3]);
    next.focus(); next.click();
  });
  document.querySelector(".bench").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "whole") { query && tab === "parts" ? go("net-" + query) : go(tab === "parts" ? "parts" : ""); return; }
    if (b.dataset.id !== undefined) go(b.dataset.id === chosen && b.classList.contains("pin") ? "" : b.dataset.id);
    else if (b.dataset.part !== undefined) go(b.dataset.part && b.dataset.part !== chosen ? "part-" + b.dataset.part : query ? "net-" + query : "parts");
    else if (b.dataset.net) go("net-" + b.dataset.net);
    else if (b.dataset.shot) go("case-" + (+b.dataset.shot + 1));
    else if (b.dataset.set) {
      const [what, v] = b.dataset.set.split(":");
      if (what === "Side") { if (parts[chosen] && parts[chosen].side !== v) { chosen = null; history.replaceState(null, "", "#parts"); } side = v; } else show = v;
      partsView();
      foot.querySelector(`[data-set="${b.dataset.set}"]`).focus();
    }
  });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && chosen && !document.querySelector("dialog[open]")) go(tab === "parts" ? (query ? "net-" + query : "parts") : ""); });
  addEventListener("hashchange", read);
  phone.addEventListener("change", read);
  new ResizeObserver(() => { if (tab === "connections") placeLabels(scene); }).observe(stage);
  read();
})();
