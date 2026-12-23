/* Shared by all pages: theme switch, menu, search, enlarged pictures, copy buttons, position in the page. Everything on a
   page works without this file except the search. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), root = document.documentElement, base = document.body.dataset.root;

  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const isDark = () => root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  $("tone").onclick = () => {
    const dark = isDark();
    const turn = () => { root.dataset.theme = dark ? "light" : "dark"; };
    if (document.startViewTransition && !calm.matches) document.startViewTransition(turn); else turn();
    try { localStorage.theme = dark ? "light" : "dark"; } catch (e) { /* private window */ }
  };

  // A page that comes back from the history takes the theme chosen in the meantime.
  addEventListener("pageshow", (e) => { try { if (e.persisted && localStorage.theme) root.dataset.theme = localStorage.theme; } catch (x) { /* private window */ } });

  // Groups that are open from the start do not unfold.
  addEventListener("load", () => setTimeout(() => root.classList.add("ready"), 300));
  // Nor does anything else play its entrance on a page that has just been opened.
  document.addEventListener("DOMContentLoaded", () => { for (const a of document.getAnimations()) if (a.effect?.getComputedTiming().endTime !== Infinity) a.finish(); });

  const closeOutside = (d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  $("menu").onclick = () => $("drawer").showModal();
  closeOutside($("drawer"));

  // The side navigation keeps its place and its open groups from page to page (the start is in frame.html).
  const side = document.querySelector(".docs > .side");
  if (side) addEventListener("pagehide", () => {
    try { sessionStorage.side = JSON.stringify([side.scrollTop, [...side.children].map((d) => +d.open)]); } catch (e) { /* private window */ }
  });

  // Pictures that are not there yet come up softly in the place that is kept for them.
  for (const img of document.querySelectorAll("main img:not(.layer img)")) if (!img.complete) {
    img.classList.add("late");
    const done = () => img.classList.remove("late");
    img.addEventListener("load", done, { once: true }); img.addEventListener("error", done, { once: true });
  }

  for (const block of document.querySelectorAll("article .code")) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "copy"; b.textContent = "Copy";
    b.onclick = async () => {
      const text = block.querySelector("code").textContent;
      try { await navigator.clipboard.writeText(text); b.textContent = "Copied"; } catch (e) {
        getSelection().selectAllChildren(block.querySelector("code")); b.textContent = "Selected";
      }
      setTimeout(() => { b.textContent = "Copy"; }, 1500);
    };
    block.append(b);
  }

  /* "On this page" marks the last heading above the reading line, a little below the header. The last sections of a page can be
     too short to get there: over that distance the line comes down to meet them. */
  const toc = document.querySelector(".aside > .toc");
  if (toc) {
    const links = [...toc.querySelectorAll("a")], heads = links.map((a) => $(decodeURIComponent(a.hash.slice(1)))), aside = toc.parentNode;
    const top = (h) => h.getBoundingClientRect().top;
    let now = -1, asked = 0, held = -1, heldAt = 0;
    const mark = () => {
      asked = 0;
      if (!toc.offsetParent) return;
      let lo = 0, hi = heads.length;
      if (held >= 0 && Math.abs(scrollY - heldAt) < 2) lo = held + 1;
      else {
        held = -1;
        const left = root.scrollHeight - innerHeight - scrollY, line = Math.max(96, top(heads.at(-1)) - 2 * left) + 1;
        while (lo < hi) { const m = (lo + hi) >> 1; top(heads[m]) <= line ? lo = m + 1 : hi = m; }
      }
      if (lo - 1 === now) return;
      links[now]?.classList.remove("now"); links[now]?.removeAttribute("aria-current");
      now = lo - 1;
      const a = links[now];
      if (!a) return;
      a.classList.add("now"); a.setAttribute("aria-current", "location");
      const y = top(a) - top(aside);
      if (y < 40 || y > aside.clientHeight - 60) aside.scrollTop += y - aside.clientHeight / 2;
    };
    const ask = () => { asked ||= requestAnimationFrame(mark); };
    const within = (h) => { const y = top(h); return y > 0 && (y < 97 || y < innerHeight && root.scrollHeight - innerHeight - scrollY < 2); };
    // A section that was asked for is the one that is read, also when it cannot come up to the line.
    const hold = () => { held = links.findIndex((a) => a.hash === location.hash); heldAt = scrollY; if (held >= 0 && !within(heads[held])) held = -1; ask(); };
    addEventListener("scroll", ask, { passive: true });
    addEventListener("hashchange", hold);
    addEventListener("load", hold);
    toc.addEventListener("click", () => setTimeout(hold));
    new ResizeObserver(ask).observe(document.querySelector("article"));      // pictures that arrive, groups that open
    addEventListener("resize", ask);
  }

  /* Enlarged pictures and diagrams: they grow out of the page into a stage with wheel zoom, drag and pinch. */
  window.enlarge = (what, label, from) => {
    const d = document.createElement("dialog");
    d.className = "zoomed";
    d.setAttribute("aria-label", label || "Picture");
    d.innerHTML = '<div class="room" tabindex="0"><div class="sheet"></div></div><form method="dialog"><button class="plain">Close</button></form>';
    const [room, form] = d.children, sheet = room.firstChild;
    sheet.append(what);
    document.body.append(d);
    d.showModal();
    room.focus({ preventScroll: true });
    // A photo is shown no larger than it has pixels for, and can be brought up to one and a half times that.
    let cam;
    const start = () => {
      const w = /\.svg$/.test(what.src || ".svg") ? 0 : what.naturalWidth;
      if (w) what.style.maxWidth = Math.min(1700, w / devicePixelRatio) + "px";
      cam = window.Camera && Camera(room, sheet, { max: w ? () => Math.max(1.5, 1.5 * w / (what.offsetWidth * devicePixelRatio)) : 12 });
    };
    const grow = (back) => {
      const a = from && from.isConnected && from.getBoundingClientRect(), b = room.getBoundingClientRect();
      if (calm.matches || !a || !a.width || a.bottom < 0 || a.top > innerHeight) return null;
      const k = Math.min(1, Math.max(a.width / b.width, a.height / b.height));
      const small = { transform: `translate(${a.x + a.width / 2 - b.x - b.width / 2}px,${a.y + a.height / 2 - b.y - b.height / 2}px) scale(${k})`, opacity: back ? 0 : .2 };
      return room.animate(back ? [{ transform: "none", opacity: 1 }, small] : [small, { transform: "none", opacity: 1 }], { duration: back ? 200 : 300, easing: "cubic-bezier(.2,.8,.2,1)" });
    };
    const ready = what.decode ? what.decode().catch(() => {}) : Promise.resolve();
    // On a phone a wide drawing as a whole is no larger than on the page: it opens large, at its left edge, and can be dragged.
    const closer = () => {
      const box = what.viewBox?.baseVal, w = what.naturalWidth || box?.width, h = what.naturalHeight || box?.height;
      if (!cam || !w || !h || innerWidth > 700 || !(box || /\.svg$/.test(what.src))) return;
      const b = what.getBoundingClientRect(), wide = Math.min(b.width, b.height * w / h), z = Math.min(6, w * 1.1 / wide, b.height * .85 * w / h / wide);
      if (z > 1.25) cam.to(12 - (b.x + (b.width - wide) / 2) * z, room.clientHeight / 2 - (b.y + b.height / 2) * z, z, 0);
    };
    room.style.opacity = 0;
    ready.then(() => { start(); closer(); room.style.opacity = ""; grow(); });
    const close = () => { d.classList.add("off"); const a = grow(true); if (a) a.finished.then(() => d.close()); else d.close(); };
    d.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
    form.onsubmit = (e) => { e.preventDefault(); close(); };
    // A click on the free space closes; a click on the picture does not, it may be the start of a drag.
    room.addEventListener("click", (e) => { if (e.target === room || e.target === sheet) close(); });
    d.onclose = () => { d.remove(); if (from && from.focus) from.focus({ preventScroll: true }); };
  };
  document.addEventListener("click", (e) => {
    const link = e.target.closest("a[data-zoom]"), img = e.target.closest("article img"), wide = e.target.closest(".diagram > button");
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || !(link || img || wide) || (img && img.closest("a:not([data-zoom])"))) return;
    e.preventDefault();
    if (wide) return enlarge(wide.parentNode.querySelector("svg").cloneNode(true), "Diagram", wide.parentNode);
    const big = new Image(), from = img && (img.closest("picture")?.querySelector("source") || img), best = from && from.srcset && from.srcset.split(",").pop().trim().split(" ")[0];
    big.src = img ? img.dataset.full || best || img.currentSrc || img.src : isDark() ? link.href.replace(/(?<!\.dark)\.svg$/, ".dark.svg") : link.href;
    if (img) big.alt = img.alt;
    enlarge(big, img ? img.alt : link.textContent, img || link);
  });
  for (const box of document.querySelectorAll(".diagram")) {
    const button = document.createElement("button");
    button.className = "plain";
    button.textContent = "Enlarge";
    box.append(button);
  }

  /* Pages that are probably next: fetched when the pointer rests on a link. Chrome and Edge do it by the rules in frame.html. */
  const inner = (a) => a && a.href && a.origin === location.origin && !a.hasAttribute("download") && /\.html$|\/$/.test(a.pathname) ? a : null;
  if (location.protocol !== "file:" && !(HTMLScriptElement.supports && HTMLScriptElement.supports("speculationrules"))) {
    const got = new Set();
    document.addEventListener("pointerover", (e) => {
      const a = inner(e.target.closest?.("a"));
      if (!a || got.has(a.pathname) || a.pathname === location.pathname) return;
      got.add(a.pathname);
      const l = document.createElement("link");
      l.rel = "prefetch"; l.href = a.pathname;
      document.head.append(l);
    }, { passive: true });
  }

  /* Preview of a link: title, first sentences and picture of the page or section, for a part its place on the board. */
  if (matchMedia("(hover: hover)").matches) {
    const home = new URL(base || "./", location.href).href;
    let peek, timer = 0, shown = null, loading = null;
    const data = () => loading ||= new Promise((ok, no) => {
      const s = document.createElement("script");
      s.src = base + "previews.js"; s.onload = ok; s.onerror = no;
      document.head.append(s);
    });
    const text = (t) => t.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
    function content(a) {
      const url = a.href.split("?")[0], [file, anchor = ""] = url.slice(home.length).split("#"), page = url.startsWith(home) && window.PREVIEWS[decodeURI(file)];
      if (!page) return "";
      const [title, group, parts] = page, own = parts[decodeURIComponent(anchor)] || parts[""];
      if (!own) return "";
      const [head, words, at] = [own[0], own[1], own[3]], pic = own[2] && isDark() ? own[2].replace(/(shots\/[\w-]+)(\.webp)$/, "$1.dark$2").replace(/(?<!\.dark)\.svg$/, ".dark.svg") : own[2];
      let art = "";
      if (at) art = `<div class="shot"><img src="${base}renders/${pic}.avif" alt="" style="width:${(at[2] * 100).toFixed(0)}%;left:${(50 - at[0] * at[2] * 100).toFixed(1)}%;top:${(50 - at[1] * at[2] * 100).toFixed(1)}%"></div>`;
      else if (pic) art = `<div class="shot fit"><img src="${base}${pic}" alt=""></div>`;
      return `${art}<p class="from">${text(head ? title : group)}</p><b>${text(head || title)}</b>${words ? `<p>${text(words)}</p>` : ""}`;
    }
    function open(a) {
      const html = content(a);
      if (!html || !a.isConnected) return;
      if (!peek) { peek = document.createElement("div"); peek.className = "peek"; peek.setAttribute("aria-hidden", "true"); document.body.append(peek); }
      peek.innerHTML = html;
      const r = [...a.getClientRects()].find((q) => spot[1] >= q.top - 2 && spot[1] <= q.bottom + 2) || a.getBoundingClientRect();
      const w = peek.offsetWidth, h = peek.offsetHeight, below = r.bottom + h + 16 < innerHeight || r.top < h + 70;
      peek.style.left = Math.max(12, Math.min(innerWidth - w - 24, r.left)) + "px";
      peek.style.top = (below ? r.bottom + 8 : r.top - h - 8) + "px";
      peek.classList.toggle("up", !below);
      peek.getBoundingClientRect();
      peek.classList.add("on");
      shown = a;
    }
    let spot = [0, 0];
    const hide = () => { clearTimeout(timer); shown = null; if (peek) peek.classList.remove("on"); };
    document.addEventListener("pointerover", (e) => {
      const a = e.pointerType === "mouse" && inner(e.target.closest?.("a"));
      if (a === shown && a) return;
      clearTimeout(timer);
      if (shown) hide();
      if (!a || a.closest(".bar, .side, .toc, .drawer, .search, .steps, .try-list, .tool-list, .pin, .skip") || a.querySelector("img")) return;
      data().catch(() => {});
      timer = setTimeout(() => data().then(() => { if (a.matches(":hover")) open(a); }, () => {}), 380);
    });
    document.addEventListener("pointermove", (e) => { spot = [e.clientX, e.clientY]; }, { passive: true });
    for (const t of ["pointerdown", "keydown", "scroll", "wheel"]) addEventListener(t, hide, { passive: true, capture: true });
    addEventListener("pagehide", hide);
  }

  // Search: the index and the code are loaded when the search opens for the first time, the texts of a page when it is found.
  let dialog, input, list, note, search, hits = [], at = 0, soon = 0;
  const script = (url) => new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = base + url; s.onload = ok; s.onerror = no;
    document.head.append(s);
  });
  const esc = (t) => t.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]), texts = {}, asked = new Set();

  function run() {
    const query = input.value;
    at = 0; hits = search ? search.find(query) : [];
    const empty = !/[\p{L}\p{N}]/u.test(query);
    note.hidden = hits.length > 0 && !hits.also;
    note.textContent = !search ? "Loading the index" : hits.also ? `Also searched for: ${hits.also}` : empty ? "Pages, terms, commands and error texts, parts and nets of the board. Several words narrow the search." : "Nothing found. Try fewer or shorter words.";
    list.innerHTML = hits.map((h, i) => `<li><a id="hit${i}" role="option" aria-selected="${!i}" href="${esc(base + h.url)}"><b>${esc(h.ref)}${h.ref && h.name ? " " : ""}${esc(h.name)}</b><i>${esc(h.where)}</i><span></span></a></li>`).join("");
    list.scrollTop = 0;
    if (hits.length) input.setAttribute("aria-activedescendant", "hit0"); else input.removeAttribute("aria-activedescendant");
    if (!hits.length) return;
    fill();
    clearTimeout(soon);
    soon = setTimeout(() => fetchTexts(10), 60);
  }
  /* The line below a result, cut around the words that were searched. */
  function fill() {
    hits.forEach((h, i) => {
      const line = list.children[i].firstChild.lastChild, text = h.page === undefined ? h.text : texts[h.page]?.[h.section];
      if (text && !line.firstChild) line.innerHTML = esc(search.extract(text, h.query).replace(search.marker(h.query), "\u0001$1\u0002")).replace(/\u0001/g, "<mark>").replace(/\u0002/g, "</mark>");
    });
  }
  function fetchTexts(count) {
    for (const h of hits.slice(0, count)) if (h.page !== undefined && !asked.has(h.page)) {
      asked.add(h.page);
      script(`search/${h.page}.js`).then(fill, () => asked.delete(h.page));
    }
  }

  function move(by) {
    const items = list.querySelectorAll("a");
    if (!items.length) return;
    items[at].setAttribute("aria-selected", "false");
    at = (at + by + items.length) % items.length;
    items[at].setAttribute("aria-selected", "true");
    items[at].scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", "hit" + at);
  }

  function open() {
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.className = "search";
      dialog.setAttribute("aria-label", "Search");
      dialog.innerHTML = '<input type="search" role="combobox" aria-expanded="true" aria-controls="hits" aria-label="Search the documentation" placeholder="Search the documentation" autocomplete="off" spellcheck="false"><p role="status"></p><ol id="hits" role="listbox" aria-label="Results"></ol>';
      document.body.append(dialog);
      [input, note, list] = dialog.children;
      closeOutside(dialog);
      input.oninput = run;
      input.onkeydown = (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); move(e.key === "ArrowDown" ? 1 : -1); }
        else if (e.key === "Enter") { const a = list.querySelectorAll("a")[at]; if (a) { a.click(); } }
      };
      list.onclick = () => dialog.close();
      list.onscroll = () => fetchTexts(hits.length);
      run();
      script("search-index.js").then(() => { SEARCH.texts = texts; return script(SEARCH.code); }).then(() => { search = SiteSearch(SEARCH); run(); }).catch(() => { note.textContent = "The search index could not be loaded."; });
    }
    dialog.showModal();
    input.select();
  }
  $("find").onclick = open;
  for (const b of document.querySelectorAll("[data-find]")) b.onclick = open;
  addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open]")) return;
    if (e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); open(); }
  });
})();
