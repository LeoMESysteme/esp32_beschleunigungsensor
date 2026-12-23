/* Interactive figures in the docs pages. config.WIDGETS names the figure they take the place of; the picture stays for print,
   for browsers without scripts and in the Markdown view. Each widget is a file in theme/widgets:

     Widget("name", (host, kit) => { ... })      host: empty element, its height is kept free from the start
     globalThis.WidgetModel = model              the numbers without a page, for widget-tests/<name>.mjs

   kit builds what widgets share: controls, readouts and a plot that reads values under the pointer or with the arrow keys. */
(() => {
  "use strict";
  const SVG = "http://www.w3.org/2000/svg", clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  let count = 0;

  /* A widget that cannot go on gives its place back to the picture. guard() runs what a control or a resize sets off. */
  const fail = (box, e) => {
    if (!box || box.classList.contains("failed")) return;
    box.querySelector(".widget-live")?.remove();
    box.classList.remove("on"); box.classList.add("failed");
    console.error(`widget ${box.dataset.widget}`, e);
  };
  const guard = (node, action) => { try { action(); } catch (e) { fail(node.closest("[data-widget]"), e); } };

  /* Element with attributes and children; functions become listeners. svg() does the same for drawings. */
  const fill = (node, attributes, children) => {
    for (const [k, v] of Object.entries(attributes || {})) {
      if (typeof v === "function") node.addEventListener(k, v);
      else if (v === true) node.setAttribute(k, "");
      else if (v !== false && v !== null && v !== undefined) node.setAttribute(k, v);
    }
    node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
    return node;
  };
  const el = (tag, attributes, ...children) => fill(document.createElement(tag), attributes, children);
  const svg = (tag, attributes, ...children) => fill(document.createElementNS(SVG, tag), attributes, children);

  const number = (v, digits = 0) => (Math.abs(v) < .5 * 10 ** -digits ? 0 : v).toLocaleString("en", { minimumFractionDigits: digits, maximumFractionDigits: digits }).replace("-", "−");

  /* Slider: {label, min, max, step, value, format(value), input(value)}. Returns the element; .value reads and sets. */
  function slider({ label, min, max, step = 1, value, format = String, input }) {
    const id = `w${++count}`, out = el("output", { for: id, "aria-live": "off" }), field = el("input", { type: "range", id, min, max, step, value, autocomplete: "off" });
    const show = () => { out.textContent = format(+field.value); field.setAttribute("aria-valuetext", out.textContent); };
    field.addEventListener("input", () => guard(field, () => { show(); input(+field.value); }));
    show();
    const box = el("div", { class: "slide" }, el("label", { for: id }, label), out, field);
    Object.defineProperty(box, "value", { get: () => +field.value, set: (v) => { field.value = v; show(); } });
    return box;
  }

  /* One of a few: {label, options: [[value, text], ...], value, input(value)}. */
  function choice({ label, options, value, input }) {
    const buttons = options.map(([v, text]) => el("button", { type: "button", "aria-pressed": String(v === value), click: () => guard(box, () => { box.value = v; input(v); }) }, text));
    const box = el("fieldset", { class: "pick" }, el("legend", {}, label), el("div", { class: "seg" }, buttons));
    Object.defineProperty(box, "value", { get: () => value, set: (v) => { value = v; buttons.forEach((b, i) => b.setAttribute("aria-pressed", String(options[i][0] === v))); } });
    return box;
  }

  /* On or off: {label, value, input(checked)}. */
  function toggle({ label, value = false, input }) {
    const field = el("input", { type: "checkbox", checked: value, autocomplete: "off", change: () => guard(field, () => input(field.checked)) });
    const box = el("label", { class: "tick" }, field, el("span", {}, label));
    Object.defineProperty(box, "value", { get: () => field.checked, set: (v) => { field.checked = v; } });
    return box;
  }

  /* Results: rows of [name, value, note, tone]; set() renews them. Screen readers hear what changed once it rests, and nothing
     when the figure appears. */
  function facts() {
    const box = el("dl", { class: "facts" }), voice = el("p", { class: "sr", "aria-live": "polite" });
    let timer = 0, told = null;
    const set = (rows) => {
      const now = rows.map(([n, v]) => `${n}: ${v}`);
      told ??= now;
      box.replaceChildren(...rows.map(([name, value, note, tone]) => el("div", { class: tone || null }, el("dt", {}, name), el("dd", {}, value, note ? el("small", {}, note) : null))));
      clearTimeout(timer);
      timer = setTimeout(() => { const news = now.filter((t) => !told.includes(t)); told = now; if (news.length) voice.textContent = news.join(", "); }, 700);
    };
    return { element: el("div", {}, box, voice), set };
  }

  function ticks({ min, max, log }, room) {
    if (log) {
      const all = [];
      for (let e = Math.floor(Math.log10(min)); e <= Math.ceil(Math.log10(max)); e++) for (const m of [1, 2, 5]) all.push(+(m * 10 ** e).toPrecision(1));
      const inside = all.filter((v) => v >= min * .999 && v <= max * 1.001);
      return inside.length <= room ? inside : inside.filter((v) => /^10*$/.test(String(v).replace(/^0\.0*/, "")));
    }
    const raw = (max - min) / Math.max(1, room), base = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].find((m) => m * base >= raw * .999) * base, out = [];
    for (let k = Math.ceil(min / step - 1e-9); k * step <= max + step * 1e-9; k++) out.push(+(k * step).toPrecision(12));
    return out;
  }

  /* Plot. options() is asked at every draw():
       { x, y: {min, max, log, label, unit, digits, format(v), ticks}, series: [{name, colour, points: [[x, y], ...], dash, area, step}],
         under(g, X, Y, box), over(g, X, Y, box) }
     colour is a token such as "blue"; under and over add own drawing in pixels below and above the lines.
     A y value of null breaks a line. */
  function plot({ label, height = 260, options }) {
    const drawing = svg("svg", { "aria-hidden": "true" }), read = el("div", { class: "read", hidden: true, "aria-hidden": "true" }), voice = el("p", { class: "sr", "aria-live": "polite" });
    const host = el("div", { class: "plot", tabindex: "0", role: "group", "aria-roledescription": "chart", "aria-label": `${label}. Arrow keys read the values.`, style: `height:${height}px` }, drawing, read, voice);
    let now = null, at = null, size = "";
    const show = (axis, v) => axis.format ? axis.format(v) : `${number(v, axis.digits ?? 0)}${axis.unit ? " " + axis.unit : ""}`;
    function draw() {
      const w = host.clientWidth, h = host.clientHeight;
      if (!w) return;
      size = `${w} ${h}`;
      const o = options(), narrow = w < 480, box = { l: 54, r: 14, t: 12, b: 44 };
      const scale = (axis, from, to) => { const f = axis.log ? Math.log : Number, a = f(axis.min), b = f(axis.max); return (v) => from + (f(axis.log ? Math.max(v, axis.min / 1e3) : v) - a) / (b - a) * (to - from); };
      const X = scale(o.x, box.l, w - box.r), Y = scale(o.y, h - box.b, box.t), clip = `c${++count}`;
      const grid = svg("g", { class: "grid" }), under = svg("g"), lines = svg("g", { "clip-path": `url(#${clip})` }), over = svg("g"), hair = svg("g", { class: "hair" });
      for (const v of o.x.ticks || ticks(o.x, narrow ? 4 : 8)) grid.append(svg("path", { d: `M${X(v)} ${box.t}V${h - box.b}` }), svg("text", { x: X(v), y: h - box.b + 17, "text-anchor": "middle" }, (o.x.tick || o.x.format || ((q) => number(q, o.x.digits ?? (q % 1 ? 1 : 0))))(v)));
      for (const v of o.y.ticks || ticks(o.y, 5)) grid.append(svg("path", { d: `M${box.l} ${Y(v)}H${w - box.r}` }), svg("text", { x: box.l - 7, y: Y(v) + 4, "text-anchor": "end" }, (o.y.tick || ((q) => number(q, o.y.log || q % 1 ? Math.max(o.y.digits ?? 0, q % 1 ? 1 : 0) : 0)))(v)));
      grid.append(svg("path", { class: "base", d: `M${box.l} ${h - box.b}H${w - box.r}` }),
        svg("text", { class: "name", x: (box.l + w - box.r) / 2, y: h - 6, "text-anchor": "middle" }, o.x.label || ""),
        svg("text", { class: "name", transform: `translate(13 ${(box.t + h - box.b) / 2}) rotate(-90)`, "text-anchor": "middle" }, o.y.label || ""));
      for (const s of o.series) {
        let d = "", pen = false, start = 0, last = null;
        for (const [x, y] of s.points) {
          if (y === null || y === undefined || Number.isNaN(y)) { pen = false; continue; }
          const px = X(x), py = clamp(Y(y), -1e4, 1e4);
          if (!pen) { d += `M${px.toFixed(1)} ${py.toFixed(1)}`; start = px; } else d += (s.step ? `H${px.toFixed(1)}V` : `L${px.toFixed(1)} `) + py.toFixed(1);
          pen = true; last = px;
        }
        if (s.area && d) lines.append(svg("path", { d: `${d}V${Y(o.y.log ? o.y.min : Math.max(o.y.min, 0))}H${start.toFixed(1)}Z`, fill: `var(--${s.colour})`, "fill-opacity": .16 }));
        if (last !== null) lines.append(svg("path", { d, class: "line", stroke: `var(--${s.colour})`, "stroke-dasharray": s.dash ? "6 5" : null }));
      }
      const inner = { left: box.l, right: w - box.r, top: box.t, bottom: h - box.b, width: w, height: h };
      if (o.under) o.under(under, X, Y, inner);
      if (o.over) o.over(over, X, Y, inner);
      drawing.setAttribute("viewBox", `0 0 ${w} ${h}`);
      drawing.replaceChildren(svg("clipPath", { id: clip }, svg("rect", { x: box.l, y: box.t - 2, width: w - box.l - box.r, height: h - box.t - box.b + 4 })), under, grid, lines, over, hair);
      now = { o, X, Y, inner, hair };
      if (at !== null) point(at);
    }
    /* y of a series at x: on the line between its points, or the last step before. */
    function height_(s, x, log) {
      const p = s.points;
      let i = p.findIndex((q) => q[0] >= x);
      if (i < 0 || i === 0 && p[0][0] > x) return null;
      if (p[i][0] === x || i === 0) return p[i][1];
      const [a, b] = [p[i - 1], p[i]];
      if (a[1] === null || b[1] === null) return null;
      if (s.step) return a[1];
      const f = log.x ? Math.log : Number, t = (f(x) - f(a[0])) / (f(b[0]) - f(a[0]));
      return log.y && a[1] > 0 && b[1] > 0 ? a[1] * (b[1] / a[1]) ** t : a[1] + t * (b[1] - a[1]);
    }
    function point(x) {
      const { o, X, Y, inner, hair } = now;
      at = clamp(x, o.x.min, o.x.max);
      const rows = o.series.filter((s) => s.name).map((s) => [s, height_(s, at, { x: o.x.log, y: o.y.log })]).filter((r) => r[1] !== null && r[1] !== undefined);
      hair.replaceChildren(svg("path", { d: `M${X(at)} ${inner.top}V${inner.bottom}` }), ...rows.map(([s, v]) => svg("circle", { cx: X(at), cy: Y(v), r: 4.5, stroke: `var(--${s.colour})` })));
      read.replaceChildren(el("b", {}, show(o.x, at)), ...rows.map(([s, v]) => el("span", {}, el("i", { style: `background:var(--${s.colour})` }), `${s.name} `, el("em", {}, show(o.y, v)))));
      read.hidden = false;
      const right = X(at) + 14 + read.offsetWidth > inner.width;
      read.style.left = `${clamp(right ? X(at) - 14 - read.offsetWidth : X(at) + 14, 0, Math.max(0, inner.width - read.offsetWidth))}px`;
      read.style.top = `${inner.top + 2}px`;
    }
    const clear = () => { at = null; read.hidden = true; voice.textContent = ""; if (now) now.hair.replaceChildren(); };
    const back = (e) => {
      const { o, inner } = now, q = (e.clientX - host.getBoundingClientRect().left - inner.left) / (inner.right - inner.left);
      return o.x.log ? o.x.min * (o.x.max / o.x.min) ** q : o.x.min + q * (o.x.max - o.x.min);
    };
    host.addEventListener("pointermove", (e) => now && guard(host, () => point(back(e))));
    host.addEventListener("pointerdown", (e) => now && guard(host, () => point(back(e))));
    host.addEventListener("pointerleave", (e) => { if (e.pointerType !== "touch") clear(); });      // after a finger the values stay until the next tap elsewhere
    document.addEventListener("pointerdown", (e) => { if (at !== null && !host.contains(e.target)) clear(); });
    host.addEventListener("blur", clear);
    host.addEventListener("keydown", (e) => {
      const step = { ArrowRight: 1, ArrowLeft: -1, PageUp: 10, PageDown: -10, Home: -1e3, End: 1e3 }[e.key];
      if (e.key === "Escape") return clear();
      if (!step || !now || e.ctrlKey || e.altKey || e.metaKey) return;
      e.preventDefault();
      const { x } = now.o, n = (e.shiftKey ? 10 : 1) / 100;
      guard(host, () => {
        point(Math.abs(step) === 1e3 ? (step > 0 ? x.max : x.min) : at === null ? x.min : x.log ? at * (x.max / x.min) ** (step * n) : at + step * n * (x.max - x.min));
        voice.textContent = [...read.children].map((c) => c.textContent).join(", ");
      });
    });
    new ResizeObserver(() => { if (size !== `${host.clientWidth} ${host.clientHeight}`) guard(host, draw); }).observe(host);
    return { element: host, draw };
  }

  /* Legend for drawings and plots: [[token, text, "line" | "dash" | "box"], ...] */
  const legend = (items) => el("ul", { class: "legend" }, items.map(([colour, text, kind = "line"]) => el("li", {}, el("i", { class: kind, style: `--c:var(--${colour})` }), text)));
  /* The usual arrangement: controls beside or above the picture, results below. */
  const layout = (host, { title, note, controls = [], picture = [], results = [] }) => host.append(
    el("p", { class: "widget-title" }, title), el("div", { class: "widget-body" }, el("div", { class: "widget-controls" }, controls), el("div", { class: "widget-picture" }, picture, results)),
    note ? el("p", { class: "widget-note" }, note) : "");

  const kit = { el, svg, number, slider, choice, toggle, facts, plot, legend, layout, clamp, calm: () => matchMedia("(prefers-reduced-motion: reduce)").matches };
  const known = new Map();
  window.Widget = (name, mount) => known.set(name, mount);

  const start = (box) => {
    const { widget, src } = box.dataset, alt = box.querySelector("img")?.alt;
    const body = el("div", { class: "widget-live", role: "group", "aria-label": "Interactive figure" }, alt ? el("p", { class: "sr" }, alt) : null);      // what the hidden picture says
    const failed = (e) => fail(box, e), name = () => { const title = body.querySelector(".widget-title"); if (title) { title.id = `w${++count}`; body.removeAttribute("aria-label"); body.setAttribute("aria-labelledby", title.id); } };
    const mount = () => { try { box.append(body); known.get(widget)(body, kit); name(); box.classList.add("on"); } catch (e) { failed(e); } };
    if (known.has(widget)) return mount();
    const script = el("script", { src, load: mount, error: failed });
    document.head.append(script);
  };
  const watch = new IntersectionObserver((entries) => { for (const e of entries) if (e.isIntersecting) { watch.unobserve(e.target); start(e.target); } }, { rootMargin: "700px 0px" });
  for (const box of document.querySelectorAll("[data-widget]")) watch.observe(box);
})();
