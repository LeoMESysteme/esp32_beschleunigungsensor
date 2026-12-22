/* Data volume of one node in bytes. perCycle: bytes of one cycle result; clips and raw blocks as uploads per day.
   Decimal units, as in section 4.1 of docs/research/detection-architecture-review.md, which check.py compares. */
window.dataVolume = ({ interval_s, perCycle, clips = 0, clipBytes = 12000, raw = 0, rawBytes = 1600000 }) => {
  const cycles = 86400 / interval_s;
  const row = (name, bytes, perDay) => ({ name, cycle: bytes * perDay / cycles, day: bytes * perDay, year: bytes * perDay * 365 });
  const rows = [row("Cycle results", perCycle, cycles), row("Reduced clips", clipBytes, clips), row("Full raw blocks", rawBytes, raw)];
  const sum = (k) => rows.reduce((s, r) => s + r[k], 0);
  return { rows, total: { name: "Total", cycle: sum("cycle"), day: sum("day"), year: sum("year") } };
};
