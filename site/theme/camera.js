"use strict";
/* Zoom and pan for the board views and the copper layers.

   const cam = Camera(stage, scene, { max: 12, moved(cam, settled) {} })
   stage   clips and takes the input, scene   is moved with a CSS transform and gets --z for things that keep their size
           (set when a movement ends).
   cam.x, cam.y, cam.z            place now; x and y in stage pixels, z = 1 shows the whole scene
   cam.to(x, y, z, ms)            fly there, cam.show(l, t, w, h, fill) fits a box given in 0..1 of the scene, cam.home()
   cam.by(factor, clientX, clientY)
   max    largest zoom, or a function that gives it: no closer than the picture has pixels for; cam.most() is its value now
   home   middle and zoom of the first view, [.5, .5, 1] by default; cam.settle() ends a movement at once

   Wheel, pinch, drag, double click, and the keys + - 0 and the arrows when the stage has the focus. A page scroll that runs over
   the stage stays a page scroll, and so does the wheel towards "smaller" when everything is already visible. */
window.Camera = (stage, scene, { max = 8, moved = () => {}, home = () => [.5, .5, 1] } = {}) => {
  const calm = matchMedia("(prefers-reduced-motion: reduce)"), fingers = new Map();
  const cam = { x: 0, y: 0, z: 1, goal: { x: 0, y: 0, z: 1 } };
  let size = 1, frame = 0, last = 0, flight = null, W = 1, H = 1;

  cam.most = () => typeof max === "function" ? max() : max;
  const limit = (x, y, z) => ({ z, x: Math.min(0, Math.max(W - W * z, x)), y: Math.min(0, Math.max(H - H * z, y)) });
  function paint(settled) {
    scene.style.transform = cam.z === 1 ? "" : `translate(${cam.x}px,${cam.y}px) scale(${cam.z})`;
    // Things that keep their size get the new zoom at rest; on the way out they need it from the start, as they come back then.
    if (settled || (cam.goal.z <= cam.homeZ() * 1.001 && size !== cam.goal.z)) {
      const now = settled ? cam.z : cam.goal.z;
      if (size !== now) scene.style.setProperty("--z", size = now);
    }
    // While it moves the picture is a texture; at rest the browser draws it again at full sharpness.
    scene.style.willChange = settled ? "" : "transform";
    stage.classList.toggle("near", cam.goal.z > cam.homeZ() * 1.001);
    moved(cam, settled);
  }
  function step(now) {
    const dt = Math.min(50, now - last), g = cam.goal;
    last = now;
    let part;
    if (flight) {
      const t = Math.min(1, (now - flight.start) / flight.ms), e = 1 - (1 - t) ** 4, f = flight.from;
      cam.x = f.x + (g.x - f.x) * e; cam.y = f.y + (g.y - f.y) * e; cam.z = f.z + (g.z - f.z) * e;
      part = t === 1 ? 1 : 0;
      if (part) flight = null;
    } else {
      // One share for x, y and z keeps the point under the pointer where it is.
      part = 1 - Math.exp(-dt / 70);
      cam.x += (g.x - cam.x) * part; cam.y += (g.y - cam.y) * part; cam.z += (g.z - cam.z) * part;
      part = Math.abs(g.x - cam.x) + Math.abs(g.y - cam.y) < .3 && Math.abs(g.z / cam.z - 1) < .0008 ? 1 : 0;
    }
    if (part) Object.assign(cam, g);
    frame = part ? 0 : requestAnimationFrame(step);
    paint(!!part);
  }
  function run() {
    if (calm.matches) { flight = null; Object.assign(cam, cam.goal); cancelAnimationFrame(frame); frame = 0; return paint(true); }
    if (!frame) { last = performance.now(); frame = requestAnimationFrame(step); }
  }
  cam.to = (x, y, z, ms = 480) => {
    cam.goal = limit(x, y, Math.min(cam.most(), Math.max(1, z)));
    flight = ms ? { from: { x: cam.x, y: cam.y, z: cam.z }, start: performance.now(), ms } : null;
    run();
  };
  cam.show = (l, t, w, h, fill = .5, ms) => {
    const z = Math.min(cam.most(), Math.max(1, Math.min(fill / w, fill / h)));
    cam.to(W / 2 - (l + w / 2) * W * z, H / 2 - (t + h / 2) * H * z, z, ms);
  };
  cam.homeZ = () => home()[2];
  cam.home = (ms) => { const [u, v, z] = home(); cam.to(W * (.5 - u * z), H * (.5 - v * z), z, ms); };
  cam.settle = () => { flight = null; cancelAnimationFrame(frame); frame = 0; Object.assign(cam, cam.goal); paint(true); };
  cam.by = (factor, cx, cy, ms = 0) => {
    const b = stage.getBoundingClientRect(), g = cam.goal, z = Math.min(cam.most(), Math.max(1, g.z * factor));
    const px = cx === undefined ? W / 2 : cx - b.left, py = cy === undefined ? H / 2 : cy - b.top;
    cam.to(px - (px - g.x) * z / g.z, py - (py - g.y) * z / g.z, z, ms);
  };
  /* Place of a pointer in 0..1 of the scene. */
  cam.at = (cx, cy) => {
    const b = stage.getBoundingClientRect();
    return [(cx - b.left - cam.x) / cam.z / W, (cy - b.top - cam.y) / cam.z / H];
  };

  let mode = "", since = 0;                                  // what the wheel does until it rests for a moment
  addEventListener("wheel", (e) => { if (!stage.contains(e.target)) { mode = "page"; since = e.timeStamp; } }, { passive: true });
  stage.addEventListener("wheel", (e) => {
    const rested = e.timeStamp - since > 220;
    since = e.timeStamp;
    if (rested || !mode) mode = e.ctrlKey || e.deltaY < 0 || cam.goal.z > cam.homeZ() * 1.001 ? "zoom" : "page";
    if (mode === "page" && !e.ctrlKey) return;
    e.preventDefault();
    const d = e.deltaY * (e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? 400 : 1);
    cam.by(Math.exp(-Math.max(-160, Math.min(160, d)) * (e.ctrlKey ? .01 : .0022)), e.clientX, e.clientY);
  }, { passive: false });

  let start = null, dragged = false;
  stage.addEventListener("pointerdown", (e) => {
    if (e.button || e.target.closest(".stage-tools")) return;
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
    dragged = false;
    start = { x: e.clientX, y: e.clientY };
  });
  stage.addEventListener("pointermove", (e) => {
    const was = fingers.get(e.pointerId);
    if (!was) return;
    if (!dragged && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 5) return;
    if (!dragged) { dragged = true; try { stage.setPointerCapture(e.pointerId); } catch (x) { /* already lifted */ } }
    if (fingers.size === 2) {
      const other = [...fingers].find(([id]) => id !== e.pointerId)[1];
      const wide = Math.hypot(was[0] - other[0], was[1] - other[1]), now = Math.hypot(e.clientX - other[0], e.clientY - other[1]);
      cam.by(now / wide, (e.clientX + other[0]) / 2, (e.clientY + other[1]) / 2);
    } else if (cam.goal.z > 1) {
      cam.to(cam.goal.x + e.clientX - was[0], cam.goal.y + e.clientY - was[1], cam.goal.z, 0);
      stage.classList.add("grabbed");
    }
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
  });
  const lift = (e) => { fingers.delete(e.pointerId); if (!fingers.size) stage.classList.remove("grabbed"); };
  stage.addEventListener("pointerup", lift);
  stage.addEventListener("pointercancel", lift);
  // The click at the end of a drag is not a choice.
  stage.addEventListener("click", (e) => { if (dragged) { e.stopPropagation(); e.preventDefault(); dragged = false; } }, true);
  stage.addEventListener("dblclick", (e) => { if (!e.target.closest(".stage-tools")) cam.by(e.shiftKey ? .4 : 2.5, e.clientX, e.clientY, 380); });
  stage.addEventListener("dragstart", (e) => e.preventDefault());
  stage.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const pan = { ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key], g = cam.goal;
    if (e.key === "+" || e.key === "=") cam.by(1.6, undefined, undefined, 260);
    else if (e.key === "-") cam.by(1 / 1.6, undefined, undefined, 260);
    else if (e.key === "0") cam.home();
    else if (pan && g.z > 1) cam.to(g.x + pan[0] * W * .18, g.y + pan[1] * H * .18, g.z, 220);
    else return;
    e.preventDefault();
  });
  new ResizeObserver(() => {
    const w = stage.clientWidth, h = stage.clientHeight;
    if (!w || (w === W && h === H)) return;
    const kx = w / W, ky = h / H;
    [W, H] = [w, h];
    flight = null;
    cam.goal = limit(cam.goal.x * kx, cam.goal.y * ky, cam.goal.z);
    Object.assign(cam, cam.goal);
    paint(true);
  }).observe(stage);
  [W, H] = [stage.clientWidth || 1, stage.clientHeight || 1];
  return cam;
};
