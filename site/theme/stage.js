"use strict";
/* Pictures of the board with the exact outline of every part: used by the landing page and the board overview.
   A layer holds one render, the same in full size for close views, and an SVG with the outlines from board-data.js.

   const show = BoardStage(scene, root)
   show.layer(name)               element of a view, made on the first call
   show.glow(name, refs, kind, delay)   everything around the parts becomes soft and darker, a little for "hover", more for "chosen"; [] ends it
   show.sharpen(name, cam)        lays the full picture over it when the camera needs more pixels than the picture has */
window.BoardStage = (scene, root = "") => {
  const layers = new Map(), NS = "http://www.w3.org/2000/svg", W = 16000, H = 10000;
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
  const NEAR = falloff(.04, .7, 12), FAR = falloff(.25, 2.4, 26);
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
    svg.innerHTML = Object.entries(view.shapes).sort((a, b) => size(b[1]) - size(a[1]))
      .map(([ref, [d]]) => `<path class="hit" data-ref="${ref}" d="${d}"/>`).join("");
    const lights = document.createElement("div");
    lights.className = "lights";
    layer.append(lights, svg);
    addEventListener("load", () => (window.requestIdleCallback || setTimeout)(() => blurred(view.file).catch(() => {})), { once: true });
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

  /* A light is one finished picture: blurred copies of the render with a hole around the parts. It is drawn once, so zooming
     and fading only move and mix textures. */
  const CW = 1600, CH = 1000, spare = document.createElement("canvas"), pictures = new Map(), free = [];
  spare.width = CW; spare.height = CH;
  const blurred = (file) => {
    if (!pictures.has(file)) pictures.set(file, Promise.all(["mild", "soft"].map(async (k) => { const i = new Image(); i.src = `${root}renders/${file}-${k}.webp`; await i.decode();
      return createImageBitmap(i).catch(() => i); })));    // decoded ahead, not at the first highlight
    return pictures.get(file);
  };
  function draw(canvas, view, refs, kind, [mild, soft], ground, dim) {
    const shape = new Path2D(refs.map((r) => view.shapes[r][0] + (view.pads[r] || "")).join("")), mm = 2 * Math.abs(view.mm);
    const sheet = (target, image, falls, shade) => {
      const c = target.getContext("2d");
      c.globalCompositeOperation = "source-over"; c.globalAlpha = 1;
      c.setTransform(1, 0, 0, 1, 0, 0); c.imageSmoothingQuality = "high";
      c.fillStyle = ground; c.fillRect(0, 0, CW, CH);
      c.drawImage(image, 0, 0, CW, CH);
      if (shade) { c.globalAlpha = kind === "hover" ? .6 : 1; c.fillStyle = dim; c.fillRect(0, 0, CW, CH); }
      c.setTransform(CW / W, 0, 0, CH / H, 0, 0);
      c.globalCompositeOperation = "destination-out"; c.lineJoin = "round"; c.fillStyle = c.strokeStyle = "#000";
      for (const [wide, share] of falls) { c.globalAlpha = share; c.lineWidth = wide * mm; c.stroke(shape); }
      c.globalAlpha = 1; c.fill(shape);
    };
    sheet(canvas, mild, NEAR, false);
    sheet(spare, soft, FAR, true);
    const c = canvas.getContext("2d");
    c.setTransform(1, 0, 0, 1, 0, 0); c.globalCompositeOperation = "source-over";
    c.drawImage(spare, 0, 0);
  }
  /* There is one light at a time. The new picture comes up exactly as fast as the old one goes (site.css adds the two), so
     nothing lies double in between. A delay holds the change back until the pointer rests on a part. */
  let want = "", timer = 0, last = null;
  const drop = (g) => { g.dataset.off = 1; g.classList.remove("on"); setTimeout(() => { g.remove(); if (free.length < 2) free.push(g); }, 480); };
  show.glow = (name, refs, kind, delay = 0) => {
    const layer = layers.get(name), view = BOARD.views[name];
    clearTimeout(timer);
    if (!layer || !view) { want = ""; return; }
    const found = refs.filter((r) => view.shapes[r]), key = found.length ? [name, kind, ...found].join(" ") : name;
    if (delay) { timer = setTimeout(() => light(layer, view, found, kind, key), delay); return; }
    light(layer, view, found, kind, key);
  };
  async function light(layer, view, found, kind, key) {
    const box = layer.querySelector(".lights"), old = [...box.children].filter((g) => !g.dataset.off);
    want = key; last = [layer, view, found, kind, key];
    if (old.some((g) => g.dataset.key === key)) return;
    if (!found.length) return old.forEach(drop);
    // Not before the sharp picture is there: the hole must never show an empty place.
    let images;
    try { [images] = await Promise.all([blurred(view.file), layer.querySelector("picture img").decode()]); } catch (e) { return; }
    if (want !== key) return;
    const g = free.pop() || document.createElement("canvas"), look = getComputedStyle(box);
    if (g.width !== CW) { g.width = CW; g.height = CH; }
    delete g.dataset.off;
    g.dataset.key = key; g.className = "light " + kind;
    draw(g, view, found, kind, images, look.backgroundColor, look.color);
    const before = [...box.children].filter((o) => !o.dataset.off);
    box.append(g);
    g.getBoundingClientRect();
    g.classList.add("on");
    before.forEach(drop);
    if (before.length) { box.classList.add("mix"); clearTimeout(box.timer); box.timer = setTimeout(() => box.classList.remove("mix"), 480); }
  }
  const repaint = () => { for (const g of scene.querySelectorAll(".light")) { g.dataset.off = 1; g.remove(); } if (last) light(...last); };
  new MutationObserver(repaint).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", repaint);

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
