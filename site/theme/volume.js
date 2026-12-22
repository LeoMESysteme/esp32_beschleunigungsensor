/* Energy page without the page: its settings, what they mean for the model, and data volume. No DOM access, for check.mjs. */
window.EnergyInputs = (() => {
  const M = window.EnergyModel, SECONDS = [2, 5, 10.65, 15, 20, 30];        // choices of the measurement slider
  // Today's firmware with Wi-Fi: what the parts of Rev A can do. The planned node is shown beside it.
  const START = { radio: "wifi", firmware: "today", minutes: 10, seconds: 2, axes: 1, mah: 7000, raw: 1, clips: 0, bytes: 327, sf: 7, wait: 0, leak: 2, cold: 60 };
  /* Settings with another radio. A result has 327 bytes over Wi-Fi and 50 over LoRa unless something else was entered. */
  const withRadio = (s, radio) => ({ ...s, radio, bytes: [50, 327].includes(s.bytes) ? (radio === "wifi" ? 327 : 50) : radio === "wifi" ? s.bytes : Math.min(s.bytes, 222) });
  /* Scenario of the model, only with the inputs that count for the chosen radio. */
  const scenario = (s) => M.scenario({
    ...(s.firmware === "tuned" ? M.TUNED : {}), radio: s.radio, interval_s: s.minutes * 60, measure_s: SECONDS[s.seconds], compute_factor: M.orderComputeFactor(s.axes), self_discharge_pct_month: s.leak,
    ...(s.clips ? { clips_per_day: s.clips, clip_bytes: 12000 } : {}), ...(s.radio === "lora_wifi" ? { wifi_raw_per_day: s.raw } : {}),
    ...(s.radio === "wifi" ? { wifi_wait_s: s.wait } : { lora_sf: s.sf, lora_payload: Math.min(s.bytes, 222) }),
  });
  /* The same inputs for the address of tools/energy-calculator.html, which reads them in fromAddress(). */
  const address = (s) => {
    const inputs = scenario(s), given = Object.entries(inputs).filter(([k, v]) => v !== M.DEFAULTS[k]);
    if (s.mah !== 7000) given.push(["capacity_ah", s.mah / 1000]);
    if (s.cold !== 60) given.push(["cold_usable", s.cold / 100]);
    return given.length ? "?" + new URLSearchParams(given) : "";
  };
  return { START, SECONDS, withRadio, scenario, address };
})();
/* Data volume of one node in bytes. perCycle: bytes of one cycle result; clips and raw blocks as uploads per day.
   Decimal units, as in section 4.1 of docs/research/detection-architecture-review.md, which check.py compares. */
window.dataVolume = ({ interval_s, perCycle, clips = 0, clipBytes = 12000, raw = 0, rawBytes = 1600000 }) => {
  const cycles = 86400 / interval_s;
  const row = (name, bytes, perDay) => ({ name, cycle: bytes * perDay / cycles, day: bytes * perDay, year: bytes * perDay * 365 });
  const rows = [row("Cycle results", perCycle, cycles), row("Reduced clips", clipBytes, clips), row("Full raw blocks", rawBytes, raw)];
  const sum = (k) => rows.reduce((s, r) => s + r[k], 0);
  return { rows, total: { name: "Total", cycle: sum("cycle"), day: sum("day"), year: sum("year") } };
};
