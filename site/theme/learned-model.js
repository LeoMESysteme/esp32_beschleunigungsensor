/* Numbers of the learned set page, with the logic of docs/research/hybrid-lernset.html. check_tools.mjs compares both. */
window.LearnedSet = (() => {
  "use strict";
  const number = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 12 });
  const sample = new Intl.NumberFormat("en-GB", { maximumSignificantDigits: 5 });
  const percentage = new Intl.NumberFormat("en-GB", { maximumFractionDigits: 6, style: "percent" });
  const bits = new DataView(new ArrayBuffer(4));
  const HOUR = 3600, EXACT_BYTES = 4 * HOUR, HISTOGRAM_BYTES = 1280;        // docs/research/hybrid-lernset.md
  /* Lower edge of a bin: the float32 whose upper 17 bits are the bin number. */
  function edge(index) {
    bits.setUint32(0, index << 15);
    return bits.getFloat32(0);
  }
  function bin(magnitude) {
    const value = Math.fround(10 ** magnitude);
    bits.setFloat32(0, value);
    const index = bits.getUint32(0) >>> 15, low = edge(index), high = edge(index + 1);
    return { value, index, low, high, width: high - low, texts: { value: sample.format(value), width: number.format(high - low), relative: percentage.format((high - low) / value) } };
  }
  return {
    edge, bin, HOUR, EXACT_BYTES, HISTOGRAM_BYTES,
    edges: ["0.0493164 m/s²", "0.0494385 m/s²"],
    // Place in the bin and height in the figure, both in per cent.
    positions: { original: [[13, 50], [24, 50], [38, 50], [78, 50]], middle: [[50, 23], [50, 41], [50, 59], [50, 77]], hybrid: [[12.5, 50], [37.5, 50], [62.5, 50], [87.5, 50]] },
    info: {
      original: "Four example values at their original positions.",
      middle: "All four values land on the same value in the middle of the bin. They are stacked vertically here.",
      hybrid: "Four stand-in values spread evenly across the bin, at the midpoints of its four equal parts.",
    },
    progress: (hours) => ({ blocks: Array.from({ length: 24 }, (_, i) => i === 23 ? "exact" : i >= 24 - hours ? "hist" : ""),
      texts: { hours: `${hours} h`, learned: number.format(hours * HOUR), older: number.format(hours - 1) },
      bytes: EXACT_BYTES + (hours - 1) * HISTOGRAM_BYTES, exact: hours * EXACT_BYTES }),
  };
})();
