/* Example bearings of the geometry study and its configuration check. Port of geometry_warnings() in
   tools/research/order_analysis/analysis.py; check.py compares both, and the examples with the table of the docs. */
window.BearingRules = {
  examples: [
    ["Study bearing", 9, 8, 40, 0], ["6205-like", 9, 7.94, 39, 0], ["6203-like", 8, 6.747, 28.5, 0], ["6309-like", 8, 17.46, 72.5, 0],
    ["12 balls at 15°", 12, 7.938, 34, 15], ["13 balls at 25°", 13, 7.5, 38.5, 25], ["13 balls at 40°", 13, 9.525, 46, 40],
  ],
  warnings(o, tolerance = 0.025) {
    const found = [];
    for (const [component, order] of [...Object.entries(o), ["2xBSF", 2 * o.BSF]]) {
      const k = Math.floor(order + 0.5);
      if (component !== "FTF" && k >= 1 && Math.abs(order - k) <= tolerance * order) found.push({ component, order, near: k, kind: "whole" });
    }
    const gap = o.BPFI - o.BPFO, k = Math.floor(gap + 0.5);
    if (k >= 1 && Math.abs(gap - k) <= tolerance * o.BPFO) found.push({ component: "BPFI", order: o.BPFI, near: o.BPFO + k, kind: "races" });
    return found;
  },

  fields: {
    balls: { name: "Balls", min: 4, max: 24, step: 1, unit: "" }, ball_mm: { name: "Ball diameter", min: 1, max: 60, step: .1, unit: " mm" },
    pitch_mm: { name: "Pitch diameter", min: 8, max: 400, step: .5, unit: " mm" }, angle_deg: { name: "Contact angle", min: 0, max: 60, step: 1, unit: "°" },
  },
  /* What a field may hold beside the other values: the balls stay smaller than half the pitch diameter and must not touch. */
  range(field, g) {
    let { min, max } = this.fields[field];
    const up = (v) => Math.ceil(v * 100 - 1e-9) / 100, down = (v) => Math.floor(v * 100 + 1e-9) / 100;
    if (field === "ball_mm") max = Math.min(max, down(g.pitch_mm / 2 - .005), down(g.pitch_mm * Math.sin(Math.PI / g.balls)));
    if (field === "pitch_mm") min = Math.max(min, up(2 * g.ball_mm + .005), up(g.ball_mm / Math.sin(Math.PI / g.balls)));
    if (field === "balls") max = Math.min(max, Math.floor(Math.PI / Math.asin(Math.min(1, g.ball_mm / g.pitch_mm)) + 1e-9));
    return [min, max];
  },
  /* First mistake in the entered texts as [field, sentence], or the values as numbers. A comma counts as a point.
     When two values only do not fit each other, the one changed last is named. */
  read(texts, last = "ball_mm") {
    const values = {}, order = Object.keys(this.fields);
    for (const k of order) values[k] = /^\s*(\d+([.,]\d*)?|[.,]\d+)\s*$/.test(texts[k]) ? Number(texts[k].replace(",", ".")) : NaN;
    const own = (k) => values[k] >= this.fields[k].min && values[k] <= this.fields[k].max && (k !== "balls" || Number.isInteger(values[k]));
    const wrong = order.filter((k) => !own(k)), { balls, ball_mm, pitch_mm } = values;
    if (!wrong.length && ball_mm < pitch_mm / 2 && ball_mm <= pitch_mm * Math.sin(Math.PI / balls) + 1e-9) return { values };
    const field = wrong.includes(last) ? last : wrong[0] ?? (last === "angle_deg" ? "ball_mm" : last);
    // With wrong neighbours only the limits of the field itself are known.
    const { name, unit, min: least, max: most } = this.fields[field], known = !order.some((k) => k !== field && k !== "angle_deg" && !own(k));
    const [min, max] = known ? this.range(field, values) : [least, most];
    if (min > max) return this.read(texts, "ball_mm");
    if (!String(texts[field]).trim()) return { field, wrong, text: `${name} is empty. Enter ${min} to ${max}${unit}.` };
    if (Number.isNaN(values[field])) return { field, wrong, text: `${name} is not a number. Enter ${min} to ${max}${unit}.` };
    if (field === "balls" && !Number.isInteger(values.balls)) return { field, wrong, text: `Balls must be a whole number from ${min} to ${max}.` };
    const beside = { balls: `for balls of ${values.ball_mm} mm on a pitch diameter of ${values.pitch_mm} mm`, ball_mm: `for ${values.balls} balls on a pitch diameter of ${values.pitch_mm} mm`, pitch_mm: `for ${values.balls} balls of ${values.ball_mm} mm` }[field];
    const bent = known && (min !== least || max !== most);
    return { field, wrong: wrong.length ? wrong : [field], text: `${name} must be ${min} to ${max}${unit}${bent ? " " + beside : ""}.` };
  },
  /* Heights and sides of the labels in the orders chart, so that no label lies on a line or on another label. A line runs up
     beside its label, on the right (1) or left (-1), or ends below it (0). items: [x, width of the text]. Returns [level, side]. */
  labels(items, left, right, gap = 6) {
    const box = ([x, w], side) => side > 0 ? [x + gap, x + gap + w] : side < 0 ? [x - gap - w, x - gap] : [x - w / 2, x + w / 2];
    const reach = ([level, side]) => side ? level : level - 1;
    const free = (i, [level, side], done) => {
      const [a, b] = box(items[i], side);
      if (a < left || b > right) return false;
      return done.every(([l, s], j) => {
        const [c, d] = box(items[j], s), x = items[j][0], own = items[i][0], near = gap - 2;
        return !(l === level && a < d + gap && b > c - gap) && !(reach([l, s]) >= level && x > a - near && x < b + near) && !(reach([level, side]) >= l && own > c - near && own < d + near);
      });
    };
    for (let levels = 1; levels <= items.length + 1; levels++) {
      const place = (done) => {
        if (done.length === items.length) return done;
        for (let level = 0; level < levels; level++) for (const side of [1, -1, 0]) if (free(done.length, [level, side], done)) { const all = place([...done, [level, side]]); if (all) return all; }
        return null;
      };
      const found = place([]);
      if (found) return found;
    }
    return items.map(([x, w], i) => [items.length - 1 - i, x + gap + w > right ? -1 : 1]);
  },
};
