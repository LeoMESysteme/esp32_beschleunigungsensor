/* Learned set: three figures that follow their control without jumps. Numbers come from learned-model.js. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), L = LearnedSet, calm = matchMedia("(prefers-reduced-motion: reduce)");
  const f = (v) => v.toFixed(1), RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  const power = (n) => "10" + (n < 0 ? "⁻" : "") + RAISED[Math.abs(n)];

  /* --- Bin width: staircase, one doubling with its 256 bins, a few bins around the value --- */
  let shown = -2, frame = 0, wide = null;
  function frameWidth() {
    const box = $("width-figure"), w = box.clientWidth, l = 52, r = 18, X = (m) => l + (m + 6) / 8 * (w - l - r), Y = (v) => 178 - (Math.log10(v) + 9) / 9 * 156;
    let grid = "", stairs = "";
    for (let m = -6; m <= 2; m++) grid += `<path class="grid" d="M${f(X(m))} 22V178"/>${m % 2 && w < 560 ? "" : `<text x="${f(X(m))}" y="196" text-anchor="middle">${power(m)}</text>`}`;
    for (const y of [-8, -6, -4, -2]) grid += `<path class="grid" d="M${l} ${f(Y(10 ** y))}H${w - r}"/><text x="${l - 8}" y="${f(Y(10 ** y) + 4)}" text-anchor="end">${power(y)}</text>`;
    for (let k = -20; k < 7; k++) {
      const a = Math.max(-6, Math.log10(2) * k), b = Math.min(2, Math.log10(2) * (k + 1));
      stairs += `${k === -20 ? "M" : "L"}${f(X(a))} ${f(Y(2 ** (k - 8)))}L${f(X(b))} ${f(Y(2 ** (k - 8)))}`;
    }
    let bins = "";
    for (let i = 1, every = (w - l - r) / 256 < 2.2 ? 4 : 1; i < 256; i++) if (i % every === 0) bins += `M${f(l + i / 256 * (w - l - r))} 262v${i % 64 ? i % 16 ? 14 : 20 : 28}`;
    box.innerHTML = `<svg width="${w}" height="452" role="img" aria-label="Bin width against the value, both scales logarithmic, and the bins around the chosen value">
      ${grid}<text x="${l}" y="13">${w < 480 ? "Bin width, scales logarithmic" : "Bin width against the value, both scales logarithmic"}</text>
      <path class="other" d="${stairs}"/><path class="own" id="w-step"/><path class="funnel" id="w-out"/><path class="now" id="w-down"/><circle id="w-dot" r="5"/>
      <text x="${l}" y="246" class="lead">One doubling, 256 bins</text>
      <path class="strip" d="M${l} 262H${w - r}V290H${l}Z"/><path class="bins" d="${bins}"/><rect id="w-here" class="solid" y="262" height="28"/>
      <text id="w-low" x="${l}" y="308"></text><text id="w-high" x="${w - r}" y="308" text-anchor="end"></text>
      <path class="funnel" id="w-in"/><g id="w-near"></g></svg>`;
    wide = { w, l, r, X, Y };
    drawWidth(shown);
  }
  function drawWidth(m) {
    const { w, l, r, X, Y } = wide, b = L.bin(m), k = Math.floor(Math.log2(b.value)), low = 2 ** k, part = (v) => l + (v / low - 1) * (w - l - r), at = b.low, W = w - l - r;
    const x0 = X(Math.max(-6, Math.log10(low))), x1 = X(Math.min(2, Math.log10(2 * low))), y = Y(2 ** (k - 8)), set = (id, d) => $(id).setAttribute("d", d);
    set("w-step", `M${f(x0)} ${f(y)}H${f(x1)}`);
    set("w-down", `M${f(X(m))} ${f(y)}V178`);
    set("w-out", `M${f(x0)} 200L${l} 260M${f(x1)} 200L${w - r} 260`);
    $("w-dot").setAttribute("cx", f(X(m)));
    $("w-dot").setAttribute("cy", f(y));
    $("w-here").setAttribute("x", part(at).toFixed(2));
    $("w-here").setAttribute("width", Math.max(2, part(b.high) - part(at)).toFixed(2));
    const short = (v) => Number(v.toPrecision(6)).toLocaleString("en-GB", { maximumFractionDigits: 12 });
    $("w-low").textContent = short(low);
    $("w-high").textContent = short(2 * low);
    // Seven real bins; at a doubling the ones on the left are half as wide.
    const first = L.edge(b.index - 3), last = L.edge(b.index + 4), near = (v) => l + (v - first) / (last - first) * W;
    set("w-in", `M${part(at).toFixed(1)} 292L${l} 340M${part(b.high).toFixed(1)} 292L${w - r} 340`);
    let out = `<path class="strip" d="M${l} 342H${w - r}V394H${l}Z"/><path class="fill" d="M${f(near(at))} 342H${f(near(b.high))}V394H${f(near(at))}Z"/>`;
    for (let i = -2; i < 4; i++) out += `<path class="edge" d="M${f(near(L.edge(b.index + i)))} 342v52"/>`;
    const a = near(at), z = near(b.high), v = Math.min(z, Math.max(a, near(b.value)));
    out += `<circle class="value" cx="${f(v)}" cy="368" r="6"/><path class="size" d="M${f(a)} 402v12M${f(z)} 402v12M${f(a)} 408H${f(z)}"/><text class="strong" x="${f((a + z) / 2)}" y="434" text-anchor="middle">Bin width ${b.texts.width}</text>`;
    $("w-near").innerHTML = out;
  }
  function glide(target) {
    cancelAnimationFrame(frame);
    if (calm.matches) { shown = target; return drawWidth(shown); }
    let last = performance.now();
    const step = (now) => {
      const part = 1 - Math.exp(-Math.min(50, now - last) / 45);
      last = now;
      shown = Math.abs(target - shown) < .002 ? target : shown + (target - shown) * part;
      drawWidth(shown);
      if (shown !== target) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }
  const slider = $("magnitude");
  function showWidth() {
    const { texts } = L.bin(slider.valueAsNumber);
    for (const id in texts) $(id).value = texts[id];
    glide(slider.valueAsNumber);
  }
  slider.addEventListener("input", showWidth);
  const figure = $("width-figure");
  const drag = (e) => {
    slider.value = Math.max(-6, Math.min(2, (e.clientX - figure.getBoundingClientRect().left - wide.l) / (wide.w - wide.l - wide.r) * 8 - 6));
    showWidth();
  };
  figure.addEventListener("pointerdown", (e) => { if (!e.button && e.offsetY < 210) { figure.setPointerCapture(e.pointerId); drag(e); } });
  figure.addEventListener("pointermove", (e) => { if (figure.hasPointerCapture(e.pointerId)) drag(e); });

  /* --- Four values in one bin --- */
  let view = "hybrid", binWide = 0;
  function frameBin() {
    const box = $("bin"), w = binWide = box.clientWidth, l = 24, r = 24, W = w - l - r, x = (p) => l + p / 100 * W;
    box.innerHTML = `<svg width="${w}" height="300">
      <path class="strip" d="M${l} 40H${w - r}V210H${l}Z"/><g id="quarters"><path class="fill" d="M${x(25)} 40H${x(50)}V210H${x(25)}ZM${x(75)} 40H${x(100)}V210H${x(75)}Z"/></g>
      <path class="grid" d="M${l} 125H${w - r}"/><path class="edge" d="M${l} 28V222M${w - r} 28V222"/>
      ${L.positions.original.map(([p]) => `<path class="origin" d="M${f(x(p))} 210v-14"/>`).join("")}
      ${L.positions.original.map((_, i) => `<circle class="value" id="v${i}" r="9"/>`).join("")}
      <text x="${l}" y="20">One bin</text><text x="${w - r}" y="20" text-anchor="end">Short marks: original values</text>
      <text class="strong" x="${l}" y="242">${L.edges[0]}</text><text class="strong" x="${w - r}" y="242" text-anchor="end">${L.edges[1]}</text>
      <g id="span"><path class="size" d="M0 -6V6M0 0H100M100 -6V6"/></g><text id="span-text" y="288" text-anchor="middle" x="${w / 2}"></text></svg>`;
    drawBin();
  }
  function drawBin() {
    const W = binWide - 48, at = L.positions[view];
    at.forEach(([x, y], i) => { $("v" + i).style.transform = `translate(${f(24 + x / 100 * W)}px,${f(40 + y / 100 * 170)}px)`; });
    $("quarters").style.opacity = view === "hybrid" ? 1 : 0;
    const xs = at.map((p) => p[0]), from = Math.min(...xs), span = Math.max(...xs) - from;
    $("span").style.transform = `translate(${f(24 + from / 100 * W)}px,266px) scaleX(${(span / 100 * W / 100).toFixed(4)})`;
    $("span-text").textContent = span ? `From the lowest to the highest value: ${span} % of the bin` : "No spread left: all four values are the same";
    $("positions-info").textContent = L.info[view];
    for (const b of $("positions").children) b.setAttribute("aria-pressed", b.value === view);
  }
  $("positions").addEventListener("click", (e) => { if (e.target.value) { view = e.target.value; drawBin(); } });

  /* --- 24 hours --- */
  const hours = $("hours"), SHAPE = [.12, .3, .62, .95, .8, .5, .28, .14];
  let step = 1;
  function frameHours() {
    const box = $("hour-blocks"), w = box.clientWidth, l = 24, r = 24, W = w - l - r, gap = w < 560 ? 2 : 5, one = (W + gap) / 24, c = one - gap;
    step = one;
    const cells = L.progress(24).blocks.map((_, i) => {
      const bars = SHAPE.map((v, k) => { const h = v * (.78 + .22 * Math.sin(i * 2.4 + k)) * 104; return `M${f(1.5 + k * (c - 3) / 8)} ${f(148 - h)}h${f(Math.max(.6, (c - 3) / 8 - .8))}V148h${f(-Math.max(.6, (c - 3) / 8 - .8))}z`; }).join("");
      const lines = Array.from({ length: Math.max(4, Math.floor(c / 3.5)) }, (_, k, all = Math.max(4, Math.floor(c / 3.5))) => `M${f((k + .5) * c / all)} 34V148`).join("");
      return `<g class="hour" data-i="${i}" transform="translate(${f(l + i * one)} 0)"><path class="cell" d="M0 34H${f(c)}V148H0Z"/>${i === 23 ? `<path class="ring" d="${lines}"/>` : `<path class="hist" d="${bars}"/>`}</g>`;
    }).join("");
    const ticks = [24, 18, 12, 6, 1].map((h) => { const i = 24 - h; return `<text x="${f(l + i * one + c / 2)}" y="168" text-anchor="${h === 24 ? "start" : h === 1 ? "end" : "middle"}"${h === 24 || h === 1 ? ` dx="${f(h === 1 ? c / 2 : -c / 2)}"` : ""}>${h === 1 ? "Now" : `${h} h`}</text>`; }).join("");
    box.innerHTML = `<svg width="${w}" height="330">
      <text x="${l}" y="20">Older hours: histograms</text><text x="${w - r}" y="20" text-anchor="end" class="strong">Newest hour: exact</text>${cells}${ticks}
      <text x="${l}" y="216" class="lead">Memory for one channel</text>
      <path class="track" d="M${l} 228h${W}v14h${-W}z"/><g id="used" class="used"><path d="M0 228h${W}v14h${-W}z"/></g><text class="strong" id="used-text" x="${l}" y="260"></text>
      <path class="track" d="M${l} 278h${W}v14h${-W}z"/><g id="full" class="full"><path d="M0 278h${W}v14h${-W}z"/></g><text id="full-text" x="${l}" y="310"></text></svg>`;
    drawHours();
  }
  function drawHours() {
    const n = hours.valueAsNumber, p = L.progress(n), all = L.progress(24).exact, kb = (v) => (v / 1000).toLocaleString("en-GB", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    $("hour-count").value = p.texts.hours;
    $("learned").value = p.texts.learned;
    $("older").value = p.texts.older;
    for (const g of $("hour-blocks").querySelectorAll(".hour")) g.classList.toggle("on", !!p.blocks[g.dataset.i]);
    $("used").style.transform = `translateX(24px) scaleX(${(p.bytes / all).toFixed(4)})`;
    $("full").style.transform = `translateX(24px) scaleX(${(p.exact / all).toFixed(4)})`;
    $("used-text").textContent = `Hybrid: at most ${kb(p.bytes)} kB`;
    $("full-text").textContent = `All values exact: ${kb(p.exact)} kB`;
  }
  hours.addEventListener("input", drawHours);
  const row = $("hour-blocks"), pick = (e) => { hours.value = 24 - Math.floor((e.clientX - row.getBoundingClientRect().left - 24) / step); drawHours(); };
  row.addEventListener("pointerdown", (e) => { if (!e.button && e.offsetY < 175) { row.setPointerCapture(e.pointerId); pick(e); } });
  row.addEventListener("pointermove", (e) => { if (row.hasPointerCapture(e.pointerId)) pick(e); });

  const sizes = new Map();
  const watch = new ResizeObserver((all) => { for (const { target } of all) if (sizes.get(target) !== target.clientWidth) { sizes.set(target, target.clientWidth); ({ "width-figure": frameWidth, bin: frameBin, "hour-blocks": frameHours })[target.id](); } });
  shown = slider.valueAsNumber;
  for (const id of ["width-figure", "bin", "hour-blocks"]) { const box = $(id); sizes.set(box, box.clientWidth); watch.observe(box); }
  frameWidth(); frameBin(); frameHours(); showWidth();
})();
