/* Live charts. A figure with data-live is a picture until it comes near the window; then its drawing is loaded as a script
   (also from a disk), takes the same place and can be read: pointer, finger or arrow keys show the values, an entry of the
   legend brings its series out. The scales come from site/charts.py; check_figures.py runs the functions of "read" with the
   numbers that are printed in the figures. */
(() => {
  "use strict";

  // Reading: from a place in the drawing to texts. No page needed here.
  const numbers = (text) => (text.match(/-?\d*\.?\d+(?:e-?\d+)?/gi) || []).map(Number);
  const read = {
    value: (axis, at) => axis.log ? 10 ** (axis.a + axis.b * at) : axis.a + axis.b * at,
    /* Text of the value at a place that is known to plus or minus "error" pixels, with no more digits than that allows. */
    text(axis, at, unit = axis.u, error = .05) {
      if (axis.steps) return axis.steps.reduce((a, b) => Math.abs(b[0] - at) < Math.abs(a[0] - at) ? b : a)[1];
      if (axis.e && Math.abs(axis.e[0] - at) < .16) return axis.e[1] + (unit ? " " + unit : "");
      if (axis.cut && axis.cut - at < .16) return "below " + axis.at.at(-1)[1] + (unit ? " " + unit : "");
      const tick = error < .1 && axis.at.find((t) => Math.abs(t[0] - at) < .16);
      if (tick) return tick[1] + (unit ? " " + unit : "");
      const v = read.value(axis, at), step = 2 * error * Math.abs(axis.b) * (axis.log ? Math.abs(v) * Math.LN10 : 1);
      const digits = Math.max(0, Math.min(9, -Math.ceil(Math.log10(step) - 1e-9)));
      let t = v.toFixed(digits);
      if (!Number(t)) t = "0";
      if (Math.abs(v) >= 1e5) t = Number(v.toPrecision(3)).toLocaleString("en");
      return t.replace("-", "−") + (unit ? " " + unit : "");
    },
    points(kind, get) {
      if (kind === "polyline") { const v = numbers(get("points")), out = []; for (let i = 0; i < v.length; i += 2) out.push([v[i], v[i + 1]]); return out; }
      const v = numbers(get("d")), out = [];
      for (let i = 0; i < v.length; i += 2) out.push([v[i], v[i + 1]]);
      return out;
    },
    /* Height of a line at x, on the straight piece between its corners, or null beside its ends. */
    height(points, x) {
      let lo = 0, hi = points.length - 1;
      if (x < points[0][0] - .06 || x > points[hi][0] + .06) return null;
      while (hi - lo > 1) { const m = (lo + hi) >> 1; points[m][0] <= x ? lo = m : hi = m; }
      const [ax, ay] = points[lo], [bx, by] = points[hi];
      return bx === ax ? ay : ay + (by - ay) * Math.min(1, Math.max(0, (x - ax) / (bx - ax)));
    },
    /* Where a pointer at x reads: a corner of the lines when they have few, the highest point close by in a spectrum. */
    snap(panel, lines, x) {
      if (panel.peaks) {
        let best = null;
        for (const p of lines[0]) if (Math.abs(p[0] - x) <= 4 && (!best || p[1] < best[1])) best = p;
        return best ? best[0] : x;
      }
      if (lines.every((l) => l.length <= 40)) {
        let best = x, gap = Infinity;
        for (const l of lines) for (const [px] of l) if (Math.abs(px - x) < gap) { gap = Math.abs(px - x); best = px; }
        return best;
      }
      return x;
    },
  };
  if (typeof document === "undefined") { globalThis.readFigure = read; return; }

  const NS = "http://www.w3.org/2000/svg", clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const STYLE = `
    :host { display: block; position: absolute; inset: 0; touch-action: pan-y pinch-zoom; cursor: zoom-in; outline: none; -webkit-tap-highlight-color: transparent; }
    svg { display: block; width: 100%; height: 100%; user-select: none; -webkit-user-select: none; }
    [data-s], [data-k] { transition: opacity .16s; }
    .off { opacity: .13; }
    .place { fill: transparent; stroke: none; cursor: crosshair; }
    .key { fill: transparent; stroke: none; cursor: pointer; outline: none; }
    .key:focus-visible { stroke: var(--ink); stroke-width: 1.5; }
    .hair { stroke: var(--soft); stroke-width: 1; fill: none; vector-effect: non-scaling-stroke; pointer-events: none; }
    .dot { fill: var(--paper); stroke-width: 2; vector-effect: non-scaling-stroke; pointer-events: none; }
    .row { fill: none; stroke: var(--soft); stroke-width: 1; vector-effect: non-scaling-stroke; pointer-events: none; }
    [hidden] { display: none; }
    .out { position: absolute; left: 0; top: 0; max-width: min(340px, 82%); padding: 5px 9px 6px; border: 1px solid var(--line); border-radius: 3px; background: var(--paper); color: var(--ink);
      font: 14px/1.4 var(--din); font-variant-numeric: tabular-nums; pointer-events: none; transform-origin: 0 0; opacity: 0; transition: opacity .14s; }
    .out.on { opacity: 1; }
    .out p { margin: 0; }
    .out .head { color: var(--soft); }
    .out .aside { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
    .out dl { display: grid; grid-template-columns: 9px minmax(0, auto) auto; column-gap: 7px; margin: 1px 0 0; align-items: baseline; }
    .out dt { grid-column: 2; }
    .out dd { margin: 0; text-align: right; white-space: nowrap; padding-left: 8px; }
    .out i { grid-column: 1; width: 9px; height: 9px; border-radius: 2px; align-self: center; }
    .out .now { font-weight: 600; }
    .out small { font-size: 13px; color: var(--soft); font-weight: 400; }
    @media (prefers-reduced-motion: reduce) { .out, [data-s], [data-k] { transition: none; } }`;

  function build(figure, label, small) {
    const host = document.createElement("div"), shadow = host.attachShadow({ mode: "open" });
    shadow.innerHTML = `<style>${STYLE}</style>${figure.svg}<div class="out" role="status"></div>`;
    host.className = "live-chart";
    host.tabIndex = 0;
    host.setAttribute("role", "group");
    host.setAttribute("aria-label", `${label}. Chart: arrow keys read the values${small ? ", Enter enlarges" : ""}.`);
    const svg = shadow.querySelector("svg"), out = shadow.querySelector(".out"), [vx, vy, vw, vh] = figure.v;
    const make = (tag, attributes, parent = svg) => {
      const e = document.createElementNS(NS, tag);
      for (const k in attributes) e.setAttribute(k, attributes[k]);
      parent.append(e);
      return e;
    };
    const all = [...svg.querySelectorAll("[data-s], [data-k]")];
    const colour = (e) => { const c = getComputedStyle(e), line = c.fill === "none" || !/^(rgb|color|oklch|lab)/.test(c.fill); return line ? c.stroke : c.fill; };

    // Lines and marks of every panel, by series.
    const panels = figure.p.map((p, k) => {
      const lines = [], marks = [];
      for (const e of svg.querySelectorAll(`[data-p="${k}"]`)) {
        const s = +e.dataset.s;
        if (e.dataset.c) { const [x, y] = numbers(e.dataset.c); marks.push({ s, x, y, e }); }
        else lines.push({ s, e, at: read.points(e.localName, (name) => e.getAttribute(name)) });
      }
      marks.sort((a, b) => a.x - b.x || a.y - b.y);
      return { ...p, lines, marks, rows: (p.g || []).flatMap((g) => g.r.map((r, i) => ({ g, r, i }))) };
    });
    // Transparent areas for the pointer: below the marks, so that they decide only the cursor.
    for (const p of panels) {
      const [a, b, c, d] = p.b, left = p.g ? vx : a;
      make("rect", { class: "place", x: left, y: b, width: c - left, height: d - b });
    }
    const hair = make("path", { class: "hair", hidden: "" }), frame = make("rect", { class: "row", hidden: "", rx: 2 }), dots = make("g", {});

    // Legend
    const pinned = new Set();
    let over = null, held = false, place = null, side = 0;
    const shown = (s) => over ? over.includes(s) : !pinned.size || pinned.has(s);
    function dim() {
      for (const e of all) {
        const mine = (e.dataset.k ?? e.dataset.s).split(" ").map(Number);
        e.classList.toggle("off", !mine.some(shown));
      }
    }
    const keys = new Map();
    for (const e of svg.querySelectorAll("[data-k]")) keys.set(e.dataset.k, [...(keys.get(e.dataset.k) || []), e]);
    const areas = [];
    const legend = () => {                              // needs a layout, so only once the chart is in the page
      for (const [k, members] of keys) {
        const mine = k.split(" ").map(Number), near = [];
        for (const e of members) {                      // the same entry can stand in several panels
          const { x, y, width, height } = e.getBBox(), box = [x, y, x + width, y + height];
          const group = near.find((g) => box[0] - g[2] < 20 && g[0] - box[2] < 20 && box[1] - g[3] < 6 && g[1] - box[3] < 6);
          if (group) { group[0] = Math.min(group[0], box[0]); group[1] = Math.min(group[1], box[1]); group[2] = Math.max(group[2], box[2]); group[3] = Math.max(group[3], box[3]); }
          else near.push(box);
        }
        near.forEach(([a, b, c, d], i) => {
          const area = make("rect", { class: "key", x: a - 4, y: b - 3, width: c - a + 8, height: d - b + 6, rx: 3, role: "button", "aria-pressed": "false", "aria-label": `Only ${mine.map((s) => figure.s[s][0]).join(", ")}` });
          if (!i) area.setAttribute("tabindex", "0");
          area.addEventListener("pointerenter", (e) => { if (e.pointerType !== "touch") { over = mine; dim(); } });
          area.addEventListener("pointerleave", () => { over = null; dim(); });
          area.addEventListener("focus", () => { if (area.matches(":focus-visible")) { over = mine; dim(); } });
          area.addEventListener("blur", () => { over = null; dim(); });
          const press = () => {
            const on = !mine.every((s) => pinned.has(s));
            for (const s of mine) on ? pinned.add(s) : pinned.delete(s);
            if (pinned.size === figure.s.length) pinned.clear();
            for (const [other, ids] of areas) other.setAttribute("aria-pressed", ids.every((s) => pinned.has(s)));
            over = null;
            dim();
            if (place) show(...place);
          };
          area.addEventListener("click", (e) => { e.stopPropagation(); press(); });
          area.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); press(); } });
          areas.push([area, mine]);
        });
      }
    };

    // Readout
    const text = (tag, content, name) => { const e = document.createElement(tag); e.textContent = content; if (name) e.className = name; return e; };
    const nameOf = (axis, fallback) => axis.n || fallback;
    function say(panel, head, rows, x, y, box, clear) {
      out.replaceChildren();
      if (panel) out.append(text("p", panel, "aside"));       // the hairline shows which panel it is, a screen reader says it
      for (const h of [].concat(head)) if (h) out.append(text("p", h, "head"));
      if (rows.length) {
        const list = document.createElement("dl");
        for (const { c, n, v, now, note } of rows) {
          const swatch = document.createElement("i"), value = text("dd", v, now ? "now" : "");
          if (c) swatch.style.background = c;
          if (note) value.append(" ", text("small", `(${note})`));
          list.append(swatch, text("dt", n, now ? "now" : ""), value);
        }
        out.append(list);
      }
      // Beside the place, on the side with more room, and inside the figure. The stage zooms (--z), the text keeps its size.
      const w = host.clientWidth, h = host.clientHeight, k = w / vw, z = 1 / (+getComputedStyle(host).getPropertyValue("--z") || 1), px = (x - vx) * k, py = (y - vy) * k;
      const mine = out.offsetWidth * z, high = out.offsetHeight * z, gap = 14 * z;
      const at = host.getBoundingClientRect(), s = at.width / w;                            // the part of the figure in the window
      const x0 = Math.max(0, -at.left / s), x1 = Math.min(w, (innerWidth - at.left) / s), y0 = Math.max(0, -at.top / s), y1 = Math.min(h, (innerHeight - at.top) / s);
      const right = px + gap + mine <= x1 && (px < (x0 + x1) / 2 || px - gap - mine < x0);
      const left = right ? px + gap : px - gap - mine;
      const top = clear ? (clear(vx + (left - 6) / k, vx + (left + mine + 6) / k, high / k) - vy) * k : py + 12 + high <= y1 ? py + 12 : py - 12 - high - (box || 0) * k;
      out.style.transform = `translate(${Math.round(clamp(left, x0, Math.max(x0, x1 - mine)))}px,${Math.round(clamp(top, y0, Math.max(y0, y1 - high)))}px) scale(calc(1 / var(--z, 1)))`;
      out.classList.add("on");
    }
    function clear() {
      place = null; held = false;
      hair.setAttribute("hidden", ""); frame.setAttribute("hidden", ""); dots.replaceChildren();
      out.classList.remove("on");
    }
    const ring = (x, y, e, r = 4) => { make("circle", { class: "dot", cx: x, cy: y, r }, dots).style.stroke = colour(e); };
    const title = (p) => panels.length > 1 ? p.t : "";

    /* Shows what lies at a place of the drawing. exact: the place is a corner or mark that the keys chose. */
    function show(k, x, y, exact) {
      const p = panels[k], [x0, y0, x1, y1] = p.b;
      place = [k, x, y, exact];
      dots.replaceChildren();
      if (p.g) {
        const hit = p.rows.reduce((a, b) => gapTo(b.r.y, y) < gapTo(a.r.y, y) ? b : a), group = hit.g.r;
        if (gapTo(hit.r.y, y) > 14) return clear();     // nothing is known about what lies here
        const bar = hit.r.b.findIndex(([, , , a, b]) => x >= a - 1 && x <= b + 1), rows = [];
        // The row with several values, or the bars that stand together under one name.
        for (const r of group) r.b.forEach(([s, v, note, , , other], i) => { if (shown(s)) rows.push({ c: colour(svg.querySelector(`[data-s="${s}"]`)), n: other || figure.s[s][0], v, note, now: r === hit.r && (r.b.length === 1 ? group.length > 1 : i === bar) }); });
        if (group.length === 1 && hit.r.sum) rows.push({ n: "Total", v: hit.r.sum });
        const top = Math.min(...group.map((r) => r.y[0])) - 3, bottom = Math.max(...group.map((r) => r.y[1])) + 3, end = Math.max(...group.flatMap((r) => r.b.map((b) => b[4]))), start = Math.min(...group.flatMap((r) => r.b.map((b) => b[3])));
        hair.setAttribute("hidden", "");
        frame.removeAttribute("hidden");
        for (const [name, v] of Object.entries({ x: start - 3, y: top, width: end - start + 6, height: bottom - top })) frame.setAttribute(name, v);
        return say(title(p), hit.g.n, rows, clamp(x, x0, x1), bottom, bottom - top);
      }
      const lines = p.lines.filter((l) => shown(l.s)), marks = p.marks.filter((m) => shown(m.s));
      if (lines.length) {
        const at = exact ? x : read.snap(p, lines.map((l) => l.at), clamp(x, x0, x1)), rows = [];
        for (const l of lines) {
          const h = read.height(l.at, at);
          if (h === null || h < y0 - 8 || h > y1 + 8) continue;
          ring(at, h, l.e);
          if (p.y) rows.push({ h, c: colour(l.e), n: figure.s[l.s][0] || nameOf(p.y, "Value"), v: read.text(p.y, h, figure.s[l.s][1]) });
        }
        const lone = new Set(p.lines.map((l) => l.s));
        for (const m of nearest(marks.filter((m) => !lone.has(m.s)), at)) { ring(m.x, m.y, m.e, 5); if (p.y) rows.push({ h: m.y, c: colour(m.e), n: figure.s[m.s][0], v: read.text(p.y, m.y) }); }
        rows.sort((a, b) => a.h - b.h);
        hair.setAttribute("d", `M${at} ${y0}V${y1}`);
        hair.removeAttribute("hidden"); frame.setAttribute("hidden", "");
        const corner = exact || p.peaks || lines.every((l) => l.at.length <= 40);
        return say(title(p), [`${nameOf(p.x, "x")} ${read.text(p.x, at, p.x.u, corner ? .05 : .5)}`.replace(/^x (?=\d)/, "")], rows, at, 0, 0, (from, to, high) => {
          // At the top or at the bottom of the panel, where it covers less of the lines.
          const room = [y0 + 4, y1 - 4 - high].map((top) => {
            let hidden = 0;
            for (const l of lines) for (let i = 0; i <= 8; i++) { const v = read.height(l.at, from + (to - from) * i / 8); if (v !== null && v > top - 6 && v < top + high + 6) hidden++; }
            return hidden;
          });
          const low = room[1] < room[0] - (side === 1 ? 0 : 2) || side === 1 && room[1] <= room[0] + 2;
          side = low ? 1 : 0;
          return low ? y1 - 4 - high : y0 + 4;
        });
      }
      const m = exact ? marks.find((m) => m.x === x && m.y === y) : marks.reduce((a, b) => !a || Math.hypot(b.x - x, b.y - y) < Math.hypot(a.x - x, a.y - y) ? b : a, null);
      if (!m || !exact && Math.hypot(m.x - x, m.y - y) > 40) { clear(); return; }
      ring(m.x, m.y, m.e, 8);
      dots.lastChild.style.fill = "none";
      hair.setAttribute("d", (p.x ? `M${m.x} ${m.y + 9}V${y1}` : "") + (p.y ? `M${x0} ${m.y}H${m.x - 9}` : ""));
      hair.removeAttribute("hidden"); frame.setAttribute("hidden", "");
      const lane = p.l && p.l.reduce((a, b) => Math.abs(b[0] - m.y) < Math.abs(a[0] - m.y) ? b : a)[1];
      const facts = [];
      if (p.x && !p.x.steps) facts.push({ n: nameOf(p.x, "x"), v: read.text(p.x, m.x) });
      if (p.y) facts.push({ n: nameOf(p.y, "y"), v: read.text(p.y, m.y) });
      facts[0] && (facts[0].c = colour(m.e));
      say(title(p), [lane, p.x && p.x.steps && read.text(p.x, m.x), figure.s[m.s][0]], facts, m.x, m.y);
    }
    const gapTo = ([a, b], y) => y < a ? a - y : y > b ? y - b : 0;
    const nearest = (marks, x) => {                     // one mark per series that belongs to this place
      const found = new Map();
      for (const m of marks) if (Math.abs(m.x - x) <= 1.6 && (!found.has(m.s) || Math.abs(m.x - x) < Math.abs(found.get(m.s).x - x))) found.set(m.s, m);
      return found.values();
    };

    // Pointer: a mouse reads while it moves, a click holds the place. A finger reads where it taps and while it moves sideways.
    const spot = (e) => { const r = svg.getBoundingClientRect(); return [vx + (e.clientX - r.left) * vw / r.width, vy + (e.clientY - r.top) * vh / r.height]; };
    const panelAt = (x, y) => panels.findIndex(({ b, g }) => x >= (g ? vx : b[0] - 6) && x <= b[2] + 6 && y >= b[1] - 4 && y <= b[3] + 4);
    let queued = null;
    host.addEventListener("pointermove", (e) => {
      if (held && e.pointerType !== "touch") return;
      if (!queued) requestAnimationFrame(() => { const [x, y] = spot(queued), k = panelAt(x, y); queued = null; k < 0 ? (held || clear()) : show(k, x, y); });
      queued = e;
    });
    host.addEventListener("pointerleave", (e) => { if (!held && e.pointerType !== "touch") { queued = null; requestAnimationFrame(() => held || clear()); } });
    let down = [0, 0];
    host.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; });
    host.addEventListener("click", (e) => {
      e.stopPropagation();
      if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5 && e.detail) return;     // the end of a drag on the stage
      const [x, y] = spot(e), k = panelAt(x, y);
      if (k < 0) { if (small) small(); return; }
      if (held && e.pointerType !== "touch") { held = false; show(k, x, y); return; }
      show(k, x, y);
      held = !!place;
    });
    document.addEventListener("pointerdown", (e) => { if (held && !e.composedPath().includes(host)) clear(); });

    // Keys: left and right along the data, up and down to the next panel or row.
    function stops(p) {
      if (p.g) return p.rows.map(({ r }) => [(r.b[0][3] + r.b[0][4]) / 2, (r.y[0] + r.y[1]) / 2]);
      const lines = p.lines.filter((l) => shown(l.s));
      if (!lines.length) return p.marks.filter((m) => shown(m.s)).map((m) => [m.x, m.y]);
      const middle = (p.b[1] + p.b[3]) / 2;
      if (lines.every((l) => l.at.length <= 40)) return [...new Set(lines.flatMap((l) => l.at.map(([x]) => x)))].sort((a, b) => a - b).map((x) => [x, middle]);
      const from = Math.min(...lines.map((l) => l.at[0][0])), to = Math.max(...lines.map((l) => l.at.at(-1)[0])), many = Math.round((to - from) / 2);
      return Array.from({ length: many + 1 }, (_, i) => [from + (to - from) * i / many, middle]);
    }
    host.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && place && small) { e.stopPropagation(); e.preventDefault(); return clear(); }
      if (e.key === "Enter" && small) { e.preventDefault(); return small(); }
      const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (!step || e.ctrlKey || e.altKey || e.metaKey) return;
      e.preventDefault(); e.stopPropagation();
      const upright = e.key === "ArrowDown" || e.key === "ArrowUp";
      let k = place ? place[0] : 0;
      let list = stops(panels[k]), at = place ? closest(list, place) : -1;
      if (!place) at = 0;
      else if (upright && !panels[k].g || panels[k].g && !upright) {
        k = (k + step + panels.length) % panels.length;
        const share = list.length > 1 ? at / (list.length - 1) : 0;
        list = stops(panels[k]);
        at = Math.round(share * (list.length - 1));
      } else at = clamp(at + step * (e.shiftKey ? 10 : 1), 0, list.length - 1);
      if (!list.length) return;
      held = true;
      show(k, ...list[at], !panels[k].peaks && !panels[k].g);
    });
    const closest = (list, [, x, y]) => list.reduce((best, s, i) => Math.hypot(s[0] - x, (s[1] - y)) < Math.hypot(list[best][0] - x, (list[best][1] - y)) ? i : best, 0);
    host.addEventListener("blur", () => { if (!shadow.activeElement) clear(); });
    host.legend = legend;
    return host;
  }

  // The drawing of a figure, once.
  const load = (span) => new Promise((ok, no) => {
    const name = span.dataset.figure, ready = () => window.FIGURES && window.FIGURES[name];
    if (ready()) return ok(ready());
    const s = document.createElement("script");
    s.src = span.dataset.live;
    s.onload = () => ready() ? ok(ready()) : no();
    s.onerror = no;
    document.head.append(s);
  });
  function live(span) {
    return load(span).then((figure) => {
      const label = span.querySelector("img").alt;
      const picture = () => [...span.querySelectorAll("img")].find((i) => getComputedStyle(i).display !== "none");
      const host = build(figure, label, () => {
        if (!window.enlarge) return picture().click();
        const big = build(figure, label), [, , w, h] = figure.v;
        big.style.cssText = `position:relative;height:auto;aspect-ratio:${w}/${h};width:min(100%,1700px,(100dvh - 100px)*${(w / h).toFixed(4)});cursor:inherit`;
        window.enlarge(big, label, host);
        big.legend();
      });
      span.append(host);
      host.legend();
      requestAnimationFrame(() => span.classList.add("is-live"));
    }, () => { /* the picture stays */ });
  }
  // Figures in sight come alive one by one while the page rests, so that scrolling stays smooth.
  const near = new Set(), idle = window.requestIdleCallback || ((f) => setTimeout(f, 30));
  let timer = 0, busy = false;
  const next = () => {
    const [span] = near;
    if (!span) { busy = false; return; }
    near.delete(span); watch.unobserve(span);
    live(span).then(() => { busy = false; rest(); });
  };
  const rest = () => { clearTimeout(timer); timer = setTimeout(() => { if (!busy && near.size) { busy = true; idle(next); } }, 140); };
  const watch = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) isIntersecting ? near.add(target) : near.delete(target);
    rest();
  }, { rootMargin: "100px 0px" });
  addEventListener("scroll", rest, { passive: true });
  for (const span of document.querySelectorAll(".fig[data-live]")) watch.observe(span);
})();
