/* Page around the energy model. EnergyModel is taken unchanged from tools/energy-calculator.html at build time. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), M = EnergyModel, { START, SECONDS, withRadio } = EnergyInputs;
  const MINUTES = [1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 360];
  const TARGET = 365;     // battery target of the backlog, in days
  const RADIOS = { lora_wifi: "LoRa + Wi-Fi", lora: "LoRa", wifi: "Wi-Fi" };
  const NUMBERS = ["raw", "clips", "bytes", "sf", "wait", "leak", "cold", "mah"];
  // Number fields are text fields: they take comma and point and show a point in every language of the browser.
  const allowed = (id, text) => {
    const [min, max, step] = $(id).dataset.range.split(" ").map(Number), v = /\d/.test(text) ? Number(text.trim().replace(",", ".")) : NaN;
    return v >= min && v <= (id === "bytes" && state.radio !== "wifi" ? 222 : max) && (step % 1 || v % 1 === 0) ? v : null;
  };
  const state = { ...START }, asked = new Map([...new URLSearchParams(location.search)].filter(([k]) => Object.hasOwn(START, k)));
  if (RADIOS[asked.get("radio")]) Object.assign(state, withRadio(state, asked.get("radio")));
  if (asked.get("firmware") === "tuned") state.firmware = "tuned";
  for (const k of ["minutes", "seconds", "axes"]) if (asked.has(k)) state[k] = +asked.get(k);
  for (const k of NUMBERS) if (asked.has(k)) state[k] = allowed(k, asked.get(k)) ?? state[k];
  if (![0, 1, 3].includes(state.axes)) state.axes = START.axes;
  if (!MINUTES.includes(state.minutes)) state.minutes = START.minutes;
  if (!SECONDS[state.seconds]) state.seconds = START.seconds;

  const scenario = (o = {}) => EnergyInputs.scenario({ ...state, ...o });
  const days = (o = {}, usable) => {
    try { const s = scenario(o); return M.runtimeDays(usable === undefined ? s : { ...s, usable }, o.mah ?? state.mah); } catch (e) { return null; }
  };
  const span = (m) => m < 60 ? `${m} min` : `${m / 60} h`;
  const whole = (v) => Math.round(v).toLocaleString("en"), inDays = (v) => v < 10 ? v.toFixed(1) : whole(v);
  const isToday = () => state.radio === "wifi" && state.firmware === "today";

  /* Runtime on a line from 0 to two years or more, with the target. */
  function ruler(normal, cold) {
    const end = Math.max(730, Math.ceil(normal / 365) * 365), at = (d) => `${Math.min(100, d / end * 100).toFixed(2)}%`;
    const years = Array.from({ length: Math.round(end / 365) + 1 }, (_, i) => i);
    const step = Math.ceil(years.length / 8);
    $("ruler").innerHTML = `<i class="run" style="width:${at(normal)}"></i><i class="cold" style="width:${at(cold)}"></i>` +
      `<span style="left:0">Cold ${inDays(cold)}</span>` +
      years.filter((y) => y % step === 0 || y === 1).map((y) => `<b style="left:${at(y * 365)}"${y === 1 ? ' class="target"' : ""}>${y === 0 ? "0" : y === 1 ? "1 year, target" : `${y} years`}</b>`).join("");
  }

  const GROUPS = [["Compute", ["compute"]], ["Record", ["record", "sensor start"]], ["Wake and save", ["boot", "save"]], ["LoRa", ["lora tx", "lora rx", "lora wait"]],
    ["Wi-Fi", ["wifi connect", "wifi wait", "wifi send", "wifi upload"]], ["Clips", ["clips"]], ["Sleep", ["sleep"]]];
  function bars(s) {
    const phases = M.cycle(s), perDay = 86400 / s.interval_s;
    const rows = GROUPS.map(([name, keys]) => [name, phases.filter((p) => keys.includes(p[0])).reduce((q, p) => q + p[1] * p[2], 0) / 3600 * perDay]);
    rows.push(["Self-discharge", M.selfDischargeMa(s, state.mah) * 24]);
    const total = rows.reduce((q, r) => q + r[1], 0), most = Math.max(...rows.map((r) => r[1]));
    $("day-hint").textContent = `${total.toFixed(1)} mAh a day, ${whole(perDay)} cycles, ${M.cycleMah(phases).toFixed(3)} mAh each without sleep.`;
    $("bars").innerHTML = rows.filter((r) => r[1] > 0).map(([name, q]) =>
      `<div><span>${name}</span><i><u style="width:${(q / most * 100).toFixed(2)}%"></u></i><b>${q.toFixed(2)}</b><em>${(q / total * 100).toFixed(0)} %</em></div>`).join("");
  }

  const curve = $("curve");
  let axis = null, drawn = "", yAxis = null;
  function drawCurve() {
    const w = curve.clientWidth, h = w < 520 ? 270 : 320, l = 46, r = w < 520 ? 14 : 118, t = 14, b = 34;
    const lo = Math.log(MINUTES[0]), hi = Math.log(MINUTES.at(-1)), x = (m) => l + (Math.log(m) - lo) / (hi - lo) * (w - l - r);
    axis = { l, r, w, lo, hi };
    const key = JSON.stringify({ ...state, minutes: 0, w });        // the curves stay the same while only the interval changes
    if (key === drawn) return mark(x, yAxis, h - b);
    drawn = key;
    const fine = Array.from({ length: 61 }, (_, i) => Math.exp(lo + (hi - lo) * i / 60));
    const lines = Object.keys(RADIOS).map((radio) => ({ radio, pts: fine.map((m) => [m, days({ ...withRadio(state, radio), minutes: m })]).filter((p) => p[1] !== null) }));
    const seen = lines.flatMap((k) => k.pts.map((p) => p[1])), low = Math.log(Math.max(1, Math.min(100, ...seen) * .8)), high = Math.log(Math.max(1000, ...seen) * 1.15);
    const y = (d) => h - b - (Math.log(d) - low) / (high - low) * (h - t - b);
    let out = "";
    for (const d of [3, 10, 30, 100, 1000, 3000, 10000].filter((v) => Math.log(v) > low && Math.log(v) < high)) out += `<path class="grid" d="M${l} ${y(d)}H${w - r}"/><text x="${l - 8}" y="${y(d) + 4}" text-anchor="end">${whole(d)}</text>`;
    for (const m of w < 520 ? [1, 10, 60, 360] : [1, 2, 5, 10, 20, 30, 60, 120, 360]) out += `<path class="grid" d="M${x(m)} ${h - b}v5"/><text x="${x(m)}" y="${h - b + 20}" text-anchor="middle">${span(m)}</text>`;
    out += `<path class="grid" d="M${l} ${h - b}H${w - r}"/><path class="aim" d="M${l} ${y(TARGET)}H${w - r}"/><text class="strong" x="${l + 4}" y="${y(TARGET) - 6}">Target 365 days</text>`;
    const ends = [];
    for (const k of lines.sort((p, q) => (p.radio === state.radio) - (q.radio === state.radio))) {
      if (!k.pts.length) continue;
      const own = k.radio === state.radio, last = k.pts.at(-1);
      out += `<path class="${own ? "own" : "other"}" d="M${k.pts.map((p) => `${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join("L")}"/>`;
      ends.push({ own, name: RADIOS[k.radio], y: y(last[1]) + 5 });
    }
    if (r > 50) {
      ends.sort((p, q) => p.y - q.y);
      for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 18);
      out += ends.map((e) => `<text class="${e.own ? "strong" : ""}" x="${w - r + 9}" y="${e.y}">${e.name}</text>`).join("");
    }
    curve.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="Runtime in days against the interval for three radio choices">${out}<g id="mark"></g></svg>`;
    yAxis = y;
    mark(x, y, h - b);
  }
  function mark(x, y, bottom) {
    const now = days(), at = x(state.minutes), left = state.minutes > 100;
    $("mark").innerHTML = now === null ? "" : `<path class="now" d="M${at} ${bottom}V${y(now)}"/><circle cx="${at}" cy="${y(now)}" r="5"/><text class="strong" x="${at + (left ? -10 : 10)}" y="${y(now) + 20}" text-anchor="${left ? "end" : "start"}">${inDays(now)} days at ${span(state.minutes)}</text>`;
  }
  const pick = (e) => {
    const at = Math.exp(axis.lo + (e.clientX - curve.getBoundingClientRect().left - axis.l) / (axis.w - axis.l - axis.r) * (axis.hi - axis.lo));
    const best = MINUTES.reduce((p, q) => Math.abs(Math.log(q / at)) < Math.abs(Math.log(p / at)) ? q : p);
    if (best !== state.minutes) { state.minutes = best; draw(); }
  };
  curve.addEventListener("pointerdown", (e) => { curve.setPointerCapture(e.pointerId); pick(e); });
  curve.addEventListener("pointermove", (e) => { if (curve.hasPointerCapture(e.pointerId)) pick(e); });

  const size = (b) => b === 0 ? "0" : b < 1e3 ? `${b < 10 ? b.toFixed(1) : whole(b)} B` : b < 1e6 ? `${(b / 1e3).toPrecision(3)} kB` : b < 1e9 ? `${(b / 1e6).toPrecision(3)} MB` : `${(b / 1e9).toPrecision(3)} GB`;
  function volume(s) {
    const v = dataVolume({ interval_s: s.interval_s, perCycle: state.bytes, clips: state.clips, raw: state.radio === "lora_wifi" ? s.wifi_raw_per_day + s.wifi_suspicion_per_day : 0 });
    const cells = (r) => `<th scope="row">${r.name}</th><td>${size(r.cycle)}</td><td>${size(r.day)}</td><td>${size(r.year)}</td>`;
    $("volume-table").innerHTML = `<table class="contacts figures"><thead><tr><th></th><th scope="col">Per cycle</th><th scope="col">Per day</th><th scope="col">Per year</th></tr></thead><tbody>${v.rows.map((r) => `<tr${r.year ? "" : ' class="unused"'}>${cells(r)}</tr>`).join("")}</tbody><tfoot><tr>${cells(v.total)}</tr></tfoot></table><p class="hint">${
      state.radio === "lora_wifi" ? `Raw blocks: ${state.raw} a day as reference plus one on suspicion in ten days.` : "Raw blocks are only modelled for LoRa + Wi-Fi."}</p>`;
  }

  let late;
  function draw() {
    for (const seg of document.querySelectorAll(".seg[data-name]")) for (const b of seg.children) b.setAttribute("aria-pressed", String(state[seg.dataset.name]) === b.value);
    $("interval").value = MINUTES.indexOf(state.minutes);
    $("measure").value = state.seconds;
    $("interval-out").textContent = span(state.minutes);
    $("measure-out").textContent = `${SECONDS[state.seconds]} s`;
    $("interval").setAttribute("aria-valuetext", span(state.minutes));
    $("measure").setAttribute("aria-valuetext", `${SECONDS[state.seconds]} seconds`);
    for (const id of NUMBERS) if (document.activeElement !== $(id)) { $(id).value = state[id]; $(id).removeAttribute("aria-invalid"); }
    for (const row of document.querySelectorAll("[data-for]")) row.hidden = !row.dataset.for.split(" ").includes(state.radio);
    $("radio-hint").textContent = { lora_wifi: "LoRa in every cycle, Wi-Fi for raw data and updates. Rev A has no LoRa module.", lora: "Cycle results only, raw data stays on the node. Rev A has no LoRa module.", wifi: "One Wi-Fi contact in every cycle." }[state.radio];
    $("firmware-hint").textContent = state.firmware === "tuned" ? "80 MHz with light sleep while recording, faster boot and compute. Planned." : "Today's firmware moved to interval mode without changes.";
    $("all-inputs").href = "tools/energy-calculator.html" + EnergyInputs.address(state);
    $("basis").innerHTML = `<b>Model, not measured.</b> ${state.firmware === "tuned" ? "Planned firmware" : "Today's firmware, moved to interval mode"}, ${
      { lora_wifi: "LoRa in every cycle and Wi-Fi for raw data", lora: "LoRa only", wifi: "Wi-Fi in every cycle" }[state.radio]}. Measures ${SECONDS[state.seconds]} s every ${span(state.minutes)} from ${state.mah / 1000} Ah.`;
    // Beside it the other end: the planned node, or what today's firmware does with Wi-Fi.
    const other = { ...withRadio(state, isToday() ? "lora_wifi" : "wifi"), firmware: isToday() ? "tuned" : "today" }, theirs = days(other);
    $("other-name").textContent = isToday() ? "Planned firmware, LoRa + Wi-Fi" : "Today's firmware, Wi-Fi";
    $("other").textContent = theirs === null ? "–" : inDays(theirs);
    $("other-note").textContent = theirs === null ? "Its cycle does not fit into this interval." : isToday() ? "Same interval and battery. Rev A has no LoRa module." : "Same interval and battery.";
    const normal = days(), failed = normal === null;
    $("error").hidden = !failed;
    for (const id of ["ruler", "summary"]) $(id).hidden = failed;
    if (failed) {
      $("error").textContent = "The cycle takes longer than the interval. Choose a longer interval or a shorter measurement.";
      $("days").textContent = "–"; $("bars").innerHTML = $("volume-table").innerHTML = $("day-hint").textContent = "";
    } else {
      const cold = days({}, state.cold / 100), s = scenario();
      $("days").textContent = inDays(normal);
      $("summary").textContent = `${inDays(cold)} days in the cold with ${state.cold} % usable charge. ${normal >= TARGET ? "Reaches" : "Misses"} the target of one year${normal >= TARGET && cold < TARGET ? ", but not in the cold" : ""}.`;
      ruler(normal, cold); bars(s); volume(s);
    }
    drawCurve();
    clearTimeout(late);
    late = setTimeout(() => {
      const q = new URLSearchParams(Object.entries(state).filter(([k, v]) => v !== START[k])).toString();
      history.replaceState(null, "", location.pathname + (q ? "?" + q : "") + location.hash);
    }, 300);
  }

  $("inputs").addEventListener("click", (e) => {
    const b = e.target.closest(".seg button");
    if (!b) return;
    const name = b.parentNode.dataset.name;
    if (name === "radio") Object.assign(state, withRadio(state, b.value));
    else state[name] = typeof START[name] === "number" ? +b.value : b.value;
    draw();
  });
  // A slider sends many events between two steps.
  const step = (name, value) => { if (state[name] !== value) { state[name] = value; draw(); } };
  $("interval").oninput = (e) => step("minutes", MINUTES[+e.target.value]);
  $("measure").oninput = (e) => step("seconds", +e.target.value);
  for (const id of NUMBERS) {
    const field = $(id);
    field.oninput = () => {
      const v = allowed(id, field.value);
      field.setAttribute("aria-invalid", v === null);
      if (v !== null) { state[id] = v; draw(); }
    };
    field.onkeydown = (e) => {
      const by = { ArrowUp: 1, ArrowDown: -1 }[e.key], step = +field.dataset.range.split(" ")[2];
      if (!by) return;
      e.preventDefault();
      const v = +(state[id] + by * step).toFixed(3);
      if (allowed(id, String(v)) !== null) { field.value = v; field.oninput(); }
    };
    field.onblur = draw;
  }
  $("swap").onclick = () => { Object.assign(state, withRadio(state, isToday() ? "lora_wifi" : "wifi"), { firmware: isToday() ? "tuned" : "today" }); draw(); };
  $("reset").onclick = () => { Object.assign(state, START); draw(); };
  new ResizeObserver(drawCurve).observe(curve);
  draw();
})();
