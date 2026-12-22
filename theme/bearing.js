/* Turning bearing with one damaged spot. Angles in revolutions, clockwise, 0 at the top. The shaft turns by p, the cage by
   FTF · p, and a ball spins backwards by BSF · p, so every impact below happens exactly when the drawing shows the contact. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), D = DiagnosisData, R = BearingRules, still = matchMedia("(prefers-reduced-motion: reduce)");
  const PARTS = {
    BPFO: ["Outer race", "The outer ring stands still. Every ball rolls over the spot."],
    BPFI: ["Inner race", "The inner ring turns with the shaft and overtakes the balls, so the spot meets them more often."],
    BSF: ["Ball", "The spot turns with the ball and hits the outer and the inner race in turn, twice per spin."],
    FTF: ["Cage", "The ball set turns slower than half the shaft speed. A damaged pocket repeats once per turn of the cage."],
  };
  const TURNS = 5, SECONDS = 4.5;               // length of the trace in shaft revolutions, seconds per revolution
  const g = { balls: 9, ball_mm: 8, pitch_mm: 40, angle_deg: 0 };
  // After a reload the bearing turns on from where it was.
  const kept = { get: (k) => { try { return performance.getEntriesByType("navigation")[0]?.type === "reload" ? +sessionStorage[k] || 0 : 0; } catch (e) { return 0; } }, set: (k, v) => { try { sessionStorage[k] = v; } catch (e) { /* private window */ } } };
  let which = "BPFO", rpm = 1500, phase = kept.get("phase") || 0.35, running = !still.matches, o = D.orders(g), marks = [];
  const hits = () => which === "BSF" ? 2 * o.BSF : o[which];

  const polar = (r, a) => [r * Math.sin(a * 2 * Math.PI), -r * Math.cos(a * 2 * Math.PI)];
  const f = (v) => v.toFixed(2);

  /* Shaft phases at which the spot is hit. */
  function impacts() {
    const n = g.balls, out = [], add = (first, step) => { first = ((first % step) + step) % step; for (let p = first; p < TURNS; p += step) out.push(p); };
    if (which === "BPFO") add(0.5 / o.FTF, 1 / o.BPFO);                      // spot at the bottom, balls at FTF·p + i/n
    else if (which === "BPFI") add(0, 1 / (n * (1 - o.FTF)));                // spot at angle p, same angle as a ball
    else if (which === "BSF") add(0, 1 / (2 * o.BSF));
    else add(0.5 / o.FTF, 1 / o.FTF);
    return out;
  }

  let parts = {};
  function drawRing() {
    const S = 200 / (g.pitch_mm / 2 + g.ball_mm * 1.05), rp = g.pitch_mm / 2 * S, rb = g.ball_mm / 2 * S;
    const outer = rp + rb, inner = rp - rb, rim = outer + rb * 1.05, bore = Math.max(inner - rb * .95, inner * .45), band = rb * .42;
    const ball = (i) => {
      const [x, y] = polar(rp, i / g.balls);
      return `<g class="ball" transform="translate(${f(x)} ${f(y)}) rotate(${f(i / g.balls * 360)})"><circle r="${f(rb * .97)}"/><g class="spin" data-i="${i}"><path class="axis" d="M0 ${f(-rb * .62)}V${f(rb * .62)}"/>${i === 0 ? `<circle class="spot" cy="${f(-rb * .8)}" r="${f(Math.max(4, rb * .2))}"/>` : ""}</g></g>`;
    };
    const cage = Array.from({ length: g.balls }, (_, i) => {
      const a = Math.asin(Math.min(.98, (rb * 1.12) / rp)) / (2 * Math.PI), from = i / g.balls + a, to = (i + 1) / g.balls - a;
      if (to <= from) return "";
      const p = [[rp + band, from], [rp + band, to], [rp - band, to], [rp - band, from]].map(([r, q]) => polar(r, q).map(f).join(" "));
      return `<path d="M${p[0]}A${f(rp + band)} ${f(rp + band)} 0 0 1 ${p[1]}L${p[2]}A${f(rp - band)} ${f(rp - band)} 0 0 0 ${p[3]}Z"${i === 0 ? ' class="pocket"' : ""}/>`;
    }).join("");
    const spot = Math.max(4.5, rb * .22), [ox, oy] = polar(outer + spot * .2, .5), [ix, iy] = polar(inner - spot * .2, 0);
    $("ring").innerHTML = `<svg viewBox="-232 -232 464 464" data-part="${which}" role="img" aria-label="Front view of a ball bearing with ${g.balls} balls, damaged part: ${PARTS[which][0]}">
      <path class="metal" fill-rule="evenodd" d="M0 ${f(-rim)}A${f(rim)} ${f(rim)} 0 1 1 -.01 ${f(-rim)}ZM0 ${f(-outer)}A${f(outer)} ${f(outer)} 0 1 1 -.01 ${f(-outer)}Z"/>
      <circle class="hit" id="flash" r="0" cx="${f(ox)}" cy="${f(oy)}"/>
      <circle class="spot o" cx="${f(ox)}" cy="${f(oy)}" r="${f(spot)}"/>
      <g id="shaft"><path class="metal" fill-rule="evenodd" d="M0 ${f(-inner)}A${f(inner)} ${f(inner)} 0 1 1 -.01 ${f(-inner)}ZM0 ${f(-bore)}A${f(bore)} ${f(bore)} 0 1 1 -.01 ${f(-bore)}Z"/>
        <circle class="steel" r="${f(bore)}"/><path class="key" d="M${f(-bore * .17)} ${f(-bore * 1.1)}h${f(bore * .34)}v${f(bore * .38)}h${f(-bore * .34)}z"/><path class="centre" d="M-9 0h18M0 -9v18"/>
        <circle class="spot i" cx="${f(ix)}" cy="${f(iy)}" r="${f(spot)}"/></g>
      <g id="cage"><g class="cage">${cage}</g>${Array.from({ length: g.balls }, (_, i) => ball(i)).join("")}</g></svg>`;
    parts = { shaft: $("shaft"), cage: $("cage"), spins: [...document.querySelectorAll(".spin")], flash: $("flash"), rp, rb, outer, inner, spot };
  }

  let scale = null;
  function drawTrace() {
    const box = $("trace"), w = box.clientWidth, h = 118, l = 16, r = 16, mid = 48;
    const x = (p) => l + p / TURNS * (w - l - r);
    marks = impacts();
    // Ringing after every impact; the length on paper is chosen for the eye, not to scale.
    const pts = [], n = Math.round((w - l - r) * 1.5), tail = .42 / Math.max(hits(), 1.2);
    for (let i = 0; i <= n; i++) {
      const p = i / n * TURNS;
      let y = 0;
      for (const m of marks) if (p >= m && p - m < tail * 6) y += Math.exp(-(p - m) / tail) * Math.sin((p - m) / tail * 13);
      pts.push(`${x(p).toFixed(1)} ${(mid - y * 36).toFixed(1)}`);
    }
    box.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="${marks.length} impacts in ${TURNS} shaft revolutions">
      <path class="grid" d="M${l} ${mid}H${w - r}"/><path class="own" d="M${pts.join("L")}"/>
      ${Array.from({ length: TURNS + 1 }, (_, i) => `<path class="grid" d="M${x(i)} 92v6"/><text x="${x(i)}" y="112" text-anchor="${i === 0 ? "start" : i === TURNS ? "end" : "middle"}">${i === 0 ? "0" : i === TURNS ? `${i} ${w < 500 ? "rev." : "revolutions"}` : i}</text>`).join("")}
      ${marks.map((m) => `<path class="tick" d="M${x(m).toFixed(1)} 86v8"/>`).join("")}<path class="now" id="head" d="M0 6V94"/></svg>`;
    scale = x;
  }

  const pen = document.createElement("canvas").getContext("2d");
  function drawOrders() {
    const box = $("orders"), w = box.clientWidth, l = 16, r = 16, most = Math.max(8, Math.ceil(Math.max(o.BPFI, 2 * o.BSF) + .6));
    const x = (v) => l + v / most * (w - l - r), rows = [["BPFO", o.BPFO, "Outer"], ["BPFI", o.BPFI, "Inner"], ["BSF", o.BSF, "Ball"], ["BSF", 2 * o.BSF, "2 × ball"], ["FTF", o.FTF, "Cage"]].sort((a, b) => a[1] - b[1]);
    const near = new Set(R.warnings(o).filter((v) => v.kind === "whole").map((v) => v.component));
    pen.font = `600 13.5px ${getComputedStyle(document.documentElement).getPropertyValue("--din")}`;
    const words = rows.map(([, v, name]) => `${name} ${v.toFixed(2)}`), places = R.labels(rows.map(([, v], i) => [x(v), pen.measureText(words[i]).width]), 2, w - 2);
    // Room for three heights, which is enough for nearly every bearing.
    const base = 41 + 21 * Math.max(2, ...places.map((p) => p[0])), h = base + 60;
    let names = "", out = `<path class="base" d="M${l} ${base}H${w - r}"/>`;
    // Whole orders: a number at every tenth or so when they lie close together.
    const unit = (w - l - r) / most, count = [1, 2, 5, 10, 20, 50, 100].find((n) => n * unit > 24) || 200, tick = [1, 2, 5, 10, 20, 50, 100].find((n) => n * unit > 5) || 200;
    for (let i = 0; i <= most; i += tick) out += `<path class="shaft" d="M${x(i)} ${base}V${i ? base - 20 : base - 6}"/>`;
    for (let i = 0; i <= most; i += count) out += `<text x="${x(i)}" y="${base + 20}" text-anchor="${i === 0 ? "start" : i === most ? "end" : "middle"}">${i}</text>`;
    rows.forEach(([key, v, name], i) => {
      const px = x(v), [level, side] = places[i], top = base - 37 - level * 21, close = near.has(name === "2 × ball" ? "2xBSF" : key);
      out += `<path class="${key === which ? "own" : "part"}" d="M${px} ${base}V${side ? top : top + 17}"/>`;
      names += `<text class="${key === which ? "strong" : ""}${close ? " close" : ""}" x="${px + 6 * side}" y="${top + 11}"${side > 0 ? "" : ` text-anchor="${side ? "end" : "middle"}"`}>${words[i]}</text>`;
    });
    out += `<text x="${l}" y="${h - 14}">Order; whole numbers belong to the shaft</text>`;
    box.innerHTML = `<svg width="${w}" height="${h}" role="img" aria-label="Orders of the four parts between the whole orders of the shaft">${out}${names}</svg>`;
    const warn = R.warnings(o), NAMES = { BPFO: "outer race", BPFI: "inner race", BSF: "ball", "2xBSF": "double ball" };
    $("near").innerHTML = warn.length ? "<b>This geometry needs care.</b> " + warn.map((v) => v.kind === "whole" ? `The ${NAMES[v.component]} order ${v.order.toFixed(2)} lies near the whole order ${v.near}.` : `The inner and outer race orders differ by about ${Math.round(v.near - o.BPFO)}, so each sits on a shaft sideband of the other.`).join(" ")
      : "No order of this bearing lies near a whole number, and the races are easy to tell apart.";
  }

  function pose() {
    const deg = 360 * phase;
    parts.shaft.setAttribute("transform", `rotate(${f(deg)})`);
    parts.cage.setAttribute("transform", `rotate(${f(deg * o.FTF)})`);
    const spin = f(-deg * o.BSF);
    for (const s of parts.spins) s.setAttribute("transform", `rotate(${spin})`);
    // Time since the last impact, for a ring that opens at the point of contact.
    let since = 9;
    for (const m of marks) if (phase >= m) since = phase - m; else break;
    const age = since / Math.min(.16, .55 / hits()), hub = parts.rp;
    let at = [parts.outer, .5];
    if (which === "BPFI") at = [parts.inner, phase - since];
    if (which === "BSF") at = [Math.round((phase - since) * 2 * o.BSF) % 2 ? parts.inner : parts.outer, (phase - since) * o.FTF];
    if (which === "FTF") at = [hub, (phase - since) * o.FTF];
    const [x, y] = polar(...at);
    parts.flash.setAttribute("cx", f(x)); parts.flash.setAttribute("cy", f(y));
    parts.flash.setAttribute("r", age < 1 ? f(parts.spot * (1.2 + 3.4 * age)) : "0");
    parts.flash.style.opacity = age < 1 ? 1 - age : 0;
    if (scale) $("head").setAttribute("transform", `translate(${scale(phase).toFixed(1)} 0)`);
  }

  let before = 0, visible = true, ticking = false, valid = true;
  function step(t) {
    if (!running || !visible || !valid) { ticking = false; return; }
    phase = (phase + Math.min(.1, (t - before) / 1000) / SECONDS) % TURNS;
    before = t;
    pose();
    requestAnimationFrame(step);
  }
  function start() { if (!ticking && running && visible && valid) { ticking = true; before = performance.now(); requestAnimationFrame(step); } $("play").textContent = running ? "Pause" : "Turn"; }
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; start(); }).observe($("ring"));

  function numbers() {
    const hz = rpm / 60;
    $("rpm-out").textContent = `${rpm.toLocaleString("en")} rpm`;
    $("which").innerHTML = Object.entries(PARTS).map(([k, [name]]) => {
      const v = k === "BSF" ? 2 * o.BSF : o[k];
      return `<label><input type="radio" name="part" value="${k}"${k === which ? " checked" : ""}><span>${name}</span><b>${valid ? v.toFixed(2) : "–"}</b><em>${valid ? (v * hz).toFixed(1) + " Hz" : ""}</em></label>`;
    }).join("");
    $("why").textContent = PARTS[which][1];
  }
  function all() { o = D.orders(g); numbers(); drawRing(); drawTrace(); drawOrders(); pose(); }

  $("preset").innerHTML = R.examples.map(([name], i) => `<option value="${i}">${name}</option>`).join("") + '<option value="own" hidden>Own values</option>';
  const fields = Object.keys(R.fields);
  const show = () => { for (const k of fields) $(k).value = g[k]; };
  /* Drawing and results of the last bearing step back while the entered values make no bearing. */
  let last = "ball_mm", waiting = 0;
  function judge() {
    clearTimeout(waiting);
    const found = R.read(Object.fromEntries(fields.map((k) => [k, $(k).value])), last);
    for (const k of fields) $(k).setAttribute("aria-invalid", !!found.wrong?.includes(k));
    $("bad").hidden = !found.text;
    $("bad").textContent = found.text ? `${found.text} Drawing and results pause until then.` : "";
    valid = !found.text;
    $("play").disabled = !valid;
    for (const part of document.querySelectorAll(".turn .view, .orders")) part.classList.toggle("waits", !valid);
    if (valid) { Object.assign(g, found.values); all(); } else numbers();
    start();
  }
  $("preset").onchange = (e) => { const [, ...v] = R.examples[+e.target.value]; fields.forEach((k, i) => { g[k] = v[i]; }); show(); judge(); };
  for (const k of fields) {
    const field = $(k);
    field.oninput = () => {
      last = k;
      $("preset").value = "own";
      clearTimeout(waiting);
      // A value that is still being typed is not a mistake yet: "4" on the way to "40".
      if (R.read(Object.fromEntries(fields.map((q) => [q, $(q).value])), k).text) waiting = setTimeout(judge, 600); else judge();
    };
    field.onchange = () => { judge(); if (valid) field.value = g[k]; };
    field.onkeydown = (e) => {
      const by = { ArrowUp: 1, ArrowDown: -1 }[e.key], now = parseFloat(field.value.replace(",", "."));
      if (!by) return;
      e.preventDefault();
      const [min, max] = valid ? R.range(k, g) : [R.fields[k].min, R.fields[k].max], { step } = R.fields[k];
      field.value = +Math.min(max, Math.max(min, (Number.isFinite(now) ? now : min) + by * step)).toFixed(3);
      field.oninput();
    };
  }
  $("which").onchange = (e) => { which = e.target.value; numbers(); drawRing(); drawTrace(); drawOrders(); pose(); document.querySelector(`input[value="${which}"]`).focus(); };
  $("rpm").value = rpm;
  $("rpm").oninput = (e) => { rpm = +e.target.value; numbers(); };
  $("play").onclick = () => { running = !running; start(); };
  $("trace").addEventListener("pointerdown", (e) => { running = false; start(); const move = (m) => { const b = $("trace").getBoundingClientRect(); phase = Math.min(TURNS - .001, Math.max(0, (m.clientX - b.left - 16) / (b.width - 32) * TURNS)); pose(); }; move(e); $("trace").setPointerCapture(e.pointerId); $("trace").onpointermove = move; });
  $("trace").addEventListener("pointerup", () => { $("trace").onpointermove = null; });
  let wide = 0;
  new ResizeObserver(() => { if ($("trace").clientWidth !== wide) { wide = $("trace").clientWidth; drawTrace(); drawOrders(); pose(); } }).observe($("trace"));
  show(); all(); start();

  // The 3D demonstration is a page of its own (350 KB); it loads only on request, and again after a reload when it was open.
  const demo = $("demo"), begin = $("demo-start");
  addEventListener("pagehide", () => kept.set("phase", phase));
  function open(height) {
    const frame = document.createElement("iframe");
    frame.src = "tools/diagnosis-demo.html?embed=1&lang=en";
    frame.title = "Bearing diagnosis demonstration with generated data";
    demo.style.height = `${height || demo.offsetHeight}px`;
    addEventListener("message", (e) => {
      if (e.source !== frame.contentWindow || e.data?.type !== "diagnosis-demo:height") return;
      const h = Math.min(4000, +e.data.height || 1180) + 2;
      demo.style.height = `${h}px`;
      kept.set("demo", h);
    });
    frame.onload = () => { demo.classList.add("live"); setTimeout(() => begin.remove(), 320); };
    demo.append(frame);
    return frame;
  }
  begin.onclick = () => open().focus();
  if (kept.get("demo")) open(kept.get("demo")); else kept.set("demo", 0);
})();
