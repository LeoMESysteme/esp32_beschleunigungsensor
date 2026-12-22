/* Finds in the index of the site (build_search in site/build.py). What has a name comes first: interactive pages, connections,
   parts and nets. Then titles, headings and text; plans and study files stand below the documentation. No access to the page,
   so that site/check.mjs can run it. */
window.SiteSearch = (index) => {
  "use strict";
  const { pages, rows, places, words: lines } = index, LIMIT = 40, SMALL = 5;      // results in all, and parts and nets before the pages
  const split = (text) => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  const tidy = (text) => text.toLowerCase().trim().replace(/\s+/g, " ");
  const begins = (list, term) => list.some((w) => w.startsWith(term));
  const list = lines.split("\n"), words = list.map((l) => l.slice(0, l.indexOf(" "))), posts = list.map((l) => l.slice(l.indexOf(" ") + 1));
  const titles = pages.map((p) => ({ all: [p[0], p[3]].filter(Boolean).map(tidy), words: split(p[0] + " " + p[3]) }));
  const heads = rows.map((r) => split(r[2])), first = [];
  rows.forEach((r, i) => { first[r[0]] ??= i; });
  const named = places.map(([kind, ref, name, , , text, more = []]) => {
    const all = (kind === "net" ? [ref] : [ref, name, `${ref} ${name}`, ...more]).filter(Boolean).map(tidy);
    return { all, words: all.flatMap(split), text: kind === "page" ? split(`${name} ${text}`) : [] };
  });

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

  /* 100 the reference itself, 95 a full name or value, 80 its start, 60 every word starts one of the name. */
  function grade(i, query, terms) {
    if (places[i][0] === "net") {                    // "net GND" means GND
      const rest = terms.filter((t) => t !== "net");
      if (!rest.length) return 0;
      if (rest.length < terms.length) { query = query.replace(/\bnet\b/, "").trim(); terms = rest; }
    }
    const { all, words: own } = named[i];
    if (all.includes(query)) return all[0] === query ? 100 : 95;
    if (query.length < 2) return 0;
    return all.some((n) => n.startsWith(query)) ? 80 : terms.every((t) => begins(own, t)) ? 60 : 0;
  }

  function terms(query) {
    const all = split(query), long = all.filter((t) => t.length > 1);      // single letters are not in the index
    return long.length ? long : all;
  }

  function find(text) {
    const query = tidy(text), asked = terms(text), hits = [];
    if (!asked.length) return hits;
    let small = 0;
    const order = { page: 0, item: 1, part: 2, net: 3 };
    const graded = places.map((p, i) => [grade(i, query, asked), i]).filter(([g]) => g).sort((a, b) => b[0] - a[0] || order[places[a[1]][0]] - order[places[b[1]][0]] || a[1] - b[1]);
    for (const [g, i] of graded) {
      const [kind, ref, name, where, url, about] = places[i], hit = { ref, name, where, url, text: about };
      const minor = kind === "part" || kind === "net";
      hits.push({ ...hit, score: !minor ? 1000 + g : ++small > SMALL ? 0 : g > 60 ? 1000 + g : 18 });
      if (kind === "net" && g === 100) hits.push({ ...hit, where: "Copper layers", url: "hardware/v1/layout.html#net-" + ref, text: "Tracks, pads and planes of the net in all layers", score: 1000 + g });
    }
    places.forEach((p, i) => {
      if (p[0] === "page" && !graded.some((g) => g[1] === i) && asked.every((t) => t.length > 1 && begins(named[i].text, t))) hits.push({ ref: "", name: p[2], where: p[3], url: p[4], text: p[5], score: 19 });
    });
    let score = null;
    for (const t of asked) {
      const found = rowsOf(t);
      score = score === null ? found : new Map([...score].filter(([r]) => found.has(r)).map(([r, s]) => [r, s + found.get(r)]));
    }
    for (const [r, weight] of score) {
      const [p, anchor, head] = rows[r], page = pages[p], title = titles[p], own = head ? heads[r] : title.words;
      const inside = asked.filter((t) => begins(own, t)).length, whole = inside === asked.length;
      const full = whole && asked.every((t) => own.includes(t));      // "SPI" before "SPICE"
      let s = weight + 3 * inside;
      if (head) s += asked.filter((t) => begins(title.words, t)).length * 1.5 + (tidy(head) === query ? 24 : full ? 20 : whole ? 12 : 0);
      else s += .5 + (title.all.includes(query) ? 40 : full ? 30 : whole ? 18 : 0);
      if (page[4]) s -= !head && whole ? 16 : 40;       // below the documentation, unless the page itself was named
      hits.push({ ref: "", name: head || page[0], where: head ? page[0] : page[2], url: page[1] + (anchor ? "#" + encodeURIComponent(anchor) : ""), page: p, section: r - first[p], score: s });
    }
    return hits.map((h, i) => [h, i]).sort((a, b) => b[0].score - a[0].score || a[1] - b[1]).slice(0, LIMIT).map(([h]) => h);
  }

  const marker = (query) => new RegExp(`(?<![\\p{L}\\p{N}])(${terms(query).sort((a, b) => b.length - a.length).join("|")})`, "giu");

  /* The piece of a text with the most of the searched words, starting a little before the first of them. */
  function extract(text, query) {
    const found = [];
    for (const m of text.matchAll(marker(query))) { found.push([m.index, m[0].toLowerCase()]); if (found.length > 300) break; }
    let at = 0, most = 0;
    found.forEach(([start], i) => {
      const near = new Set();
      for (let k = i; k < found.length && found[k][0] < start + 80; k++) near.add(found[k][1]);
      if (near.size > most) { most = near.size; at = start; }
    });
    if (at > 24) at = text.indexOf(" ", at - 24) + 1; else at = 0;
    return (at ? "… " : "") + text.slice(at, at + 170);
  }

  return { find, extract, marker };
};
