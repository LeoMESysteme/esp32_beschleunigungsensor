"use strict";
/* Pictures of the board with the exact outline of every part: used by the landing page and the board overview.
   A layer holds one render, the same in full size for close views, and an SVG with the outlines from board-data.js.

   const show = BoardStage(scene, root)
   show.layer(name)               element of a view, made on the first call
   show.glow(name, refs, kind)    everything around the parts becomes soft and darker, a little for "hover", more for "chosen"; [] ends it
   show.sharpen(name, cam)        lays the full picture over it when the camera needs more pixels than the picture has */
window.BoardStage = (scene, root = "") => {
  const layers = new Map(), NS = "http://www.w3.org/2000/svg", W = 16000, H = 10000;
  let count = 0;
  /* Falloff of the sharp area as with a lens: a light blur starts right beside the part, the strong one and the shade grow
     further out. Rings of growing strokes, [distance from the part in mm, what the ring takes away], from outside to inside. */
  const falloff = (inner, outer, count) => {
    let left = 1;
    return Array.from({ length: count }, (_, i) => {
      const t = (i + 1) / (count + 1), open = 1 - t * t * (3 - 2 * t), share = 1 - open / left;
      left = open;
      return [outer - (outer - inner) * i / (count - 1), share.toFixed(3)];
    });
  };
  const NEAR = falloff(.04, .7, 12), FAR = falloff(.25, 2.4, 34);
  const FRAME = `M0 0H${W}V${H}H0z`;
  const set = (file, kind) => `${root}renders/${file}-900.${kind} 900w, ${root}renders/${file}-1800.${kind} 1800w`;
  const sizes = "(min-width: 1100px) 70vw, 100vw";

  function picture(file, alt) {
    const p = document.createElement("picture"), img = new Image(1800, 1125), src = document.createElement("source");
    src.type = "image/avif"; src.sizes = sizes; src.srcset = set(file, "avif");
    img.alt = alt; img.sizes = sizes; img.srcset = set(file, "webp"); img.decoding = "async";
    p.append(src, img);
    img.src = `${root}renders/${file}-1800.webp`;
    return p;
  }
  function outlines(layer, view) {
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.setAttribute("class", "outlines");
    svg.setAttribute("aria-hidden", "true");
    const size = ([, l, t, r, b]) => (r - l) * (b - t);
    // Small parts last, so that they win over the large ones beneath.
    svg.innerHTML = "<g class='lights'></g>" + Object.entries(view.shapes).sort((a, b) => size(b[1]) - size(a[1]))
      .map(([ref, [d]]) => `<path class="hit" data-ref="${ref}" d="${d}"/>`).join("");
    layer.append(svg);
    for (const kind of ["mild", "soft"]) new Image().src = `${root}renders/${view.file}-${kind}.webp`;
  }
  function make(name) {
    const view = BOARD.views[name], still = !view && BOARD.scenes[+name.slice(5)], layer = document.createElement("div");
    layer.className = "layer";
    layer.append(picture((view || still).file, (view || still).alt || still.text));
    if (view) outlines(layer, view);
    return layer;
  }
  const show = { layers };
  show.adopt = (name, layer) => {
    // Labels come with the picture, not before it.
    const img = layer.querySelector("img"), ready = () => layer.classList.remove("late");
    if (!img.complete) { layer.classList.add("late"); img.addEventListener("load", ready, { once: true }); img.addEventListener("error", ready, { once: true }); }
    outlines(layer, BOARD.views[name]); layers.set(name, layer); return layer; };
  show.layer = (name) => { if (!layers.has(name)) layers.set(name, make(name)); return layers.get(name); };

  /* A new light fades in over the old one, which fades out. */
  show.glow = (name, refs, kind) => {
    const layer = layers.get(name), view = BOARD.views[name];
    if (!layer || !view) return;
    const box = layer.querySelector(".lights"), found = refs.filter((r) => view.shapes[r]), key = kind + found.join(" ");
    const old = [...box.children].filter((g) => g.dataset.kind === kind && !g.dataset.off);
    if (old.some((g) => g.dataset.key === key)) return;
    for (const g of old) {
      g.dataset.off = 1; g.classList.remove("on");
      setTimeout(() => g.remove(), 520);
    }
    if (!found.length) return;
    // The soft picture has a hole around the parts and their pads: a little more than the part, with a gradual edge.
    const d = found.map((r) => view.shapes[r][0] + (view.pads[r] || "")).join(""), g = document.createElementNS(NS, "g"), id = `hole${++count}`;
    g.dataset.kind = kind; g.dataset.key = key;
    g.setAttribute("class", "light " + kind);
    const part = (name, falls, file, more = "") => `<mask id="${id}${name}" maskUnits="userSpaceOnUse" x="0" y="0" width="${W}" height="${H}"><path d="${FRAME}" fill="#fff"/><g stroke="#000" stroke-linejoin="round">${
      falls.map(([wide, share]) => `<path d="${d}" stroke-width="${Math.round(2 * wide * Math.abs(view.mm))}" stroke-opacity="${share}"/>`).join("")}<path d="${d}" fill="#000"/></g></mask>
      <g mask="url(#${id}${name})"><path class="ground" d="${FRAME}"/><image href="${root}renders/${view.file}-${file}.webp" width="${W}" height="${H}" preserveAspectRatio="none"/>${more}</g>`;
    g.innerHTML = part("a", NEAR, "mild") + part("b", FAR, "soft", `<path class="dim" d="${FRAME}"/>`);
    box.append(g);
    // Not before the sharp picture and the soft one are there: the hole must never show an empty place.
    const on = () => { if (!g.dataset.off) { g.getBoundingClientRect(); g.classList.add("on"); } };
    const later = ["mild", "soft"].map((k) => Object.assign(new Image(), { src: `${root}renders/${view.file}-${k}.webp` }));
    Promise.all([layer.querySelector("picture img"), ...later].map((i) => i.decode())).then(on, on);
  };
  /* Box around parts in 0..1 of the scene: left, top, width, height. */
  show.box = (name, refs) => {
    const b = refs.map((r) => BOARD.views[name].shapes[r]).filter(Boolean);
    if (!b.length) return null;
    const l = Math.min(...b.map((s) => s[1])), t = Math.min(...b.map((s) => s[2])), r = Math.max(...b.map((s) => s[3])), q = Math.max(...b.map((s) => s[4]));
    return [l / W, t / H, (r - l) / W, (q - t) / H];
  };
  show.sharpen = (name, cam) => {
    const file = (BOARD.views[name] || BOARD.scenes[+name.slice(5)] || {}).file, layer = layers.get(name);
    if (!file || !layer || layer.dataset.sharp || scene.offsetWidth * cam.goal.z * Math.min(2, devicePixelRatio) < 2100) return;
    layer.dataset.sharp = 1;
    const img = new Image();
    img.className = "sharp"; img.alt = "";
    img.src = `${root}renders/${file}.avif`;
    img.decode().then(() => { layer.querySelector("picture").after(img); img.getBoundingClientRect(); img.classList.add("on"); }, () => {});
  };
  return show;
};
