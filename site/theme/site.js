/* Shared by all pages: theme switch, menu, search, enlarged pictures, copy buttons, position in the page. Everything on a
   page works without this file except the search. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), root = document.documentElement, base = document.body.dataset.root;

  $("tone").onclick = () => {
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.theme = root.dataset.theme; } catch (e) { /* private window */ }
  };

  const closeOutside = (d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); });
  $("menu").onclick = () => $("drawer").showModal();
  closeOutside($("drawer"));

  // The current page in the middle of the side navigation.
  const here = document.querySelector(".docs > .side [aria-current]");
  if (here) here.closest(".side").scrollTop = here.offsetTop - innerHeight / 2;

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

  // Pictures: first click fits the window, second click shows them in full size.
  document.addEventListener("click", (e) => {
    const link = e.target.closest("a[data-zoom]"), img = e.target.closest("article img"), wide = e.target.closest(".diagram > button");
    if (e.ctrlKey || e.metaKey || e.shiftKey || !(link || img || wide) || (img && img.closest("a:not([data-zoom])"))) return;
    e.preventDefault();
    const d = document.createElement("dialog"), big = wide ? wide.parentNode.querySelector("svg").cloneNode(true) : new Image();
    d.className = "zoomed";
    d.setAttribute("aria-label", wide ? "Diagram" : img ? img.alt : link.textContent);
    if (wide) d.style.setProperty("--w", wide.parentNode.style.getPropertyValue("--w"));
    else if (link) big.src = link.href;
    else {
      const best = img.srcset && img.srcset.split(",").pop().trim().split(" ")[0];
      big.src = best || img.currentSrc || img.src;
      big.alt = img.alt;
    }
    big.setAttribute("tabindex", "0");
    big.onclick = () => d.classList.toggle("full");
    big.onkeydown = (k) => { if (k.key === "Enter") d.classList.toggle("full"); };
    d.append(big);
    closeOutside(d);
    d.onclose = () => d.remove();
    document.body.append(d);
    d.showModal();
  });
  for (const box of document.querySelectorAll(".diagram")) if (box.scrollWidth > box.clientWidth + 1) {
    const button = document.createElement("button");
    button.className = "plain";
    button.textContent = "Enlarge";
    box.append(button);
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
