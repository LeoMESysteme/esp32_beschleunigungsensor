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
    out += `<path class="under" d="${path}"/><path d="${path}"/>`;
  }
  scene.querySelector(".leaders").innerHTML = out;
};
