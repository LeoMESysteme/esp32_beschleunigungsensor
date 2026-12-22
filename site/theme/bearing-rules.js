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
};
