/* Board overview. One stage: the open case, both board faces, the bare board and the case pictures lie over each other and
   fade, and the camera keeps the place on the board. All facts come from board-data.js (site/board.py). */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const stage = $("stage"), scene = $("scene"), pins = $("pins"), detail = $("detail"), tag = $("tag"), film = $("film"), field = $("q");
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const items = new Map(BOARD.items.map((i) => [i.id, i])), parts = BOARD.parts, views = BOARD.views;
  const alias = new Map(BOARD.items.flatMap((i) => i.with.map((w) => [w, i.id])));     // shape → connection
  const phone = matchMedia("(max-width: 860px)"), mouse = matchMedia("(hover: hover)");
  const show = BoardStage(scene);
  show.adopt("case", $("first"));
  // view: name of the layer. chosen: connection or part. net: every part on it.
  let view = "case", build = "spi", chosen = null, net = "", over = null, drawn = "", tagWidth = 0;

  // As close as the picture stays clear on this screen, at most 9 times.
  const closest = () => Math.max(2, Math.min(9, 1.6 * (views[view] || BOARD.scenes[+view.slice(5)]).px / (stage.clientWidth * devicePixelRatio || 1)));
  const cam = Camera(stage, scene, { max: closest, home: () => view === "case" && phone.matches ? [.494, .47, 1.5] : [.5, .5, 1], moved: (c, settled) => { place(); if (settled) { show.sharpen(view, c); later(); } } });
  const title = (id) => id === "USB" ? "USB-C" : id;
  const shapesOf = (ref) => items.has(ref) ? items.get(ref).with : [ref];
  const own = (shape) => alias.get(shape) || shape;
  const onNet = (n) => Object.keys(parts).filter((r) => parts[r].pads.some((p) => p[1] === n));
  const padsOf = (n) => Object.keys(parts).flatMap((r) => parts[r].pads.flatMap((p, i) => p[1] === n ? `${r}:${i}` : []));
  const seen = (v, ids) => views[v] ? ids.filter((id) => show.shape(v, id)) : [];

  /* --- Views --- */
  const layerFor = (side, b) => b === "bare" ? "bare-" + side : side === "top" && b === "dms" ? "dms" : side;
  const sideOf = (v) => v === "case" || /^shot/.test(v) ? "" : /bottom/.test(v) ? "bottom" : "top";
  const flat = (m, x, y) => { const w = m[6] * x + m[7] * y + m[8]; return [(m[0] * x + m[1] * y + m[2]) / w, (m[3] * x + m[4] * y + m[5]) / w]; };

  /* The same place of the board in another view. */
  function carry(from, to) {
    const a = views[from], b = views[to], W = stage.clientWidth, H = stage.clientHeight;
    if (!a || !b || cam.goal.z <= 1.01) return null;
    const g = cam.goal, u = (W / 2 - g.x) / g.z / W, v = (H / 2 - g.y) / g.z / H;
    const [x, y] = flat(a.back, u, v), p = flat(b.to, x, y), wide = (m) => Math.hypot(flat(m, x + 1, y)[0] - flat(m, x, y)[0], (flat(m, x + 1, y)[1] - flat(m, x, y)[1]) / 1.6);
    return [p[0], p[1], g.z * wide(a.to) / wide(b.to)];
  }
  const centre = ([u, v, z], ms) => (z = Math.min(z, cam.most()), cam.to(stage.clientWidth * (.5 - u * z), stage.clientHeight * (.5 - v * z), z, ms));
  const HOME = [];                                                        // as a target: everything in view
  const go = (target, ms) => target === HOME ? cam.home(ms) : centre(target, ms);

  let turn = 0, opening = true;                                          // the address may ask for another view than the one in the page
  async function setView(next, target, ms) {
    if (next === view) return target && go(target, ms);
    const mine = ++turn, old = view, there = carry(old, next), first = opening, layer = show.layer(next), below = show.layer(old);
    view = next;
    if (first) below.style.visibility = "hidden";                         // not the wrong picture first
    marks();
    const img = layer.querySelector("img");
    if (!img.complete || !img.naturalWidth) try { await img.decode(); } catch (e) { /* the browser shows the text */ }
    if (mine !== turn) return;
    // The old picture stays where it is on the screen while the camera is already at the new place.
    const was = { x: cam.x, y: cam.y, z: cam.z };
    if (there) centre(there, 0); else cam.home(0);
    cam.settle();
    const z = was.z / cam.z;
    for (const l of scene.querySelectorAll(".layer")) if (l !== below && l !== layer) l.remove();
    below.style.transform = `translate(${(was.x - cam.x) / cam.z}px,${(was.y - cam.y) / cam.z}px) scale(${z})`;
    layer.style.transform = layer.style.visibility = "";
    layer.classList.toggle("on", first);
    scene.append(layer);
    layer.getBoundingClientRect();
    layer.classList.add("on");
    if (target) go(target, ms);
    setTimeout(() => { if (mine === turn) { below.remove(); below.style.transform = below.style.visibility = ""; } }, 420);
    setTimeout(() => { if (mine === turn) show.warm(view); }, 1500);
    light(); show.sharpen(view, cam);
  }
  function marks() {
    const side = sideOf(view);
    for (const b of document.querySelectorAll("[data-view]")) b.setAttribute("aria-pressed", b.dataset.view === (side || view));
    $("builds").classList.toggle("away", !side);
    for (const b of $("builds").children) { b.setAttribute("aria-pressed", b.dataset.build === build); b.disabled = !side; b.hidden = side === "bottom" && b.dataset.build === "dms"; }
    $("builds").firstElementChild.textContent = side === "bottom" ? "Parts" : "SPI build";
    for (const b of film.querySelectorAll("button")) b.setAttribute("aria-pressed", b.dataset.shot === view);
    stage.dataset.view = view;
  }

  /* --- Light on parts: hover, choice, net --- */
  const REST = 150;       // ms the pointer rests on a part before the picture changes; its name shows at once
  function light(delay = 0) {
    // Of a net its pads come up, not the whole parts.
    const picked = net ? padsOf(net) : chosen ? shapesOf(chosen) : [], line = over && over.startsWith("net:") ? over.slice(4) : "";
    const h = line ? padsOf(line) : over && over !== chosen ? shapesOf(over) : [];
    // The part under the pointer joins the chosen one in the same light.
    show.glow(view, [...new Set([...picked, ...h])], seen(view, picked).length ? "chosen" : "hover", delay);
    for (const p of pins.children) { p.setAttribute("aria-pressed", p.dataset.id === chosen); p.classList.toggle("lit", p.dataset.id === over); }
    // Labels and lines of the list that are not on the net step back.
    const members = (line || net) && new Set(onNet(line || net).map(own));
    for (const e of [...pins.children, ...scene.querySelectorAll(".leaders g"), ...detail.querySelectorAll(".choose [data-ref]")]) e.classList.toggle("aside", !!members && !members.has(e.dataset.id || e.dataset.ref));
  }
  function hover(ref, fromStage) {
    if (ref !== over) {
      over = ref;
      light(REST);
      for (const b of detail.querySelectorAll(".lit")) b.classList.remove("lit");
      if (ref && fromStage) detail.querySelector(`[data-ref="${CSS.escape(ref)}"]`)?.classList.add("lit");
    }
    const id = ref && !ref.startsWith("net:") && views[view] ? ref : "";
    if (id && id !== tag.dataset.ref) {
      const about = items.has(id) ? items.get(id).name : parts[id] ? parts[id].value : "";
      tag.innerHTML = `<b>${esc(title(id))}</b> ${esc(id === "USB" ? "Bench supply and data" : about)}`;
      tag.dataset.ref = id;
      tagWidth = tag.offsetWidth;
    }
    tag.classList.toggle("on", !!id && !(view === "case" && items.has(id) && !stage.classList.contains("near")));
    place();
  }
  function place() {
    if (!tag.classList.contains("on") || !tag.dataset.ref) return;
    const names = shapesOf(tag.dataset.ref), b = show.box(view, names.filter((n) => !/cable|socket/.test(n)).concat()) || show.box(view, names);
    if (!b) return tag.classList.remove("on");
    const W = stage.clientWidth, H = stage.clientHeight, half = tagWidth / 2 + 8;
    const x = cam.x + (b[0] + b[2] / 2) * W * cam.z, top = cam.y + b[1] * H * cam.z, low = cam.y + (b[1] + b[3]) * H * cam.z;
    const y = top > 42 ? top - 36 : Math.min(H - 36, low + 10);
    tag.style.transform = `translate(${Math.max(half, Math.min(W - half, x)).toFixed(1)}px,${y.toFixed(1)}px) translateX(-50%)`;
  }

  /* --- Panel --- */
  const linkList = (links) => `<ul class="links">${links.map(([url, text]) => `<li><a href="${esc(url)}">${esc(text)}</a></li>`).join("")}</ul>`;
  const wire = (c) => c ? `<i class="wire ${c}"></i>` : "";
  const netButton = (n) => n ? `<button type="button" class="net" data-net="${esc(n)}">${esc(n)}</button>` : "";
  const table = (t) => `<table class="contacts${t.wires ? " wires" : ""}"><thead><tr>${t.head.map((h) => `<th scope="col">${esc(h) || '<span class="vh">Contact</span>'}</th>`).join("")}</tr></thead><tbody>${
    t.rows.map((r) => {
      const last = t.head.at(-1) === "Net" ? netButton : esc;
      const cells = t.wires ? [r[0], wire(r[1]) + esc(r[2]), ...r.slice(3).map((c, i, a) => i === a.length - 1 ? last(c) : esc(c))] : r.map((c, i) => i === 1 && r.length === 5 ? null : i === r.length - 1 ? last(c) : esc(c)).filter((c) => c !== null);
      if (t.head.length === 3 && r.length === 5) cells.splice(1, 1);
      return `<tr${/^(unused|)$/i.test(String(r[3] ?? "x")) ? ' class="unused"' : ""}>${cells.map((c, i) => i ? `<td>${c}</td>` : `<th scope="row">${c}</th>`).join("")}</tr>`;
    }).join("")}</tbody></table>`;
  const entry = (ref, text, note = "") => `<li><button type="button" data-ref="${ref}"><b>${esc(title(ref))}</b> <span>${esc(text)}</span>${note ? ` <i>${note}</i>` : ""}</button></li>`;
  const back = '<button type="button" class="plain" data-ref="">Back to the list</button>';

  function connection(item) {
    const order = BOARD.items, at = order.indexOf(item), t = item.table, id = item.id;
    const danger = id === "P1" || id === "P2" ? `<p class="danger"><b>Same plug as ${id === "P1" ? "P2 battery" : "P1 speed"}.</b> In P1 the battery is reversed and bypasses the fuse. Label both cables and connect the battery last.</p>` : "";
    return `<h2>${id === "USB" ? "USB-C" : `${id} <span>${esc(item.name)}</span>`}</h2>${danger}${item.words.map((w) => `<p>${esc(w)}</p>`).join("")}
      ${t ? t.long ? `<details class="pads"><summary>${t.rows.length} connected pads</summary>${table(t)}</details>` : table(t) : ""}${linkList(item.links)}
      <div class="walk"><button type="button" class="plain" data-ref="${order[(at + order.length - 1) % order.length].id}">Previous</button><button type="button" class="plain" data-ref="${order[(at + 1) % order.length].id}">Next</button>${back}</div>`;
  }
  const fitted = { Fit: "fitted", DNP: "left empty", Mechanical: "mechanical" };
  function partInfo(ref) {
    const part = parts[ref], nets = part.pads.filter((p) => p[1]);
    return `<h2>${ref} <span>${esc(part.value)}</span></h2>
      <p>${part.side === "F" ? "Top side" : "Underside"}. SPI build: ${fitted[part.spi] || esc(part.spi)}. DMS build: ${fitted[part.dms] || esc(part.dms)}.</p>
      ${nets.length ? table({ head: ["Pad", "Net"], rows: nets }) : ""}<div class="walk">${back}</div>`;
  }
  const elsewhere = (r) => !parts[r] || views[view] && views[view].shapes[r] ? "" : parts[r].side === "F" ? "top" : "underside";
  function listing() {
    const q = field.value.trim();
    if (q) {
      const { refs, nets, netFirst } = BoardSearch(BOARD, q);
      if (!refs.length && !nets.length) return "<p class='fine'>Nothing found. Try R15, 100n or SENSOR.</p>";
      const lines = nets.length ? `<h3>Nets</h3><p class="nets">${nets.map(netButton).join(" ")}</p>` : "";
      const list = refs.length ? `<h3>Parts</h3><ul class="choose parts">${refs.map(([id, text, ref]) => entry(id, text, elsewhere(ref))).join("")}</ul>` : "";
      return netFirst ? lines + list : list + lines;
    }
    const side = sideOf(view) === "bottom" ? "B" : "F", all = Object.keys(parts).filter((r) => parts[r].side === side && !/^(TP|H)\d/.test(r));
    const list = (refs) => `<ul class="choose parts">${refs.map((r) => entry(own(r), parts[r].value)).join("")}</ul>`;
    if (sideOf(view)) return `<h2>${side === "F" ? "Top side" : "Underside"} <span>${all.length} parts</span></h2>${list(all)}`;
    return `<h2>Connections</h2><ul class="choose">${BOARD.items.map((i) => entry(i.id, i.id === "USB" ? "Bench supply and data" : i.name)).join("")}</ul>
      <details class="pads"><summary>All ${all.length} parts on the top side</summary>${list(all)}</details>`;
  }
  const many = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  function netInfo(n) {
    const on = { F: [], B: [] }, through = padsOf(n).filter((id) => parts[id.split(":")[0]].through).length;
    for (const r of onNet(n)) on[parts[r].side].push(r);
    const flat = (side) => on[side].reduce((sum, r) => sum + (parts[r].through ? 0 : parts[r].pads.filter((p) => p[1] === n).length), 0);
    const counts = [[flat("F"), "on the top side"], [flat("B"), "on the underside"], [through, "through the board"]].filter(([c]) => c).map(([c, where], i) => `${i ? c : many(c, "pad")} ${where}`);
    // The side in view comes first.
    const order = sideOf(view) === "bottom" ? ["B", "F"] : ["F", "B"], names = { F: "Top side", B: "Underside" };
    const pads = (r) => { const p = parts[r].pads.filter((x) => x[1] === n).map((x) => x[0]); return `pad${p.length > 1 ? "s" : ""} ${p.join(", ")}`; };
    return `<h2>${esc(n)} <span>net</span></h2><p>${counts.join(", ")}.</p>
      <p><a href="hardware/v1/layout.html#L1+L4/net-${encodeURIComponent(n)}">${esc(n)} in the copper layers</a></p>
      ${order.filter((s) => on[s].length).map((s) => `<h3>${names[s]}</h3><ul class="choose parts">${on[s].map((r) => entry(own(r), items.get(own(r))?.name || parts[r].value, pads(r))).join("")}</ul>`).join("")}<div class="walk">${back}</div>`;
  }
  function panel() {
    const shot = /^shot/.test(view) && !chosen && !net && !field.value ? BOARD.scenes[+view.slice(5)] : null;
    const key = [chosen, net, field.value, shot ? view : chosen ? "" : sideOf(view)].join("|");
    if (key === drawn) return;
    drawn = key;
    const inside = detail.contains(document.activeElement);
    detail.innerHTML = `<div class="turn-in">${shot ? `<h2>${esc(shot.name)}</h2><p>${esc(shot.text)}</p>${linkList([shot.link])}<div class="walk"><button type="button" class="plain" data-view="case">Back to the open case</button></div>`
      : items.has(chosen) ? connection(items.get(chosen)) : chosen ? partInfo(chosen)
        : net ? netInfo(net) : listing()}</div>`;
    $("panel").scrollTop = 0;
    if (inside) { const h = detail.querySelector("h2, h3"); if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); } }
  }

  /* --- History --- */
  /* An entry holds the whole state. Another part or net makes a new entry; the view, the zoom and typing only change the one
     that is there. What the wheel brings up replaces only what the wheel brought up before, never a part someone picked. */
  let held = { what: "", wheel: false }, saving = 0;
  const now = () => ({ board: 1, view, build, chosen, net, query: field.value, place: cam.goal.z <= cam.homeZ() * 1.001 ? null
    : [(stage.clientWidth / 2 - cam.goal.x) / cam.goal.z / stage.clientWidth, (stage.clientHeight / 2 - cam.goal.y) / cam.goal.z / stage.clientHeight, cam.goal.z].map((v) => +v.toFixed(4)) });
  function keep() {
    clearTimeout(saving);
    saving = 0;
    try { history.replaceState(now(), ""); } catch (e) { /* too many changes at once, the next one counts */ }
  }
  const later = () => { clearTimeout(saving); saving = setTimeout(keep, 250); };
  addEventListener("pagehide", () => { if (saving) keep(); });
  function address(how) {
    const h = net ? "net-" + net : items.has(chosen) ? chosen : chosen ? "part-" + chosen : view === "case" ? "" : /^shot/.test(view) ? "case-" + (+view.slice(5) + 1) : view;
    const what = net ? "net-" + net : chosen || "", fresh = what !== held.what && (how === "pick" || (how === "wheel" && held.what && !held.wheel));
    clearTimeout(saving);
    saving = 0;
    held = { what, wheel: how === "wheel" || (held.wheel && what === held.what) };
    try { history[fresh ? "pushState" : "replaceState"](now(), "", h ? "#" + encodeURIComponent(h) : location.pathname + location.search); } catch (e) { later(); }
  }
  addEventListener("popstate", (e) => { if (e.state?.board) restore(e.state); });
  function restore(s, ms) {
    clearTimeout(saving);
    saving = 0;
    chosen = parts[s.chosen] || items.has(s.chosen) ? s.chosen : null;
    net = s.net && onNet(s.net).length ? s.net : "";
    build = s.build; field.value = s.query || ""; over = null;
    held = { what: net ? "net-" + net : chosen || "", wheel: false };
    setView(views[s.view] || BOARD.scenes[/^shot-(\d)$/.exec(s.view)?.[1]] ? s.view : "case", s.place || HOME, ms);
    marks(); light(); panel(); place();
  }

  /* --- Choice --- */
  function update(how) { address(how); light(); panel(); }

  function choose(ref, how = "pick") {
    const fly = how !== "wheel";
    if (how === "pick") keep();                     // the entry that is left remembers the place
    chosen = ref || null; net = "";
    if (chosen && fly) {
      const here = views[view] && show.box(view, shapesOf(chosen)), item = items.get(chosen), part = parts[chosen];
      const next = here ? view : item ? "case" : layerFor(part.side === "F" ? "top" : "bottom", build);
      setView(next, item && next === "case" ? [item.x, item.y, item.zoom * (phone.matches ? 1.25 : 1)] : fit(next, chosen));
    } else if (fly) cam.home();
    update(how);
  }
  function fit(v, ref) {
    const b = show.box(v, shapesOf(ref).filter((n) => !/cable/.test(n))) || show.box(v, shapesOf(ref));
    if (!b) return null;
    return [b[0] + b[2] / 2, b[1] + b[3] / 2, Math.max(2, Math.min(4.6, .26 / Math.max(b[2], b[3])))];
  }
  /* A net is shown on a side of the board, where its pads can be seen: the one in view, or the one with more of them. */
  function chooseNet(n, how = "pick") {
    if (how === "pick") keep();
    net = n; chosen = null;
    const ids = padsOf(n), sides = ["top", "bottom"].map((s) => layerFor(s, build));
    const next = sideOf(view) && seen(view, ids).length ? view : seen(sides[1], ids).length > seen(sides[0], ids).length ? sides[1] : sides[0];
    // Pads that lie close together are easier to find from closer.
    const b = show.box(next, ids), z = b ? Math.min(2.6, .5 / Math.max(b[2], b[3])) : 1;
    setView(next, z > 1.4 ? [b[0] + b[2] / 2, b[1] + b[3] / 2, z] : HOME);
    update(how);
  }

  /* Wheel: the nearest part comes up as the picture grows, and goes when everything is in view again. */
  let calmDown = 0, near = null;
  const gap = ([l, t, w, h], x, y) => Math.hypot(Math.max(l - x, 0, x - l - w), Math.max(t - y, 0, y - t - h) / 1.6);
  function nearest(x, y) {
    const all = views[view].shapes, few = view === "case" && cam.goal.z < 3.2, refs = few ? BOARD.items.map((i) => i.id) : [...new Set(Object.keys(all).map(own))];
    let best = null, least = .12;
    for (const r of refs) {
      const names = shapesOf(r).filter((n) => all[n] && !/P\d cable/.test(n));
      const b = names.length && show.box(view, names);
      if (!b) continue;
      const d = gap(b, x, y) + Math.sqrt(b[2] * b[3]) * .06;      // of two hits the smaller one
      if (d < least) { least = d; best = r; }
    }
    return best;
  }
  stage.addEventListener("wheel", (e) => {                       // after the one of the camera
    if (!e.defaultPrevented || !views[view]) return;
    if (net) return;                                             // a net stays chosen while someone looks closer at its pads
    const start = cam.homeZ(), [x, y] = cam.at(e.clientX, e.clientY);
    if (cam.goal.z > start * 1.35) near = nearest(x, y); else near = null;
    if (near) hover(near, true);
    clearTimeout(calmDown);
    calmDown = setTimeout(() => {

      if (near && near !== chosen && e.deltaY < 0) choose(near, "wheel");
      else if (!near && chosen && cam.goal.z <= start * 1.01) choose(null, "wheel");
    }, 130);
  });

  /* --- Input --- */
  const refAt = (t) => { const s = t.closest?.("[data-ref]"), p = t.closest?.(".pin"); return s ? own(s.dataset.ref) : p ? p.dataset.id : null; };
  let leave = 0;
  stage.addEventListener("pointermove", (e) => {
    if (e.pointerType === "touch" || stage.classList.contains("grabbed")) return;
    const ref = refAt(e.target);
    clearTimeout(leave);
    if (ref) hover(ref, true); else leave = setTimeout(() => hover(null), 60);
  });
  stage.addEventListener("pointerleave", () => { clearTimeout(leave); hover(null); });
  stage.addEventListener("click", (e) => {
    if (e.target.closest(".stage-tools")) return;
    const ref = refAt(e.target);
    if (ref) choose(ref === chosen ? null : ref); else if (chosen || net) { keep(); chosen = null; net = ""; update("pick"); }
  });
  for (const [on, off] of [["pointerover", "pointerout"], ["focusin", "focusout"]]) {
    $("panel").addEventListener(on, (e) => {
      if (e.pointerType === "touch") return;
      const r = e.target.closest("[data-ref]"), n = e.target.closest("[data-net]");
      hover(n ? "net:" + n.dataset.net : r && r.dataset.ref || null);
    });
    $("panel").addEventListener(off, (e) => { if (!$("panel").contains(e.relatedTarget)) hover(null); });
    pins.addEventListener(on, (e) => { const p = e.target.closest(".pin"); if (p && on === "focusin") hover(p.dataset.id, true); });
  }
  document.querySelector(".board").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || stage.contains(b)) return;
    const d = b.dataset;
    if (d.net) chooseNet(d.net);
    else if (d.ref !== undefined) choose(d.ref);
    else if (d.view || d.build) {
      if (d.build) build = d.build;
      const next = d.view === "case" ? "case" : layerFor(d.view || sideOf(view), d.view === "bottom" && build === "dms" ? "spi" : build);
      setView(next); update();                                  // a part or net stays chosen, also on the side where it is not
    } else if (d.shot) {
      if (chosen || net) keep();
      chosen = null; net = ""; field.value = "";
      setView(d.shot); update("pick");
      if (stage.getBoundingClientRect().top < 0 || phone.matches) stage.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  });
  $("whole").onclick = () => choose(null);
  $("closer").onclick = () => cam.by(1.7, undefined, undefined, 300);
  $("wider").onclick = () => cam.by(1 / 1.7, undefined, undefined, 300);
  field.oninput = () => { chosen = null; net = ""; update(); };
  field.onkeydown = (e) => { if (e.key === "Enter") detail.querySelector("[data-net], [data-ref]")?.click(); };
  addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (chosen || net || cam.goal.z > cam.homeZ()) choose(null);
  });

  // The address holds the state: #P4, #part-R15, #net-GND, #top, #bottom, #case-2.
  function read(first) {
    const h = decodeURIComponent(location.hash.slice(1)), ref = h.replace(/^part-/, "");
    if (h.startsWith("net-") && onNet(h.slice(4)).length) chooseNet(h.slice(4), "link");
    else if (items.has(h) || (h.startsWith("part-") && parts[ref])) choose(own(ref), "link");
    else {
      chosen = null; net = "";
      const shot = /^case-(\d)$/.exec(h);
      setView(shot && BOARD.scenes[shot[1] - 1] ? "shot-" + (shot[1] - 1) : h === "parts" ? "top" : h === "top" || h === "bottom" || views[h] ? h : "case");
      if (h.startsWith("bare")) build = "bare";
      if (!first) cam.home();
      update();
    }
    marks();
  }
  addEventListener("hashchange", () => { if (!history.state?.board) read(); });
  phone.addEventListener("change", () => cam.home(0));
  new ResizeObserver(() => placeLabels(scene)).observe(stage);
  placeLabels(scene);
  cam.home(0);
  marks();
  if (history.state?.board) restore(history.state, 0); else read(true);
  opening = false;
  panel();
  // The other pictures of the board come while nothing else happens, so that a change of view starts at once.
  if (!navigator.connection?.saveData) addEventListener("load", () => (window.requestIdleCallback || setTimeout)(() => { for (const v of ["top", "bottom"]) show.layer(v); show.warm(view); }));
})();
