/* Places of the labels around the render, in the 1600 × 1000 grid of overview.svg: label corner, side it grows to, and the
   corners of its line. The line ends at the pin, whose position comes from the 3D scene. */
window.LABELS = {
  P2: { at: [628, 196], grow: "left", via: [[640, 214], [640, null]] },
  P1: { at: [962, 196], grow: "right", via: [[974, 214], [974, null]] },
  XIAO: { at: [1112, 196], grow: "right", via: [[1124, 214], [1124, null]] },
  P4: { at: [236, 430], grow: "left", via: [[200, 448], [200, null]] },
  USB: { at: [1360, null], grow: "right", via: [[1350, null]] },
  ANT: { at: [430, 846], grow: "right", via: [[444, 822], [444, 800], [null, 800]] },
  P5: { at: [680, 846], grow: "right", via: [[null, 822]] },
  U12: { at: [920, 846], grow: "right", via: [[934, 822], [934, 800], [null, 800]] },
  U3: { at: [1200, 846], grow: "right", via: [[1214, 822], [1214, 800], [null, 800]] },
};
/* Finds parts and nets by everything that is written on the page: reference, name of the connection, value and net.
   refs: [id, text to show, reference on the board], nets: names, both with the best match first; netFirst: a net fits better. */
window.BoardSearch = (board, query) => {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  // 0 the whole text, 1 its beginning, 2 the beginning of a word, 3 inside
  const rank = (text, w) => { const t = text.toLowerCase(), at = t.indexOf(w); return at < 0 ? Infinity : t === w ? 0 : !at ? 1 : t.split(/[^a-z0-9.]+/).some((p) => p.startsWith(w)) ? 2 : 3; };
  const score = (texts) => words.reduce((sum, w) => sum + Math.min(...texts.map(([t, less]) => rank(t, w) + less)), 0);
  const of = new Map(board.items.flatMap((i) => i.with.map((w) => [w, i]))), row = (id, name, value, ref) => {
    const byName = score([[ref, 0], [id, 0], [name, 0]]), all = score([[ref, 0], [id, 0], [name, 0], [value, 1]]);
    return { id, ref, all, text: id === "USB" ? "Bench supply and data" : name && (byName < Infinity || !value) ? name : value || name };
  };
  const rows = [...board.items.filter((i) => !i.with.some((w) => board.parts[w])).map((i) => row(i.id, i.id === "USB" ? "USB-C bench supply and data" : i.name, "", i.id)),
    ...Object.entries(board.parts).map(([ref, p]) => row(of.get(ref)?.id || ref, of.get(ref)?.name || "", p.value, ref))]
    .filter((r) => r.all < Infinity).sort((a, b) => a.all - b.all || a.id.localeCompare(b.id, "en", { numeric: true }));
  const nets = [...new Set(Object.values(board.parts).flatMap((p) => p.pads.map((x) => x[1])))].filter(Boolean).map((n) => [n, score([[n, 0]])])
    .filter((n) => n[1] < Infinity).sort((a, b) => a[1] - b[1] || a[0].length - b[0].length || a[0].localeCompare(b[0], "en", { numeric: true })).slice(0, 12);
  return { refs: rows.map((r) => [r.id, r.text, r.ref]), nets: nets.map((n) => n[0]), netFirst: !!nets.length && (!rows.length || nets[0][1] < rows[0].all) };
};
/* Moves the text of every pin to its label place and draws the lines. */
window.placeLabels = (scene) => {
  let out = "";
  const w = scene.offsetWidth / 1600;
  scene.style.setProperty("--k", Math.min(1, Math.max(.78, w / .62)).toFixed(3));
  for (const pin of scene.querySelectorAll(".pin")) {
    const place = LABELS[pin.dataset.id], x = parseFloat(pin.style.left) * 16, y = parseFloat(pin.style.top) * 10;
    let tag = pin.querySelector(".tag");
    if (!tag) {
      tag = document.createElement("span");
      tag.className = "tag";
      tag.append(...pin.childNodes);
      pin.append(tag);
    }
    if (!place) { pin.classList.add("quiet"); continue; }
    const lx = (place.at[0] - x) * w + 13, ly = ((place.at[1] ?? y) - y) * w - 1;
    tag.style.top = ly + "px";
    if (place.grow === "right") tag.style.left = lx + "px"; else tag.style.right = 26 - lx + "px";
    const pts = [...place.via.map(([a, b]) => [a ?? x, b ?? y]), [x, y]];
    // Stop at the ring of the pin.
    const [px, py] = pts[pts.length - 2], d = Math.hypot(x - px, y - py) || 1, gap = 7 / w;
    pts[pts.length - 1] = [x - (x - px) / d * gap, y - (y - py) / d * gap];
    const path = "M" + pts.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L");
    out += `<g data-id="${pin.dataset.id}"><path class="under" d="${path}"/><path d="${path}"/></g>`;
  }
  scene.querySelector(".leaders").innerHTML = out;
};
