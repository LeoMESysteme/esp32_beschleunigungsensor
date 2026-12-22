"use strict";
/* Pictures of the board with the exact outline of every part: used by the landing page and the board overview.
   A layer holds one render, the same in full size for close views, and an SVG with the outlines from board-data.js.

   const show = BoardStage(scene, root)
   show.layer(name)               element of a view, made on the first call
   show.glow(name, refs, kind, delay)   everything around the parts becomes soft and darker, a little for "hover", more for "chosen"; [] ends it
   show.warm(name)                draws ahead what the first light of a view needs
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
  const NEAR = falloff(.04, .7, 12), FAR = falloff(.25, 2.4, 26), PAD = .4;      // around a single pad the rings are smaller
  const set = (file, kind) => (kind === "avif" ? [900, 1800, 2700, 3600] : [900, 1800]).filter((w) => w <= px(file)).map((w) => `${root}renders/${file}-${w}.${kind} ${w}w`).join();
  const px = (file) => [...Object.values(BOARD.views), ...BOARD.scenes].find((v) => v.file === file).px;      // width of the full picture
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
    const lights = document.createElement("div"), patches = document.createElement("div");
    lights.className = "lights"; patches.className = "patches";
    lights.append(patches);
    lights.veil = canvas(FW, FH, "ground");
    dark(lights);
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

  /* Shape of a part ("R15", the outline with its pads) or of one pad ("R15:0", place in the pad list of the part). */
  const PATHS = new Map(), NUMBERS = /M(-?\d+) (-?\d+)l([^z]*)z/g;
  show.shape = (name, id) => {
    const key = name + " " + id;
    if (PATHS.has(key)) return PATHS.get(key);
    const view = BOARD.views[name], [ref, pad] = id.split(":"), known = view.shapes[ref];
    let found = null;
    if (pad === undefined) found = known && { d: known[0] + (ref === "U1" ? "" : view.pads[ref] || ""), box: known.slice(1) };     // the pads of the module lie on it
    else {
      const d = (view.pads[ref] || known && known[0] || "").split("z")[pad];
      if (d) {
        let l = Infinity, t = Infinity, r = -Infinity, b = -Infinity;
        for (const [, x0, y0, rest] of (d + "z").matchAll(NUMBERS)) {
          let x = +x0, y = +y0;
          const n = rest.split(" ");
          for (let i = -2; i < n.length; i += 2) { if (i >= 0) { x += +n[i]; y += +n[i + 1]; } l = Math.min(l, x); r = Math.max(r, x); t = Math.min(t, y); b = Math.max(b, y); }
        }
        found = { d: d + "z", box: [l, t, r, b], pad: true };
      }
    }
    PATHS.set(key, found);
    return found;
  };

  /* A light has two pieces. The ground is the whole picture, soft and shaded, drawn once per view and opaque, so nothing below it
     has to be painted. The patch is a small picture of the region around the parts, sharp in the middle and transparent at its
     rim. Zooming only moves these two; a new choice only draws a new patch. */
  const CW = 1600, CH = 1000, grounds = new Map(), pictures = new Map();
  const canvas = (w, h, cls = "") => { const c = document.createElement("canvas"); c.width = w; c.height = h; c.className = cls; return c; };
  const blurred = (file) => {
    if (!pictures.has(file)) pictures.set(file, Promise.all(["mild", "soft"].map(async (k) => { const i = new Image(); i.src = `${root}renders/${file}-${k}.webp`; await i.decode();
      return createImageBitmap(i).catch(() => i); })));    // decoded ahead, not at the first highlight
    return pictures.get(file);
  };
  const HOVER = .8;                    // share of the light under the pointer, a chosen part has all of it
  const colours = (layer) => [getComputedStyle(layer).backgroundColor, getComputedStyle(layer.querySelector(".lights")).color];     // ground and shade, from site.css
  function groundOf(name, layer, kind, soft) {
    const key = name + " " + kind;
    let g = grounds.get(key);
    grounds.delete(key);
    if (!g) {
      const [ground, dim] = colours(layer);
      g = canvas(CW, CH, "ground");
      const c = g.getContext("2d", { alpha: false });
      c.imageSmoothingQuality = "high";
      c.fillStyle = ground; c.fillRect(0, 0, CW, CH);
      const sheet = canvas(CW, CH), s = sheet.getContext("2d");
      s.imageSmoothingQuality = "high";
      s.drawImage(soft, 0, 0, CW, CH);
      s.globalCompositeOperation = "source-atop";                          // the free area keeps the colour of the page
      s.fillStyle = dim; s.globalAlpha = kind === "hover" ? .6 : 1; s.fillRect(0, 0, CW, CH);
      c.drawImage(sheet, 0, 0);
      if (kind === "hover") {
        const full = canvas(CW, CH), f = full.getContext("2d");
        f.fillStyle = ground; f.fillRect(0, 0, CW, CH);
        f.drawImage(layer.querySelector("picture img"), 0, 0, CW, CH);
        c.globalAlpha = 1 - HOVER; c.drawImage(full, 0, 0);
      }
    }
    if (!g.small) { g.small = canvas(FW, FH); const c = g.small.getContext("2d", { alpha: false }); c.imageSmoothingQuality = "high"; c.drawImage(g, 0, 0, FW, FH); }
    grounds.set(key, g);
    for (const [k, old] of grounds) if (grounds.size > 5 && !old.parentNode && !old.share) grounds.delete(k);
    return g;
  }
  /* Draws the grounds of a view while nothing else happens. */
  const idle = window.requestIdleCallback || setTimeout;
  show.warm = (name) => { const layer = layers.get(name), view = BOARD.views[name];
    if (view) blurred(view.file).then(([, soft]) => { for (const kind of ["hover", "chosen"]) idle(() => { if (layer.parentNode && layer.querySelector("picture img").complete) groundOf(name, layer, kind, soft); }); }, () => {}); };
  /* The region around the shapes and the width of the whole picture in its pixels: as many as the screen shows at this zoom, as
     long as the picture has them and the drawing stays short. */
  function plan(name, layer, shapes, budget) {
    const mm = Math.abs(BOARD.views[name].mm), GRID = W / 100, sharp = layer.querySelector(".sharp.on");
    const reach = mm * (shapes.some((s) => !s.pad) ? FAR[0][0] : FAR[0][0] * PAD) + 20;
    const edge = (i, f, sign, most) => Math.max(0, Math.min(most, Math[sign > 0 ? "ceil" : "floor"]((f(...shapes.map((s) => s.box[i])) + sign * reach) / GRID) * GRID));
    const l = edge(0, Math.min, -1, W), t = edge(1, Math.min, -1, H), w = edge(2, Math.max, 1, W) - l, h = edge(3, Math.max, 1, H) - t;
    const wide = Math.min(Math.max(1600, show.zoom * scene.offsetWidth * devicePixelRatio), sharp ? px(BOARD.views[name].file) : 1800, Math.sqrt(budget * W * W / (w * h)));
    return { l, t, w, h, wide, mm, img: wide > 1800 ? sharp : layer.querySelector("picture img") };
  }
  /* Returns the finished patch and in it one without the light blur, with which a light comes and goes: it equals the picture. */
  function patchOf(layer, shapes, kind, mild, { l, t, w, h, wide, mm, img }) {
    const k = wide / W, pw = Math.round(w * k), ph = Math.round(h * k), [ground] = colours(layer);
    const paths = [[shapes.filter((s) => !s.pad), 1], [shapes.filter((s) => s.pad), PAD]].filter(([s]) => s.length).map(([s, size]) => [new Path2D(s.map((x) => x.d).join("")), size]);
    const place = (c, q = 1) => { c.setTransform(k * q, 0, 0, k * q, -l * k * q, -t * k * q); c.lineJoin = "round"; c.imageSmoothingQuality = wide > 2400 ? "low" : "high"; };
    const rings = (c, falls) => { for (const [path, size] of paths) { for (const [far, share] of falls) { c.globalAlpha = share; c.lineWidth = 2 * far * size * mm; c.stroke(path); } c.globalAlpha = 1; c.fill(path); } };
    const mask = canvas(Math.ceil(pw / 2), Math.ceil(ph / 2)), m = mask.getContext("2d");      // it is smooth, half the size is enough
    place(m, .5); rings(m, FAR);
    const sheet = (image) => {
      const g = canvas(pw, ph, "patch"), c = g.getContext("2d");
      place(c); c.fillStyle = ground; c.fillRect(l, t, w, h); c.drawImage(image, 0, 0, W, H);
      return [g, c];
    };
    const cut = (g, c) => {
      c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = "destination-in"; c.imageSmoothingQuality = "low";
      c.drawImage(mask, 0, 0, mask.width * 2, mask.height * 2);
      g.style.transform = `translate(${l / W * 100}%,${t / H * 100}%) scale(${w / W},${h / H})`;
      return g;
    };
    const [clean, c] = sheet(img), [g, p] = sheet(img), [near, n] = sheet(mild);
    n.globalCompositeOperation = "destination-out"; rings(n, NEAR);
    p.setTransform(1, 0, 0, 1, 0, 0); p.globalAlpha = kind === "hover" ? HOVER : 1; p.drawImage(near, 0, 0);
    cut(clean, c); cut(g, p);
    g.clean = clean; g.wide = wide;
    return g;
  }

  /* There is one light at a time. A change gives every patch and ground a share, and at any moment the shares of the patches add
     up to one, so nothing lies double in between. The ground fades in a canvas of its own: transparent canvases are cheap for a
     browser without a graphics card, a style with opacity on the whole picture is not. */
  const FADE = 460, FW = 960, FH = 600, calm = matchMedia("(prefers-reduced-motion: reduce)");
  show.zoom = 1;                       // where the camera goes
  let want = "", timer = 0, last = null;
  function paint(box, e) {
    const c = box.veil.getContext("2d");
    let first = true;
    for (const el of box.lastElementChild.children) el.style.opacity = el.share = el.from + (el.to - el.from) * e;
    if (!box.veil.parentNode) return;
    for (const g of box.grounds) {
      g.share = g.from + (g.to - g.from) * e;
      c.globalCompositeOperation = first ? "copy" : "lighter"; c.globalAlpha = g.share; c.drawImage(g.small, 0, 0);
      first = false;
    }
  }
  function step(box, now) {
    box.begin ||= now - 8;
    const t = calm.matches ? 1 : Math.min(1, (now - box.begin) / FADE), patches = box.lastElementChild;
    paint(box, 1 - (1 - t * t) ** 5);
    if (t < 1) { box.frame = requestAnimationFrame((n) => step(box, n)); return; }
    box.frame = 0;
    for (const el of [...patches.children]) if (!el.to || !box.kind) el.remove();
    patches.classList.remove("mix");
    box.grounds = box.grounds.filter((g) => { if (!g.to) g.remove(); return g.to; });
    if (box.grounds[0]) patches.before(box.grounds[0]);
    box.veil.remove();
    refine();
  }
  function change(box, next, ground) {
    const patches = box.lastElementChild;
    if (!patches.children.length) { next.clean.share = 1; patches.append(next.clean); }
    if (next.parentNode !== patches) { next.share = 0; patches.append(next); }
    if (ground && !box.grounds.includes(ground)) { ground.share = 0; box.grounds.push(ground); }
    // What is almost gone goes now, so that quick movements leave no pile; its rest goes to the strongest one.
    const strong = [...patches.children].reduce((a, b) => b.share > a.share ? b : a);
    for (const el of [...patches.children]) if (el !== next && el !== strong && el.share < .04) { strong.share += el.share; el.remove(); }
    for (const el of patches.children) { el.from = el.share; el.to = +(el === next); }
    for (const g of box.grounds) { g.from = g.share; g.to = +(g === ground); }
    patches.classList.add("mix");
    if (!box.veil.parentNode && box.grounds.some((g) => g.from !== g.to)) patches.before(box.veil);
    box.kind = ground; box.now = next; box.begin = 0;
    paint(box, 0);
    if (box.veil.parentNode) for (const g of box.grounds) g.remove();      // the veil shows it now
    if (!box.frame) box.frame = requestAnimationFrame((n) => step(box, n));
  }
  show.glow = (name, refs, kind, delay = 0) => {
    const layer = layers.get(name);
    clearTimeout(timer);
    if (!layer || !BOARD.views[name]) { want = ""; last = null; return; }
    const ids = refs.filter((r) => show.shape(name, r)), args = [name, layer, ids, kind, ids.length ? [name, kind, ...ids].join(" ") : name];
    // The delay holds the change back until the pointer rests on a part.
    if (delay) timer = setTimeout(() => light(...args), delay); else light(...args);
  };
  async function light(name, layer, ids, kind, key, budget = 1.7e6) {
    const box = layer.querySelector(".lights"), shapes = ids.map((id) => show.shape(name, id));
    want = key; last = [name, layer, ids, kind, key];
    if (!ids.length) { if (box.kind) change(box, box.now.clean, null); return; }
    if (box.kind && box.now.dataset.key === key && box.now.wide * 1.25 > plan(name, layer, shapes, budget).wide) return;
    // Not before the sharp picture is there: a patch must never show an empty place.
    let images;
    try { [images] = await Promise.all([blurred(BOARD.views[name].file), layer.querySelector("picture img").decode()]); } catch (e) { return; }
    // The picture under the click comes first, the drawing in the next frame.
    await new Promise((done) => requestAnimationFrame(() => setTimeout(done)));
    if (want !== key) return;
    const next = patchOf(layer, shapes, kind, images[0], plan(name, layer, shapes, budget));
    next.dataset.key = key;
    change(box, next, groundOf(name, layer, kind, images[1]));
  }
  /* At rest a large patch gets the pixels it went without during the movement. */
  const refine = () => { if (last && last[2].length && !scene.style.willChange) light(...last, 6e6); };
  function dark(box) {
    cancelAnimationFrame(box.frame);
    Object.assign(box, { frame: 0, kind: null, now: null, grounds: [] });
    box.replaceChildren(box.lastElementChild);
    box.lastElementChild.replaceChildren();
  }
  const repaint = () => {
    grounds.clear();
    for (const layer of layers.values()) if (layer.querySelector(".lights")) dark(layer.querySelector(".lights"));
    if (last) light(...last);
  };
  new MutationObserver(repaint).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", repaint);

  /* Box around parts in 0..1 of the scene: left, top, width, height. */
  show.box = (name, refs) => {
    const b = refs.map((r) => show.shape(name, r)).filter(Boolean).map((s) => s.box);
    if (!b.length) return null;
    const l = Math.min(...b.map((s) => s[0])), t = Math.min(...b.map((s) => s[1])), r = Math.max(...b.map((s) => s[2])), q = Math.max(...b.map((s) => s[3]));
    return [l / W, t / H, (r - l) / W, (q - t) / H];
  };
  show.sharpen = (name, cam) => {
    show.zoom = cam.goal.z;
    refine();
    const file = (BOARD.views[name] || BOARD.scenes[+name.slice(5)] || {}).file, layer = layers.get(name);
    if (!file || !layer || layer.dataset.sharp || scene.offsetWidth * cam.goal.z * Math.min(2, devicePixelRatio) < 2100) return;
    layer.dataset.sharp = 1;
    const img = new Image();
    img.className = "sharp"; img.alt = "";
    img.src = `${root}renders/${file}.avif`;
    img.decode().then(() => { layer.querySelector("picture").after(img); if (!layer.querySelector(".lights")?.kind) img.getBoundingClientRect(); img.classList.add("on"); setTimeout(refine, 260); }, () => {});
  };
  return show;
};
