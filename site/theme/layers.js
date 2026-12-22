/* Copper layers: one drawing per layer, stacked, so that fading a layer costs no new drawing. The nets are known for every
   piece of copper (layers-data.js, collected by site/layers.py from the KiCad boards). Unit: hundredths of a millimetre. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), stage = $("stage"), scene = $("scene"), tip = $("tip"), nets = $("nets"), list = $("layer-list");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  // Number in the data, short name, name, word in the address. Copper first, in the order of the board from top to bottom.
  const ROWS = [[3, "L1", "Top", "L1"], [0, "L2", "GND", "L2"], [1, "L3", "Signal + GND", "L3"], [2, "L4", "Bottom", "L4"],
    [4, "", "Top silk", "silk"], [5, "", "Top outlines", "outlines"], [6, "", "Bottom silk", "bottom-silk"], [7, "", "Bottom outlines", "bottom-outlines"]];
  const COPPER = ["L2", "L3", "L4", "L1"], FRONT = [3, 2, 1, 0], WORD = new Map(ROWS.map((r) => [r[0], r[3]]));
  const PRESETS = { top: [3, 4], bottom: [2, 6], inner: [0, 1], all: [0, 1, 2, 3] };
  const pen = document.createElement("canvas").getContext("2d");
  let name = "", board = null, shown = new Set(PRESETS.top), pinned = -1, lit = -1, peek = null, query = "";

  /* --- Geometry --- */
  /* Corner points of path data with M, l, h and v, as [x1, y1, x2, y2] per step. */
  function steps(d) {
    const out = [];
    let x = 0, y = 0;
    for (const [, kind, rest] of d.matchAll(/([Mlhv])([^Mlhvz]*)/g)) {
      const n = rest.match(/-?\d+/g).map(Number), [px, py] = [x, y];
      if (kind === "M") { [x, y] = n; continue; }
      x += kind === "v" ? 0 : n[0];
      y += kind === "v" ? n[0] : kind === "h" ? 0 : n[1];
      out.push([px, py, x, y]);
    }
    return out;
  }
  const disc = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0z`;
  const padPath = ([, , , , x, y, w, h]) => h ? `M${x - w / 2} ${y - h / 2}h${w}v${h}h${-w}z` : disc(x, y, w / 2);
  const onLayer = (pad, layer) => pad[3] === layer || pad[3] < 0;

  function prepare(b) {
    if (b.tracks) return;
    b.tracks = [];
    b.vias = [];
    b.nets.forEach(([, lines, vias], net) => {
      for (const layer in lines) for (const [width, d] of lines[layer]) for (const s of steps(d)) b.tracks.push({ net, layer: +layer, width, s });
      for (let i = 0; i < vias.length; i += 2) b.vias.push([net, vias[i], vias[i + 1]]);
    });
    b.planes = b.nets.flatMap(([, , , planes], net) => Object.entries(planes).map(([layer, d]) => ({ net, layer: +layer, shape: new Path2D(d) })));
    b.drills = b.holes.map(([x, y, r]) => disc(x, y, r)).join("") + b.vias.map(([, x, y]) => disc(x, y, 15)).join("") + b.pads.map((p) => p[8] ? disc(p[4], p[5], p[8]) : "").join("");
  }

  /* What lies under a point: pads and vias, then the closest track, then a plane. */
  function hit(x, y, reach) {
    const copper = FRONT.filter((l) => shown.has(l));
    for (const layer of copper) for (const p of board.pads) {
      if (onLayer(p, layer) && (p[7] ? Math.abs(x - p[4]) <= p[6] / 2 && Math.abs(y - p[5]) <= p[7] / 2 : Math.hypot(x - p[4], y - p[5]) <= p[6] / 2)) return { net: p[2], pad: p };
    }
    if (copper.length) for (const [net, vx, vy] of board.vias) if (Math.hypot(x - vx, y - vy) <= 30) return { net, via: true };
    let best = null, far = Infinity;
    for (const t of board.tracks) {
      if (!shown.has(t.layer)) continue;
      const [ax, ay, bx, by] = t.s, dx = bx - ax, dy = by - ay, q = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)));
      // A track in front wins against one behind it at the same place.
      const away = Math.max(0, Math.hypot(x - ax - q * dx, y - ay - q * dy) - t.width / 2) + FRONT.indexOf(t.layer) * .01;
      if (away < far && away <= reach) { far = away; best = t; }
    }
    if (best) return { net: best.net, track: best };
    for (const layer of copper) for (const p of board.planes) if (p.layer === layer && pen.isPointInPath(p.shape, x, y, "evenodd")) return { net: p.net, plane: layer };
    return null;
  }

  /* --- Drawing --- */
  const svg = (cls, inner) => `<svg class="${cls}" viewBox="${board.view.join(" ")}" aria-hidden="true">${inner}</svg>`;
  const strokes = (byWidth) => [...byWidth].map(([w, d]) => w ? `<path stroke-width="${w}" d="${d}"/>` : `<path class="full" d="${d}"/>`).join("");
  function copper(layer) {
    const widths = new Map();
    let planes = "";
    for (const [, lines, , fill] of board.nets) {
      for (const [w, d] of lines[layer] || []) widths.set(w, (widths.get(w) || "") + d);
      planes += fill[layer] || "";
    }
    const solid = board.pads.map((p) => onLayer(p, layer) ? padPath(p) : "").join("") + board.vias.map(([, x, y]) => disc(x, y, 30)).join("") + (board.free[layer] || "");
    return svg(`sheet c${layer}`, `${planes ? `<path class="plane" d="${planes}"/>` : ""}${strokes(widths)}<path class="full" d="${solid}"/>`).replace("<svg", `<svg data-layer="${layer}"`);
  }
  function draw() {
    scene.innerHTML = svg("base", `<path class="body" d="${board.edge}"/>`) + [0, 1, 2, 3].map(copper).join("")
      + [7, 6, 5, 4].map((l) => svg(`sheet c${l}`, strokes(board.art[l] || [])).replace("<svg", `<svg data-layer="${l}"`)).join("")
      + svg("drills", `<path d="${board.drills}"/><path class="rim" d="${board.edge}"/>`) + svg("lit", "");
    if (stage.animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) scene.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 220, easing: "ease-out" });
  }
  /* Which layers are strong, faint or gone. */
  function fade() {
    for (const s of scene.querySelectorAll(".sheet")) {
      const l = +s.dataset.layer, on = shown.has(l);
      s.classList.toggle("off", !(on || peek === l));
      s.classList.toggle("faint", peek === null ? lit >= 0 : peek !== l);
    }
    scene.querySelector(".lit").classList.toggle("off", lit < 0 || peek !== null);
  }
  function light(net) {
    if (net === lit) return;
    lit = net;
    if (net >= 0) {
      const [, lines, vias, planes] = board.nets[net], pads = board.pads.filter((p) => p[2] === net);
      let round = "", inner = "";
      for (let i = 0; i < vias.length; i += 2) { round += disc(vias[i], vias[i + 1], 30); inner += disc(vias[i], vias[i + 1], 15); }
      for (const p of pads) if (p[8]) inner += disc(p[4], p[5], p[8]);
      scene.querySelector(".lit").innerHTML = [0, 1, 2, 3].map((l) => `<g class="c${l}${shown.has(l) ? "" : " away"}">${planes[l] ? `<path class="plane" d="${planes[l]}"/>` : ""}${strokes(lines[l] || [])}<path class="full" d="${pads.filter((p) => onLayer(p, l)).map(padPath).join("")}"/></g>`).join("")
        + `<path class="round" d="${round}"/><path class="inner" d="${inner}"/>`;
    }
    fade();
    for (const b of nets.querySelectorAll("[data-net]")) b.classList.toggle("on", +b.dataset.net === net);
  }

  /* --- Camera --- */
  const LENGTHS = [1000, 500, 200, 100, 50, 20, 10];
  const scale = () => Math.min(stage.clientWidth / board.view[2], stage.clientHeight / board.view[3]);
  const cam = Camera(stage, scene, { max: 16, moved(c) {
    if (!board) return;
    const s = scale() * c.z, length = LENGTHS.find((l) => l * s < 130) || 10;
    $("rule").style.width = `${length * s}px`;
    $("rule").firstChild.textContent = `${length / 100} mm`;
    $("zoom-out").disabled = c.goal.z <= 1.001;
    $("zoom-in").disabled = c.goal.z >= 15.99;
    if (c.goal.z !== c.z) tip.hidden = true;
  } });
  const spot = (cx, cy) => {
    const [u, v] = cam.at(cx, cy), s = scale(), [x, y, w, h] = board.view;
    return [x + w / 2 + (u - .5) * stage.clientWidth / s, y + h / 2 + (v - .5) * stage.clientHeight / s];
  };
  function flyTo(net) {
    const [, lines, vias] = board.nets[net], x = [], y = [];
    for (const l in lines) for (const [, d] of lines[l]) for (const s of steps(d)) { x.push(s[0], s[2]); y.push(s[1], s[3]); }
    for (let i = 0; i < vias.length; i += 2) { x.push(vias[i]); y.push(vias[i + 1]); }
    for (const p of board.pads) if (p[2] === net) { x.push(p[4] - p[6] / 2, p[4] + p[6] / 2); y.push(p[5] - (p[7] || p[6]) / 2, p[5] + (p[7] || p[6]) / 2); }
    const s = scale(), W = stage.clientWidth, H = stage.clientHeight, [vx, vy, vw, vh] = board.view;
    const left = (Math.min(...x) - vx - vw / 2) * s / W + .5, top = (Math.min(...y) - vy - vh / 2) * s / H + .5;
    cam.show(left, top, (Math.max(...x) - Math.min(...x)) * s / W, (Math.max(...y) - Math.min(...y)) * s / H, .72);
  }

  /* --- Panel --- */
  function layerList() {
    list.innerHTML = ROWS.filter(([l]) => l < 4 || board.art[l]?.some(([, d]) => d)).map(([l, short, long]) => `<li data-layer="${l}"><label><input type="checkbox"><i class="c${l}"></i><span>${short ? `<b>${short}</b> ` : ""}${long}</span></label><button type="button">Only this</button></li>`).join("");
  }
  function sync() {
    for (const li of list.children) li.querySelector("input").checked = shown.has(+li.dataset.layer);
    const now = [...shown].sort().join();
    for (const b of $("presets").children) b.setAttribute("aria-pressed", PRESETS[b.value].join() === now);
  }
  const millimetres = (v) => (v / 100).toFixed(1);
  function facts(net) {
    const [, lines, vias, planes] = board.nets[net], length = {};
    for (const l in lines) for (const [, d] of lines[l]) for (const [a, b, c, e] of steps(d)) length[l] = (length[l] || 0) + Math.hypot(c - a, e - b);
    const on = [3, 0, 1, 2].filter((l) => length[l]).map((l) => `${millimetres(length[l])} mm on ${COPPER[l]}`);
    return [on.length ? `Tracks: ${on.join(", ")}.` : "", vias.length ? `${vias.length / 2} ${vias.length === 2 ? "via" : "vias"}.` : "No vias.",
      Object.keys(planes).length ? `Planes on ${Object.keys(planes).map((l) => COPPER[l]).join(" and ")}.` : ""].filter(Boolean).join(" ");
  }
  const partLink = (ref) => name === "carrier" && board.parts[ref] !== undefined ? `<a href="../../board.html#part-${encodeURIComponent(ref)}">${esc(ref)}</a>` : esc(ref);
  function netPanel() {
    if (pinned >= 0) {
      const net = board.nets[pinned][0], pads = board.pads.filter((p) => p[2] === pinned).sort((a, b) => a[0].localeCompare(b[0], "en", { numeric: true }));
      nets.innerHTML = `<h2 tabindex="-1">${esc(net)}</h2><p>${facts(pinned)}</p>
        <div class="net-pads"><table class="contacts"><thead><tr><th scope="col">Part</th><th scope="col">Pad</th><th scope="col">Value</th></tr></thead><tbody>${pads.map((p) => `<tr><th scope="row">${partLink(p[0])}</th><td>${esc(p[1])}</td><td>${esc(board.parts[p[0]] ?? "")}</td></tr>`).join("")}</tbody></table></div>
        <div class="walk"><button type="button" class="plain" id="back">All nets</button><button type="button" class="plain" id="fly">Show whole net</button></div>
        ${name === "carrier" ? `<p class="fine"><a href="../../board.html#net-${encodeURIComponent(net)}">Parts on ${esc(net)} in the board overview</a></p>` : ""}`;
      return;
    }
    nets.innerHTML = `<label class="field">Net, part or value<input type="search" id="q" value="${esc(query)}" placeholder="${name === "carrier" ? "GND, U7, SENSOR_1" : "GND, U1, CS1"}" autocomplete="off" spellcheck="false"></label><p class="count" id="count" role="status"></p><ul class="net-list" id="net-list"></ul>`;
    names();
  }
  function names() {
    const q = query.trim().toLowerCase(), pads = board.nets.map(() => []);
    for (const p of board.pads) if (p[2] >= 0) pads[p[2]].push(p);
    const found = board.nets.map((n, i) => i).filter((i) => !q || board.nets[i][0].toLowerCase().includes(q)
      || pads[i].some((p) => p[0].toLowerCase() === q || (board.parts[p[0]] || "").toLowerCase().includes(q)));
    $("count").textContent = q ? `${found.length} ${found.length === 1 ? "net" : "nets"} found` : `${found.length} nets`;
    $("net-list").innerHTML = found.map((i) => `<li><button type="button" data-net="${i}"${i === lit ? ' class="on"' : ""}>${esc(board.nets[i][0])}<i>${pads[i].length} ${pads[i].length === 1 ? "pad" : "pads"}</i></button></li>`).join("");
  }
  /* The list follows the board without moving the page. */
  function follow() {
    const box = $("net-list"), row = box && box.querySelector(".on");
    if (row && box.scrollHeight > box.clientHeight) {
      const top = row.offsetTop - box.offsetTop;
      if (top < box.scrollTop || top + row.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTo({ top: top - box.clientHeight / 2 });
    }
  }

  /* --- State and address: #vibration/L1+L4+silk/net-GND, only what differs from the first view --- */
  function save() {
    const same = shown.size === 2 && shown.has(3) && shown.has(4);
    const parts = [name === "vibration" && name, !same && (ROWS.filter(([l]) => shown.has(l)).map((r) => r[3]).join("+") || "none"), pinned >= 0 && "net-" + encodeURIComponent(board.nets[pinned][0])].filter(Boolean);
    history.replaceState(null, "", parts.length ? "#" + parts.join("/") : location.pathname + location.search);
  }
  function setBoard(next) {
    if (next === name) return;
    name = next;
    board = LAYERS[next];
    prepare(board);
    lit = pinned = -1;
    query = "";
    for (const b of document.querySelectorAll(".tabs button")) { const on = b.id === "tab-" + name; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; }
    $("view").setAttribute("aria-labelledby", "tab-" + name);
    $("info").textContent = `${board.name}, ${board.size.map((v) => v.toFixed(2)).join(" × ")} mm, 1.60 mm FR4`;
    $("papers").innerHTML = `<a href="${name}/${name}.pdf" download>Schematic PDF</a><a href="${name}/bom.csv" download>BOM</a><a href="overview.svg">Assembly</a>`;
    draw();
    layerList();
    cam.home(0);
  }
  function pin(net) {
    pinned = net;
    light(net);
    netPanel();
    save();
  }
  function show(layers) {
    shown = new Set(layers);
    const now = lit;
    lit = -2;                                       // layers that are off are fainter in the marked net
    light(now);
    sync();
    save();
  }
  function read() {
    const parts = decodeURIComponent(location.hash.slice(1)).split("/").filter(Boolean), byWord = new Map(ROWS.map((r) => [r[3].toLowerCase(), r[0]]));
    setBoard(parts.includes("vibration") ? "vibration" : "carrier");
    const net = parts.find((p) => p.startsWith("net-")), layers = parts.find((p) => p === "none" || p.split("+").every((w) => byWord.has(w.toLowerCase())));
    shown = new Set(layers ? layers.split("+").map((w) => byWord.get(w.toLowerCase())).filter((l) => l !== undefined) : PRESETS.top);
    pinned = net ? board.nets.findIndex((n) => n[0].toLowerCase() === net.slice(4).toLowerCase()) : -1;
    lit = -2;
    light(pinned);
    sync();
    netPanel();
  }

  /* --- Input --- */
  const WHERE = (h) => h.pad ? `${h.pad[0]} pad ${h.pad[1]}${board.parts[h.pad[0]] ? `, ${board.parts[h.pad[0]]}` : ""}` : h.via ? "Via, 0.6 mm with a 0.3 mm hole" : h.track ? `Track on ${COPPER[h.track.layer]}, ${(h.track.width / 100).toFixed(2)} mm wide` : `Plane on ${COPPER[h.plane]}`;
  let leaving = 0, point = null, asked = 0;
  function over() {
    asked = 0;
    if (!point) return;
    const [cx, cy] = point, h = hit(...spot(cx, cy), 5 / (scale() * cam.z)), b = stage.getBoundingClientRect();
    stage.classList.toggle("on-copper", !!h && h.net >= 0);
    clearTimeout(leaving);
    // A plane is nearly everywhere; it is named, but only a click marks it.
    if (h && h.net >= 0 && h.plane === undefined) { light(h.net); follow(); } else leaving = setTimeout(() => { light(pinned); follow(); }, 90);
    tip.hidden = !h;
    if (!h) return;
    tip.innerHTML = `<b>${h.net >= 0 ? esc(board.nets[h.net][0]) : "Not connected"}</b>${esc(WHERE(h))}`;
    const x = cx - b.left, y = cy - b.top, w = tip.offsetWidth, t = tip.offsetHeight;
    tip.style.transform = `translate(${Math.round(Math.max(6, Math.min(b.width - w - 6, x + 16)))}px,${Math.round(y + 20 + t > b.height ? y - t - 12 : y + 20)}px)`;
  }
  const out = () => { point = null; tip.hidden = true; stage.classList.remove("on-copper"); clearTimeout(leaving); light(pinned); };
  stage.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    if (e.buttons || e.target.closest(".stage-tools")) return out();
    point = [e.clientX, e.clientY];
    if (!asked) asked = requestAnimationFrame(over);
  });
  stage.addEventListener("pointerleave", out);
  stage.addEventListener("click", (e) => {
    if (e.target.closest(".stage-tools")) return;
    const h = hit(...spot(e.clientX, e.clientY), 9 / (scale() * cam.z)), net = h && h.net >= 0 ? h.net : -1;
    if (net !== pinned || net >= 0) pin(net === pinned ? -1 : net);
    point = [e.clientX, e.clientY];
    over();
  });
  $("zoom-out").onclick = () => cam.by(1 / 1.6, undefined, undefined, 260);
  $("zoom-in").onclick = () => cam.by(1.6, undefined, undefined, 260);
  $("whole").onclick = () => cam.home();

  nets.addEventListener("pointerover", (e) => { const b = e.target.closest("[data-net]"); if (b && e.pointerType !== "touch") light(+b.dataset.net); });
  nets.addEventListener("pointerleave", () => light(pinned));
  nets.addEventListener("focusin", (e) => { const b = e.target.closest("[data-net]"); if (b && b.matches(":focus-visible")) light(+b.dataset.net); });
  nets.addEventListener("focusout", (e) => { if (e.target.closest("[data-net]") && !nets.contains(e.relatedTarget)) light(pinned); });
  nets.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "fly") return flyTo(pinned);
    if (b.id === "back") {
      const was = pinned;
      pin(-1);
      (nets.querySelector(`[data-net="${was}"]`) || $("q")).focus({ preventScroll: true });
      light(-1);
      return follow();
    }
    pin(+b.dataset.net);
    nets.querySelector("h2").focus({ preventScroll: true });
  });
  nets.addEventListener("input", (e) => { if (e.target.id === "q") { query = e.target.value; names(); } });
  nets.addEventListener("keydown", (e) => {
    const all = [...nets.querySelectorAll("[data-net]")], at = all.indexOf(document.activeElement), by = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!by || !all.length || (at < 0 && by < 0)) return;
    e.preventDefault();
    (at + by < 0 ? $("q") : all[Math.min(all.length - 1, at + by)]).focus();
  });

  list.addEventListener("change", (e) => { const l = +e.target.closest("li").dataset.layer; shown.has(l) ? shown.delete(l) : shown.add(l); show(shown); });
  list.addEventListener("click", (e) => { if (e.target.matches("button")) show([+e.target.closest("li").dataset.layer]); });
  list.addEventListener("pointerover", (e) => { const li = e.target.closest("li"); if (li && e.pointerType !== "touch") { peek = +li.dataset.layer; fade(); } });
  list.addEventListener("pointerleave", () => { peek = null; fade(); });
  $("presets").addEventListener("click", (e) => { if (e.target.value) show(PRESETS[e.target.value]); });

  const tabs = document.querySelector(".tabs");
  const choose = (next) => { setBoard(next); netPanel(); show(shown); };
  tabs.addEventListener("click", (e) => { if (e.target.id) choose(e.target.id.slice(4)); });
  tabs.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" || e.key === "ArrowLeft") { choose(name === "carrier" ? "vibration" : "carrier"); $("tab-" + name).focus(); } });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && pinned >= 0 && !document.querySelector("dialog[open]")) { const inside = nets.contains(document.activeElement); pin(-1); if (inside) $("q").focus({ preventScroll: true }); } });
  addEventListener("hashchange", read);
  read();
  cam.home(0);
})();
