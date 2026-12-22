/* figure: docs/assets/competitors/matrix.svg, height 1050, middle 1243, phone 1558
   Which products offer the criteria the reader picks. The widget holds no data: it reads the two tables of the page that begin with
   "Capability", so the marks, the words and their sources are always those of docs/competitor-comparison.md. */
(() => {
  "use strict";
  const WORDS = { yes: "yes", partly: "partly", no: "no", unknown: "not found", planned: "planned", research: "research only" };
  const model = {
    /* The judgement at the start of a cell, as in scripts/generate_competitor_figures.py. Null for a cell without one, such as a price. */
    state(cell) {
      const plain = cell.replaceAll("*", "").trim();
      for (const [start, name] of [["✓", "yes"], ["✗", "no"], ["partly", "partly"], ["unknown", "unknown"], ["planned", "planned"], ["research", "research"]]) if (plain.startsWith(start)) return name;
      return null;
    },
    /* tables: [[header cells, row cells, ...], ...] as text. Rows without a judgement in every cell are left out. */
    matrix(tables) {
      const products = tables[0][0].slice(1).map((c) => c.replaceAll("*", ""));
      const rows = tables.flatMap((table) => table.slice(1)).map(([name, ...cells]) => ({ name, cells, states: cells.map(model.state) })).filter((r) => r.states.every(Boolean));
      return { products, rows };
    },
    /* Does a product offer every criterion? partly and plans say whether these states count. */
    offers: (rows, needs, product, { partly, plans }) => [...needs].every((i) => { const s = rows[i].states[product]; return s === "yes" || partly && s === "partly" || plans && (s === "planned" || s === "research"); }),
  };
  if (typeof document === "undefined") { globalThis.WidgetModel = model; return; }

  Widget("competitor-matrix", (host, kit) => {
    const { el, svg } = kit, tables = [...document.querySelectorAll("table")].filter((t) => t.rows[0]?.cells[0]?.textContent.trim() === "Capability").map((t) => [...t.rows].map((r) => [...r.cells].map((c) => c.textContent.trim())));
    const { products, rows } = model.matrix(tables), needs = new Set(), state = { partly: true, plans: false };
    const COLUMNS = `grid-template-columns:minmax(0,1fr) repeat(${products.length},clamp(21px,7cqw,36px))`, PLAIN = "margin:0;padding:0;border:0;background:none;color:inherit;font:inherit;cursor:pointer;min-width:0;min-height:0";
    const mark = (name, own) => {
      const colour = `var(--${own ? "vermilion" : "blue"})`, g = svg("svg", { viewBox: "0 0 20 20", "aria-hidden": "true", style: "width:18px;height:18px;display:block;margin:auto" });
      if (name === "no") g.append(svg("path", { d: "M5 5l10 10m0-10l-10 10", fill: "none", stroke: "var(--soft)", "stroke-width": 1.6 }));
      else if (name === "unknown") g.append(svg("text", { x: 10, y: 15, "text-anchor": "middle", style: "font-size:15px" }, "?"));
      else {
        g.append(svg("circle", { cx: 10, cy: 10, r: 7, fill: name === "yes" ? colour : "none", stroke: colour, "stroke-width": 2, "stroke-dasharray": name === "planned" || name === "research" ? "3 2.4" : null }));
        if (name === "partly") g.append(svg("path", { d: "M10 3A7 7 0 0 0 10 17Z", fill: colour, stroke: "none" }));
      }
      return g;
    };
    const said = el("p", { "aria-live": "polite", tabindex: "0", style: "height:112px;overflow:auto;margin-top:10px;padding:8px 10px;border-left:3px solid var(--line);font-size:14px;overflow-wrap:anywhere" }), facts = kit.facts();
    facts.element.style.minHeight = host.clientWidth < 500 ? "215px" : "130px";                 // room for three criteria, so that the page below stays put
    const heads = products.map((name, p) => el("span", { role: "columnheader", style: `writing-mode:vertical-rl;transform:rotate(180deg);justify-self:center;font:${p ? 500 : 700} 13px/1.1 var(--din);max-height:128px` }, name));
    const lines = rows.map((row, i) => {
      const pick = el("button", { type: "button", "aria-pressed": "false", style: `${PLAIN};text-align:left;font:14px/1.2 var(--din);padding:2px 6px`, click: () => { if (!needs.delete(i)) needs.add(i); draw(); } }, row.name);
      const cells = row.states.map((s, p) => el("button", { type: "button", "aria-label": `${products[p]}: ${WORDS[s]}`, title: `${products[p]}: ${WORDS[s]}`, style: `${PLAIN};height:100%`, click: () => read(i, p) }, mark(s, p === 0)));
      return { pick, cells, line: el("div", { role: "row", style: `display:grid;${COLUMNS};align-items:center;min-height:27px;padding:2px 0;border-top:1px solid var(--hair)` }, el("span", { role: "rowheader", style: "display:grid;height:100%;min-width:0" }, pick), cells.map((c) => el("span", { role: "cell", style: "display:block;height:100%" }, c))) };
    });
    const read = (i, p) => said.replaceChildren(el("b", {}, `${products[p] === "Us" ? "Our node" : products[p]}, ${rows[i].name.toLowerCase()}: `), rows[i].cells[p]);
    const clear = el("button", { type: "button", class: "plain", style: "margin:2px 0 14px;justify-self:start", click: () => { needs.clear(); draw(); } }, "Clear the choice");
    function draw() {
      const fit = products.map((_, p) => model.offers(rows, needs, p, state)), names = products.filter((_, p) => p && fit[p]);
      lines.forEach(({ pick, cells }, i) => {
        const on = needs.has(i);
        pick.setAttribute("aria-pressed", String(on));
        pick.style.background = on ? "var(--ink)" : "none"; pick.style.color = on ? "var(--paper)" : "inherit";
        cells.forEach((c, p) => { c.style.opacity = fit[p] ? 1 : .22; });
      });
      heads.forEach((h, p) => { h.style.opacity = fit[p] ? 1 : .4; });
      clear.disabled = !needs.size;
      const missing = [...needs].filter((i) => !model.offers(rows, [i], 0, state)).map((i) => rows[i].name.toLowerCase());
      facts.set([[needs.size ? `Offer all ${needs.size} chosen` : "Nothing chosen yet", needs.size ? `${names.length} of ${products.length - 1} groups` : "Pick criteria", needs.size ? names.join("; ") || "no product of the survey" : "a click on a name in the first column"],
        ["Our node", !needs.size ? "–" : missing.length ? `${needs.size - missing.length} of ${needs.size}` : "offers all", missing.length ? `misses ${missing.join("; ")}` : needs.size ? state.plans ? "with everything planned" : "on the bench" : ""]]);
    }
    said.append("Choose a mark to read the statement behind it, with its source.");
    kit.layout(host, {
      title: "Which product offers what you need?",
      controls: [kit.choice({ label: "“Partly” counts as", options: [[true, "Yes"], [false, "No"]], value: state.partly, input: (v) => { state.partly = v; draw(); } }),
        kit.toggle({ label: "Count our plans as done", input: (v) => { state.plans = v; draw(); } }), clear,
        el("div", { style: "font-size:13.5px" }, [["yes", 0, "stated by the vendor"], ["partly", 0, "partly, or only some products"], ["no", 0, "no"], ["unknown", 0, "not found"], ["yes", 1, "ours, built (bench)"], ["planned", 1, "ours, planned or research"]].map(([s, own, words]) => el("div", { style: "display:grid;grid-template-columns:22px 1fr;gap:6px;align-items:center;min-height:24px" }, mark(s, own), words)))],
      picture: [el("div", { role: "table", "aria-label": "Criteria and products", style: "container-type:inline-size" }, el("div", { role: "row", style: `display:grid;${COLUMNS};align-items:end;min-height:134px;padding-bottom:5px` }, el("span", { role: "columnheader", style: "font:600 14px var(--din);padding:0 6px" }, "Criterion"), heads), lines.map((l) => l.line)), said],
      results: [facts.element],
      note: "Read from the two tables of this page. Vendors' statements from public sources, survey of 2026-12-21, not tested by us; a column can stand for two products. A group counts when its products together offer the criteria; one product alone may not. “Not found” is not a no.",
    });
    draw();
  });
})();
