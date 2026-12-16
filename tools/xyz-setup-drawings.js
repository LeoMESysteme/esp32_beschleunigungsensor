// Drawings of the setup page: one per station, as SVG text for a width in pixels.
// They show the wanted values, so they follow a change before the node knows it. What the node does
// not report is drawn as a sketch and says so.

const G = 9.80665; // m/s² per g
const AXES = ["X", "Y", "Z"];
const num = (v, digits = 2) => Number(v.toFixed(digits)).toLocaleString("en-US");
const num1 = (v) => Math.round(v * 10) / 10;
const text = (x, y, value, cls = "", anchor = "start") => `<text x="${num1(x)}" y="${num1(y)}" class="${cls}" text-anchor="${anchor}">${esc(value)}</text>`;
const line = (x1, y1, x2, y2, cls) => `<line x1="${num1(x1)}" y1="${num1(y1)}" x2="${num1(x2)}" y2="${num1(y2)}" class="${cls}"/>`;
const rect = (x, y, w, h, cls) => `<rect x="${num1(x)}" y="${num1(y)}" width="${num1(Math.max(0, w))}" height="${num1(Math.max(0, h))}" class="${cls}"/>`;
const dot = (x, y, r, cls) => `<circle cx="${num1(x)}" cy="${num1(y)}" r="${r}" class="${cls}"/>`;
const path = (points, cls) => `<polyline points="${points.map(([x, y]) => `${num1(x)},${num1(y)}`).join(" ")}" class="${cls}"/>`;
const svg = (w, h, label, body) => `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">${body}</svg>`;
const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
// Place of a value on a logarithmic scale, 0 to 1.
const logAt = (v, low, high) => clamp(Math.log(Math.max(v, low) / low) / Math.log(high / low), 0, 1);
// A measure: a line with end ticks and its text above.
const span = (x1, x2, y, value, cls = "", at = (x1 + x2) / 2, anchor = "middle") => line(x1, y, x2, y, `rule ${cls}`) + line(x1, y - 4, x1, y + 4, `rule ${cls}`) + line(x2, y - 4, x2, y + 4, `rule ${cls}`)
  + text(at, y - 7, value, `v ${cls}`, anchor);
// Keeps labels at least `gap` apart: [y, ...] in ascending order.
function apart(ys, gap, bottom) {
  const out = [...ys];
  for (let i = 1; i < out.length; i++) out[i] = Math.max(out[i], out[i - 1] + gap);
  for (let i = out.length - 1, low = bottom; i >= 0; i--, low -= gap) out[i] = Math.min(out[i], low);
  return out;
}

export function esc(value) {
  return String(value).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

/* scene: { want(key), at(key), now(key), shown(key), planned(key), status }
   want: the value to draw. at: the same number while it glides there. now: the value in the node. */
const DRAWINGS = {
  /* The range in use, the wanted one, and the deviations of the last window on one scale. */
  "Measurement"(w, { want, at, now, planned, status }) {
    const range = want("range_g"), used = now("range_g");
    if (range == null) return "";
    const full = Math.max(used, at("range_g")), x0 = 22, x1 = w - 52, mid = (x0 + x1) / 2, x = (g) => mid + (g / full) * (x1 - x0) / 2;
    const top = 74, bottom = top + 70;
    let s = "";
    for (let i = -4; i <= 4; i++) {
      const g = (i / 4) * full;
      s += line(x(g), top, x(g), bottom, i ? "grid" : "zero");
      if (i % 2 === 0 && (w > 330 || i % 4 === 0)) s += text(x(g), bottom + 15, g ? `${g > 0 ? "+" : "−"}${num(Math.abs(g), 1)} g` : "0", "tick", "middle");
    }
    const same = used === range;
    s += span(x(-used), x(used), 26, `${status.acquisition.samples ? "In use" : "Set"} ±${num(used)} g`);
    if (!same) s += span(x(-at("range_g")), x(at("range_g")), 56, `±${num(range)} g ${planned("range_g") ? "planned" : "from the next capture"}`, planned("range_g") ? "plan" : "warn");
    const peaks = status.window?.peak, limit = at("range_g");
    AXES.forEach((name, i) => {
      const y = top + 13 + i * 22, g = peaks?.[i] == null ? null : peaks[i] / G;
      s += text(4, y + 4, name, "v");
      if (g == null) return;
      const reach = Math.min(g, limit);
      s += rect(x(-reach), y - 4, Math.max(2, x(reach) - x(-reach)), 8, `axis-${name.toLowerCase()}`);
      if (g > limit) s += line(x(limit), y - 8, x(limit), y + 8, "trigger") + line(x(-limit), y - 8, x(-limit), y + 8, "trigger");
      s += text(x1 + 8, y + 4, `${num(g)} g`, g > limit ? "v bad" : "v");
    });
    if (!peaks) s += text(mid, top + 39, "No window measured yet", "halo", "middle");

    // Spectra on a time line: one block for each averaged spectrum.
    const interval = want("spectrum.interval_s"), y = bottom + 34;
    if (interval == null) return svg(w, bottom + 22, `Measuring range ±${num(range)} g`, s);
    const step = at("spectrum.interval_s"), scale = [10, 60, 600, 3600, 21600].find((t) => t >= interval * 3) ?? 21600, px = (x1 - 4) / scale;
    s += text(4, y + 12, interval ? `One spectrum every ${duration(interval)}` : "No spectra", "v");
    if (interval) for (let t = 0, i = 0; t < scale - 1e-6 && i < 24; t += Math.max(step, scale / 24), i++) s += spectrum(4 + t * px, y + 22, Math.min(step, scale - t) * px - 2, 24, i);
    if (interval) s += line(4, y + 46, x1, y + 46, "zero") + text(x1 + 8, y + 46, duration(scale), "tick");
    return svg(w, y + 54, `Measuring range ±${num(range)} g, ${interval ? `one spectrum every ${duration(interval)}` : "no spectra"}`, s);
  },

  /* A level that drifts slowly. The band is learned first, then kept or moved along. */
  "Learning"(w, { want, at, shown, status }) {
    const { learning, acquisition } = status, learn = want("monitor.learn_s");
    if (learn == null) return "";
    const fixed = want("monitor.mode") === "fixed", x0 = 4, x1 = w - 4, width = x1 - x0, top = 38, bottom = 150;
    const split = x0 + width * (0.16 + 0.4 * logAt(at("monitor.learn_s"), 30, 604800)), memory = width * (0.1 + 0.42 * logAt(at("monitor.horizon_s") ?? 3600, 60, 86400));
    // The level climbs after a third of the time. Fixed noise, so the sketch stays calm.
    const level = (x) => { const t = clamp(((x - x0) / width - 0.34) / 0.6, 0, 1); return 118 - 46 * t * t * (3 - 2 * t); };
    const noise = [3, -7, 5, -2, 8, -5, 1, -8, 6, 2, -4, 7, -6, 4, -1, -7, 8, -3];
    const band = (x) => {
      const from = Math.max(x0, x - memory), to = fixed ? split : x;
      if (fixed) return level((x0 + split) / 2);
      return [0, 0.25, 0.5, 0.75, 1].reduce((sum, t) => sum + level(from + (to - from) * t), 0) / 5;
    };
    let s = rect(x0, top, split - x0, bottom - top, "wash");
    const edge = [], steps = 24;
    for (let i = 0; i <= steps; i++) { const x = split + (x1 - split) * (i / steps); edge.push([x, band(x)]); }
    s += `<polygon points="${[...edge.map(([x, y]) => [x, y - 14]), ...[...edge].reverse().map(([x, y]) => [x, y + 14])].map(([x, y]) => `${num1(x)},${num1(y)}`).join(" ")}" class="band"/>`;
    s += path(edge.map(([x, y]) => [x, y - 14]), "normal") + path(edge.map(([x, y]) => [x, y + 14]), "normal");
    const count = Math.max(16, Math.round(width / 11)), points = Array.from({ length: count }, (_, i) => { const x = x0 + 5 + (i / (count - 1)) * (width - 10); return [x, level(x) + noise[i % noise.length]]; });
    s += path(points, "trace");
    for (const [x, y] of points) { const out = x > split && y < band(x) - 22; s += dot(x, y, out ? 3 : 1.8, out ? "hit" : "pt"); }
    s += line(x0, bottom, x1, bottom, "zero") + line(split, top, split, bottom, "now");
    const learns = `Learns ${shown("monitor.learn_s")}`, short = split - x0 < learns.length * 7;
    s += span(x0, split, 24, learns, "", short ? x0 : undefined, short ? "start" : "middle") + (w - split > 130 ? text(x1, 17, "then watches", "", "end") : "");
    if (fixed) s += text(x1, bottom + 18, "The learned range stays", "v", "end");
    else {
      const from = Math.max(x0, x1 - memory);
      s += line(from, bottom + 12, x1, bottom + 12, "rule") + line(from, bottom + 8, from, bottom + 16, "rule") + line(x1, bottom + 8, x1, bottom + 16, "rule")
        + text(x1, bottom + 30, `Follows the last ${shown("monitor.horizon_s")}`, "v", "end");
    }
    if (acquisition.state === "recording" && learning.phase === "learning") {
      const x = x0 + (split - x0) * learned(learning);
      s += line(x, top, x, bottom + 5, "now") + dot(x, bottom + 5, 4, "dot") + text(clamp(x, 12, w), bottom + 22, "Now", "v", x < 24 ? "start" : "middle");
    }
    return svg(w, bottom + 36, `Learns ${shown("monitor.learn_s")}, then ${fixed ? "keeps the learned range" : `follows the last ${shown("monitor.horizon_s")}`}. Sketch, not to scale`, s);
  },

  /* One channel. The band is not part of the reply, so the curve is a sketch with fixed points. A
     larger margin visibly misses the smaller knocks. Below: the lowest triggers on real values. */
  "Trigger"(w, scene) {
    const { want, at, now, planned, status } = scene;
    if (want("monitor.k") == null || want("monitor.quantile") == null) return "";
    const off = want("monitor.enabled") === false, drop = want("monitor.drop") === true;
    const x0 = 4, x1 = w - 86, mid = 106, top = 6, bottom = 182;
    const half = (q) => 13 + 9 * clamp(-Math.log10(1 - q) - 1, 0, 2), reach = (k) => 6 + 15 * Math.log2(1 + k);
    const k = at("monitor.k"), h = half(at("monitor.quantile"));
    const y = { trigger: mid - h - reach(k), end: mid - h - reach(k / 2), high: mid - h, low: mid + h, dropEnd: mid + h + reach(k / 2) * 0.62, dropOn: mid + h + reach(k) * 0.62 };
    let s = "";
    for (let i = 0; i <= 8; i++) s += line(x0 + (x1 - x0) * i / 8, top, x0 + (x1 - x0) * i / 8, bottom, "grid");
    s += rect(x0, y.high, x1 - x0, y.low - y.high, "wash") + line(x0, y.high, x1, y.high, "normal") + line(x0, y.low, x1, y.low, "normal");
    const before = mid - half(now("monitor.quantile")) - reach(now("monitor.k"));
    if ((planned("monitor.k") || planned("monitor.quantile")) && Math.abs(before - y.trigger) > 3) s += line(x0, before, x1, before, "was") + text(x0 + 4, before + (before > y.trigger ? 12 : -4), "now", "tick halo plan");
    s += `<g${off ? ' opacity="0.3"' : ""}>${line(x0, y.trigger, x1, y.trigger, "trigger")}${line(x0, y.end, x1, y.end, "end")}`
      + `${drop ? line(x0, y.dropOn, x1, y.dropOn, "trigger") + line(x0, y.dropEnd, x1, y.dropEnd, "end") : ""}</g>`;
    const curve = [-4, 8, -9, 3, 12, -6, -13, 5, 56, 10, -8, 15, -3, 7, 88, 72, 30, -5, 9, -14, 4, -62, -55, -10, 6, 11, -7, 2];
    const points = curve.map((v, i) => [x0 + 8 + (i / (curve.length - 1)) * (x1 - x0 - 16), mid - v]);
    s += path(points, "trace");
    let hits = 0;
    for (const [x, v] of points) { const hit = !off && (v < y.trigger || (drop && v > y.dropOn)); hits += hit; s += dot(x, v, hit ? 3.6 : 1.8, hit ? "hit" : "pt"); }
    const labels = [[y.trigger, "Trigger", "bad"], [y.end, "Event ends", "warn"], [y.high, "Normal high", ""], [y.low, "Normal low", ""]];
    if (drop) labels.push([y.dropEnd, "Drop ends", "warn"], [y.dropOn, "Drop trigger", "bad"]);
    apart(labels.map(([v]) => v), 14, bottom).forEach((v, i) => { s += text(x1 + 7, v + 4, labels[i][1], `v ${labels[i][2]}`); });
    if (off) s += text((x0 + x1) / 2, top + 14, "Triggers are off", "v halo", "middle");
    return svg(w, 270, `Trigger ${num(want("monitor.k"))} spreads above the normal range, ${off ? "switched off" : `${hits} of ${curve.length} sketched windows trigger`}. Sketch, not to scale`, s + floors(w, 198, scene));
  },

  /* The shortest and the longest raw data of one event on the same time scale. */
  "Event recording"(w, { want, at }) {
    const pre = want("monitor.pre_s"), post = want("monitor.post_s"), max = want("monitor.max_s");
    if ([pre, post, max].some((v) => v == null)) return "";
    const before = at("monitor.pre_s"), longest = at("monitor.max_s"), quiet = Math.min(at("monitor.post_s"), longest);
    const x0 = 4, x1 = w - 4, total = before + longest, x = (t) => x0 + ((t + before) / total) * (x1 - x0), zero = x(0);
    const part = (t0, t1, y, cls) => rect(x(t0), y, x(t1) - x(t0), 28, cls);
    // The text stands behind the bar, or on it where the bar fills the line.
    const named = (t1, y, value) => text((x(t1) + value.length * 6.6 + 10 < x1 ? x(t1) : zero) + 8, y + 18, value, "v");
    let s = part(-before, 0, 28, "wash") + part(0, quiet, 28, "late") + named(quiet, 28, `One knock: ${duration(pre + Math.min(post, max))}`);
    s += part(-before, 0, 66, "wash") + part(0, longest, 66, "event") + named(longest, 66, `Longest: ${duration(pre + max)}`);
    s += line(zero, 22, zero, 100, "now") + text(zero, 14, "Trigger", "v", zero < 40 ? "start" : zero > w - 40 ? "end" : "middle");
    const ticks = [[zero, "0"], [x1, `+${duration(max)}`]];
    if (zero - x0 > 36) ticks.unshift([x0, `−${duration(pre)}`]);
    for (const [px, value] of ticks) s += text(px, 115, value, "tick", px < x0 + 10 ? "start" : px > x1 - 10 ? "end" : "middle");
    [["wash", `Before the trigger, ${duration(pre)}`], ["late", `Quiet time, ${duration(post)}`], ["event", `Event, up to ${duration(max)}`]].forEach(([cls, value], i) => {
      s += rect(x0, 132 + i * 20, 12, 12, cls) + text(x0 + 18, 142 + i * 20, value);
    });
    return svg(w, 190, `Raw data of an event: ${duration(pre)} before the trigger, at most ${duration(max)} after it`, s);
  },

  /* The node above, its two ways out below. The second one carries the measurement. */
  "Connection"(w, { want, shown }) {
    const tcp = want("data.output") === "tcp", mode = want("data.mode"), x = 30, bw = w - x - 1;
    const box = (y, h, name, detail) => rect(x, y, bw, h, "field") + text(x + 11, y + 19, name, "v") + text(x + 11, y + 35, detail);
    const way = (y) => line(14, 34, 14, y, "rule") + arrow(14, y, x, y);
    let s = rect(1, 4, w - 2, 30, "field") + text(12, 24, "Node", "v") + box(54, 46, "This page", "USB shell port (MI_02)") + way(77);
    s += box(120, 108, tcp ? "Receiver in the network" : "Receiver on this computer", tcp ? "Wi-Fi, TCP" : "USB data port (MI_00)") + way(146);
    const gx = x + 11, gw = bw - 22, gy = 186;
    if (mode === "raw") {
      s += path(Array.from({ length: 90 }, (_, i) => [gx + (i / 89) * gw, gy + 13 * Math.sin(i * 1.9) * (0.45 + 0.55 * Math.abs(Math.sin(i * 0.37)))]), "signal");
    } else if (mode === "monitor") {
      const count = Math.max(6, Math.floor(gw / 14));
      for (let i = 0; i < count; i++) if (i < count - 4 || i > count - 2) s += dot(gx + 3 + i * (gw - 6) / (count - 1), gy + [4, -2, 5, 0, 3, -3][i % 6], 2.4, "dot");
      const from = gx + 3 + (count - 4) * (gw - 6) / (count - 1) - 4, to = gx + 3 + (count - 2) * (gw - 6) / (count - 1) + 4;
      s += path(Array.from({ length: 34 }, (_, i) => [from + (i / 33) * (to - from), gy + 14 * Math.sin(i * 2) * Math.exp(-i / 14)]), "signal hot");
    } else {
      for (let i = 0; i * 12 < gw; i++) s += rect(gx + i * 12, gy - 4, 8, 2, "dot") + rect(gx + i * 12, gy + 2, 6, 2, "dot");
    }
    const detail = { raw: "every sample", monitor: "1 s values, raw events", gsvmulti: "10 text lines per second" }[mode];
    s += text(gx, 220, detail ?? shown("data.mode"), "v");
    return svg(w, 230, `The measurement leaves the node over ${shown("data.output")} as ${detail ?? shown("data.mode")}`, s);
  },
};

// A small spectrum. Longer averaging gives a smoother one.
function spectrum(x, y, w, h, i) {
  if (w < 5) return rect(x, y + 6, Math.max(1, w), h - 6, "spectrum");
  const bars = clamp(Math.floor(w / 5), 1, 12), bw = w / bars;
  return Array.from({ length: bars }, (_, b) => {
    const v = h * (0.18 + 0.72 * Math.exp(-(((b + 0.5) / bars - 0.32) ** 2) / 0.012) + 0.12 * Math.abs(Math.sin(b * 2.3 + (w > 60 ? 0 : i))));
    return rect(x + b * bw, y + h - Math.min(v, h), Math.max(1, bw - 1), Math.min(v, h), "spectrum");
  }).join("");
}

/* The lowest triggers against the last window, each feature on its own logarithmic scale. */
const FLOORS = [["RMS", "monitor.floor_rms", "rms", 0.01, 20], ["Peak", "monitor.floor_peak", "peak", 0.05, 200], ["Kurtosis", "monitor.floor_kurtosis", "kurtosis", 1, 40]];
function floors(w, y0, { want, at, status }) {
  const x0 = 60, x1 = w - 6, rhythm = want("monitor.rhythm_threshold") > 0;
  let s = text(4, y0 + 8, status.window ? "Lowest trigger and last window" : "Lowest trigger");
  FLOORS.forEach(([name, key, feature, low, high], i) => {
    if (want(key) == null || (rhythm && i)) return;
    const y = y0 + 26 + i * 20, x = (v) => x0 + logAt(v, low, high) * (x1 - x0), limit = x(at(key));
    s += text(4, y + 4, name, "v") + rect(x0, y - 6, limit - x0, 12, "late") + line(x0, y, x1, y, "zero") + line(limit, y - 8, limit, y + 8, "trigger");
    status.window?.[feature]?.forEach((v, axis) => { if (v != null) s += dot(x(v), y, 3.2, `axis-${"xyz"[axis]}`); });
  });
  if (rhythm) {
    // Regular impacts, one is missing. Those below the threshold do not count.
    const y = y0 + 66, limit = 6 + 22 * logAt(at("monitor.rhythm_threshold"), 0.5, 100), count = 9;
    s += text(4, y - 8, "Impact", "v") + text(4, y + 5, "rhythm", "v") + line(x0, y, x1, y, "zero") + line(x0, y - limit, x1, y - limit, "trigger");
    for (let i = 0; i < count; i++) {
      const x = x0 + 8 + i * (x1 - x0 - 16) / (count - 1), tall = [20, 24, 19, 22, 23, 18, 0, 21, 24][i];
      s += tall ? rect(x - 2, y - tall, 4, tall, tall > limit ? "dot" : "late") : text(x, y - 5, "?", "v bad", "middle");
    }
  }
  return s;
}

function arrow(x1, y1, x2, y2, cls = "") {
  const a = Math.atan2(y2 - y1, x2 - x1), tip = (t) => `${num1(x2 - 7 * Math.cos(a + t))} ${num1(y2 - 7 * Math.sin(a + t))}`;
  return `<path d="M${num1(x1)} ${num1(y1)}L${num1(x2)} ${num1(y2)}M${tip(0.45)}L${num1(x2)} ${num1(y2)}L${tip(-0.45)}" class="rule ${cls}"/>`;
}

/* Start page: the two ports of the node. People often pick the wrong one. */
export function ports(w) {
  const wide = w > 520, nw = wide ? 120 : 72, bw = wide ? Math.min(280, w * 0.42) : w - nw - 70, bx = w - 12 - bw;
  const box = (y, name, detail) => rect(bx, y, bw, 50, "field") + text(bx + 12, y + 20, name, "v") + text(bx + 12, y + 38, detail);
  const way = (y, value) => arrow(12 + nw, y, bx, y) + (wide ? text((12 + nw + bx) / 2, y - 8, value, "halo", "middle") : "");
  const room = wide && bx - nw > 190;
  return svg(w, 140, "The node has a shell port for this page and a data port for the measurement",
    rect(12, 10, nw, 120, "field") + text(12 + nw / 2, 66, "Node", "v", "middle") + text(12 + nw / 2, 84, "XIAO", "", "middle")
    + way(35, room ? "USB, shell port (MI_02)" : "USB") + box(10, "This page", wide ? "Reads settings and state" : "Shell port (MI_02)")
    + way(105, room ? "USB, data port (MI_00)" : "USB") + box(80, "Measurement", wide ? "XYZ Live or a recorder" : "Data port (MI_00)"));
}

// null: this group has no drawing.
export function drawing(name, scene, w) {
  return DRAWINGS[name]?.(Math.max(200, Math.round(w)), scene) || null;
}

// The values for a drawing. glide: numbers on their way to the wanted value, by key.
export function sceneOf(node, draft, glide = new Map()) {
  const rows = new Map(settingGroups(node, draft).flatMap((g) => g.rows).map((row) => [row.key, row]));
  const want = (key) => rows.get(key)?.value ?? null;
  return {
    want, status: node.status,
    at: (key) => glide.get(key) ?? want(key),
    now: (key) => node.read.fields[key]?.active ?? node.read.fields[key]?.set ?? null,
    shown: (key) => rows.get(key)?.shown ?? "",
    planned: (key) => !!rows.get(key)?.planned,
  };
}
