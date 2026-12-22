/* Finds in the index of the site (build_search in site/build.py). What has a name comes first: interactive pages, connections,
   parts, nets, and the terms, commands, counters and symptoms that the tables of the docs explain. Then titles, headings and
   text; plans and study files stand below the documentation. A question loses its small words, and a German or a second word
   for the same thing is also looked up under the word of the docs (SYNONYMS in site/config.py). No access to the page, so that
   site/check.mjs can run it. */
window.SiteSearch = (index) => {
  "use strict";
  const { pages, rows, places, words: lines, also = {} } = index, LIMIT = 40, SMALL = 5, TERMS = 3, OTHER = 12;      // results in all, parts and nets before the pages, terms before the pages
  const split = (text) => text.toLowerCase().replaceAll("wi-fi", "wifi").match(/[\p{L}\p{N}]+/gu) || [];
  const plain = (word) => word.replace(/[äöüß]/g, (c) => ({ ä: "ae", ö: "oe", ü: "ue", ß: "ss" })[c]);
  const SMALL_WORDS = new Set(("a an and are be do does for from how i in is it its mean means my of on or the there this to we what when where which who why with you your "
    + "auf aus bei das dem den der des die ein eine einen fuer ich im ist mein mit oder sind und von was welche welcher welches wie wird wo wofuer zu zum zur").split(" "));
  const tidy = (text) => text.toLowerCase().trim().replace(/\s+/g, " ");
  const flat = (text) => split(text).join(" ");                       // "tag_errors" and "tag errors" are the same name
  const begins = (list, term) => list.some((w) => w.startsWith(term));
  const list = lines.split("\n"), words = list.map((l) => l.slice(0, l.indexOf(" "))), posts = list.map((l) => l.slice(l.indexOf(" ") + 1));
  const titles = pages.map((p) => ({ all: [p[0], p[3]].filter(Boolean).map(tidy), words: split(p[0] + " " + p[3]) }));
  const heads = rows.map((r) => split(r[2])), first = [];
  rows.forEach((r, i) => { first[r[0]] ??= i; });
  const named = places.map(([kind, ref, name, , , text, more = []]) => {
    const all = (kind === "term" ? [...more, name] : kind === "net" ? [ref] : [ref, name, `${ref} ${name}`, ...more]).filter(Boolean).map(tidy);
    return { all, flats: all.map(flat), words: all.flatMap(split), text: kind === "page" ? split(`${name} ${text}`) : [] };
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
    const { all, flats, words: own } = named[i];
    if (all.includes(query)) return all[0] === query ? 100 : 95;
    if (query.length < 2) return 0;
    const same = flat(query);
    if (same && flats.includes(same)) return flats[0] === same ? 100 : 95;
    return all.some((n) => n.startsWith(query)) || same && flats.some((n) => n.startsWith(same)) ? 80 : terms.every((t) => begins(own, t)) ? 60 : 0;
  }

  function terms(query) {
    const all = split(query), long = all.filter((t) => t.length > 1);      // single letters are not in the index
    return long.length ? long : all;
  }

  /* The question in the words of the docs: small words go, known other words are replaced, also while the last one is still being
     typed and with a German ending. {text, translated} or null when nothing changes. */
  function reword(text) {
    const typed = split(text), words = typed.map(plain), out = [], keys = Object.keys(also);
    let translated = false, dropped = false;
    for (let i = 0; i < words.length;) {
      let n = Math.min(6, words.length - i), to;
      while (n && !(to = also[words.slice(i, i + n).join(" ")])) n--;
      const w = words[i];
      if (!to && w.length > 4 && !rowsOf(typed[i]).size) to = also[keys.find((k) => k.length > 4 && w.startsWith(k) && w.length - k.length < 3 || i === words.length - 1 && k.startsWith(w))];
      if (to) { out.push(to); translated = true; } else if (SMALL_WORDS.has(w) || w === "can" && words[i + 1] !== "edge") dropped = true; else out.push(typed[i]);
      i += n || 1;
    }
    return out.length && (translated || dropped) ? { text: [...new Set(out.join(" ").split(" "))].join(" "), translated, dropped } : null;
  }

  /* Results, best first. hits.also: the words it was also searched for, when they are not the ones that were typed. */
  function find(text) {
    const other = reword(text), best = new Map();
    for (const h of matches(text, !other)) if (!other?.dropped || h.score >= 12) best.set(h.url + h.name, h);
    if (other) for (const h of matches(other.text, true)) if (!(best.get(h.url + h.name)?.score >= h.score)) best.set(h.url + h.name, h);
    const hits = [...best.values()].map((h, i) => [h, i]).sort((a, b) => b[0].score - a[0].score || a[1] - b[1]).map(([h]) => h);
    const shown = hits.slice(0, LIMIT);
    if (other?.translated) {                          // a typed word that is frequent leaves room for the word of the docs
      const late = hits.slice(LIMIT).filter((h) => h.query === other.text).slice(0, Math.max(0, OTHER - shown.filter((h) => h.query === other.text).length));
      if (late.length) shown.splice(LIMIT - late.length, late.length, ...late);
      if (shown.some((h) => h.query === other.text)) shown.also = other.text;
    }
    return shown;
  }

  function matches(text, loose) {
    const query = tidy(text), asked = terms(text), hits = [];
    if (!asked.length) return hits;
    let small = 0, exact = 0;
    const order = { page: 0, item: 1, part: 2, net: 3, term: 4 };
    const graded = places.map((p, i) => [grade(i, query, asked), i]).filter(([g]) => g).sort((a, b) => b[0] - a[0] || order[places[a[1]][0]] - order[places[b[1]][0]] || a[1] - b[1]);
    for (const [g, i] of graded) {
      const [kind, ref, name, where, url, about] = places[i], hit = { ref, name, where, url, text: about };
      const minor = kind === "part" || kind === "net";
      if (kind === "term") {                          // a whole name leads, the start of one stands with the headings
        hits.push({ ...hit, score: g >= 95 && ++exact <= TERMS ? 1000 + g : g >= 80 && query.length > 2 ? 23 : 15 });
        continue;
      }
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
    if (loose && !score.size && asked.length > 1) {      // no section has all the words: those with the most of them
      const count = new Map();
      for (const t of asked) for (const [r, s] of rowsOf(t)) { const c = count.get(r) || [0, 0]; count.set(r, [c[0] + 1, c[1] + s]); }
      const most = Math.max(0, ...[...count.values()].map((c) => c[0]));
      score = new Map([...count].filter(([, c]) => c[0] === most).map(([r, c]) => [r, c[1]]));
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
    for (const h of hits) h.query = text;
    return hits;
  }

  const marker = (query) => new RegExp(`(?<![\\p{L}\\p{N}])(${terms(query).sort((a, b) => b.length - a.length).join("|").replaceAll("wifi", "wi-?fi")})`, "giu");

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
