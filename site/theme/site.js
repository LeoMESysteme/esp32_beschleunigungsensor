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

  const links = [...document.querySelectorAll(".toc a")];
  if (links.length) {
    const heads = links.map((a) => $(decodeURIComponent(a.hash.slice(1)))), seen = new Set();
    let now;
    const watch = new IntersectionObserver((entries) => {
      for (const e of entries) e.isIntersecting ? seen.add(e.target) : seen.delete(e.target);
      const first = heads.findIndex((h) => seen.has(h));
      if (first < 0) return;
      if (now) now.classList.remove("now");
      now = links[first];
      now.classList.add("now");
    }, { rootMargin: "-60px 0px -60% 0px" });
    for (const h of heads) if (h) watch.observe(h);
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
    if (window.Camera) Camera(room, sheet, { max: 12 });
    const grow = (back) => {
      const a = from && from.isConnected && from.getBoundingClientRect(), b = room.getBoundingClientRect();
      if (calm.matches || !a || !a.width || a.bottom < 0 || a.top > innerHeight) return null;
      const k = Math.min(1, Math.max(a.width / b.width, a.height / b.height));
      const small = { transform: `translate(${a.x + a.width / 2 - b.x - b.width / 2}px,${a.y + a.height / 2 - b.y - b.height / 2}px) scale(${k})`, opacity: back ? 0 : .2 };
      return room.animate(back ? [{ transform: "none", opacity: 1 }, small] : [small, { transform: "none", opacity: 1 }], { duration: back ? 200 : 300, easing: "cubic-bezier(.2,.8,.2,1)" });
    };
    const ready = what.decode ? what.decode().catch(() => {}) : Promise.resolve();
    room.style.opacity = 0;
    ready.then(() => { room.style.opacity = ""; grow(); });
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
    const big = new Image(), best = img && img.srcset && img.srcset.split(",").pop().trim().split(" ")[0];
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

  // Search: the index is loaded when the search opens for the first time.
  let dialog, input, list, note, words, posts, hits = [], at = 0;
  const load = () => new Promise((ok, no) => {
    if (window.SEARCH) return ok();
    const s = document.createElement("script");
    s.src = base + "search-index.js"; s.onload = ok; s.onerror = no;
    document.head.append(s);
  });
  const esc = (t) => t.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);

  function rowsOf(term) {
    // Sections with a word that starts with the term, by binary search in the sorted word list.
    const found = new Map();
    let lo = 0, hi = words.length;
    while (lo < hi) { const m = (lo + hi) >> 1; words[m] < term ? lo = m + 1 : hi = m; }
    for (let i = lo; i < words.length && words[i].startsWith(term); i++) {
      let row = 0;
      const weight = words[i] === term ? 1 : 0.55;
      for (const step of posts[i].split(" ")) {
        row += parseInt(step, 36);
        if ((found.get(row) || 0) < weight) found.set(row, weight);
      }
    }
    return found;
  }

  function run() {
    const terms = (input.value.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []);
    at = 0; hits = []; list.innerHTML = "";
    if (!terms.length || !words) { note.hidden = false; note.textContent = words ? "Pages, headings and text. Several words narrow the search." : "Loading the index"; return; }
    let score = null;
    for (const t of terms) {
      const found = rowsOf(t);
      score = score === null ? found : new Map([...score].filter(([r]) => found.has(r)).map(([r, s]) => [r, s + found.get(r)]));
    }
    const { pages, rows } = window.SEARCH;
    const ranked = [...score].map(([r, s]) => {
      const row = rows[r], page = pages[row[0]], head = (row[2] || page[0]).toLowerCase(), title = page[0].toLowerCase();
      for (const t of terms) { if (head.includes(t)) s += 3; if (title.includes(t)) s += 1.5; }
      if (!row[2]) s += .5;
      if (page[2] === "Study files" || page[2] === "Plans and reviews" || page[1] === "CHANGELOG.html") s -= 1.5;
      return [s, r];
    }).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    hits = ranked.slice(0, 40);
    note.hidden = hits.length > 0;
    note.textContent = "Nothing found. Try fewer or shorter words.";
    const mark = new RegExp("(" + terms.map((t) => t.replace(/[^\p{L}\p{N}]/gu, "")).join("|") + ")", "giu");
    const lit = (t) => esc(t).replace(mark, "<mark>$1</mark>");
    list.innerHTML = hits.map(([, r], i) => {
      const [p, anchor, head, text] = rows[r], page = pages[p];
      return `<li><a id="hit${i}" role="option" aria-selected="${i === 0}" href="${base}${page[1]}${anchor ? "#" + encodeURIComponent(anchor) : ""}"><b>${lit(head || page[0])}</b><i>${esc(head ? page[0] : page[2])}</i><span>${lit(text)}</span></a></li>`;
    }).join("");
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
      run();
      load().then(() => {
        const lines = window.SEARCH.words.split("\n");
        words = lines.map((l) => l.slice(0, l.indexOf(" ")));
        posts = lines.map((l) => l.slice(l.indexOf(" ") + 1));
        run();
      }, () => { note.textContent = "The search index could not be loaded."; });
    }
    dialog.showModal();
    input.select();
  }
  $("find").onclick = open;
  addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open]")) return;
    if (e.key === "/" || (e.key === "k" && (e.ctrlKey || e.metaKey))) { e.preventDefault(); open(); }
  });
})();
