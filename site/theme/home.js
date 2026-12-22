(() => {
  const scene = document.querySelector(".scene");
  new ResizeObserver(() => placeLabels(scene)).observe(scene);
})();
