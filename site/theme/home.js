/* Landing page: the labels light up their part in the picture, and a part leads to its page in the board overview. */
(() => {
  const scene = document.querySelector(".scene"), layer = scene.querySelector(".layer"), show = BoardStage(scene);
  show.adopt("case", layer);
  new ResizeObserver(() => placeLabels(scene)).observe(scene);
  const pins = new Map([...layer.querySelectorAll(".pin")].map((p) => [p.dataset.id, p]));
  const item = new Map(BOARD.items.flatMap((i) => i.with.map((w) => [w, i])));
  const light = (i) => { show.glow("case", i ? i.with : [], "hover", 150); for (const [id, p] of pins) p.classList.toggle("lit", !!i && i.id === id); };
  const of = (t) => { const p = t.closest(".pin"), s = t.closest("[data-ref]"); return p ? BOARD.items.find((i) => i.id === p.dataset.id) : s ? item.get(s.dataset.ref) : null; };
  layer.addEventListener("pointerover", (e) => { const i = of(e.target); light(i); layer.style.cursor = i ? "pointer" : ""; });
  layer.addEventListener("pointerleave", () => light(null));
  layer.addEventListener("focusin", (e) => light(of(e.target)));
  layer.addEventListener("focusout", () => light(null));
  layer.addEventListener("click", (e) => { const i = !e.target.closest(".pin") && of(e.target); if (i) pins.get(i.id).click(); });
})();
