"""The pages of the repository that were made as single files, brought into the site.

Two of them are drawn anew in the frame of the site at their old address: the copper layers (site/layers.py) and the learned
set. The others keep their markup and scripts and get on the way to the site its header, its heading, type and controls, and
colours that follow the light and the dark theme. The files in tools/ stay as they are; EDITS lists every changed word.

How the header fits: the style sheet of the tool is limited to everything outside the header (@scope ... to), and
theme/chrome.css holds the rules of site.css that the header, the menu and the search need, limited to those parts. So neither
side can change the other.

How the look fits: the style sheet of the tool lies in a layer. Above it are the rules of site.css for the same things (BORROW)
and theme/adopted.css with the rest, so a change of a button in site.css also reaches the tools.
"""
import json
import re
from pathlib import Path

REBUILT = ("hardware/v1/layout.html", "docs/research/hybrid-lernset.html")
NAMES = {"tools/energy-calculator.html": "Energy calculator, all inputs", "tools/firmware-tour.html": "Firmware tour",
         "tools/xyz-live.html": "Live view", "tools/diagnosis-demo.html": "3D demonstration"}
CHROME = ".site-chrome, dialog.search, dialog.drawer"
# Words that differ from the file in tools/: the heading with its line, and fonts that a script sets. check_tools.mjs reads this list too.
EDITS = json.loads(Path(__file__).with_name("tool_edits.json").read_text("utf8"))

# --- Colours --------------------------------------------------------------------------

# Colours of the tools that have a counterpart on the site: light, dark. Everything else is worked out by dusk().
TONES = {"#ffffff": ("#fcfcfd", "#15181b"), "#15191e": ("#15191d", "#e6e9eb"), "#48505a": ("#4f585f", "#a7b0b7"), "#646c76": ("#626b72", "#959fa7"),
         "#e4e6e1": ("#eff1f2", "#1f2428"), "#f0f1ed": ("#eff1f2", "#262c31"), "#dadcd6": ("#d9dde0", "#30373c"),
         "#967c54": ("#7d878f", "#7d878f"), "#fbfaf7": ("#f6f7f8", "#1a1e22"), "#b9bdb6": ("#9aa2a8", "#5a646c"), "#c3c7c0": ("#c3c8cc", "#6b757d")}


def oklch(colour):
    r, g, b = ((c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    l, m, s = (v ** (1 / 3) for v in (.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b,
                                      .0883024619 * r + .2817188376 * g + .6299787005 * b))
    return .2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s


def from_oklab(light, a, b):
    l, m, s = (v ** 3 for v in (light + .3963377774 * a + .2158037573 * b, light - .1055613458 * a - .0638541728 * b, light - .0894841775 * a - 1.291485548 * b))
    rgb = (4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s)
    return "#" + "".join(f"{round(max(0, min(1, 12.92 * c if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055)) * 255):02x}" for c in (max(0, c) for c in rgb))


def dusk(colour):
    """The same colour for a dark ground: neutrals swap light and dark, pale tints become dark tints, strong colours get lighter."""
    light, a, b = oklch(colour)
    chroma = (a * a + b * b) ** .5
    if chroma < .03:
        return from_oklab(.208 + (1 - light) * .915, -.002, -.006)      # the slightly cool grey of the site
    if light > .88:
        return from_oklab(.27, a * min(1.4, .05 / chroma), b * min(1.4, .05 / chroma))
    return from_oklab(light if light > .68 else .68 + (.68 - light) * .12, a * min(1, .16 / chroma), b * min(1, .16 / chroma))


def both(colour):
    colour = colour.lower()
    if len(colour) == 4:
        colour = "#" + "".join(c * 2 for c in colour[1:])
    if colour in TONES:
        return TONES[colour]
    light, a, b = oklch(colour)
    day = from_oklab(light, -.001, -.003) if light > .85 and a * a + b * b < .02 ** 2 else colour      # no warm paper
    return day, dusk(colour)


def triple(colour):
    return ",".join(str(int(colour[i:i + 2], 16)) for i in (1, 3, 5))


def pair(colour):
    return "light-dark({}, {})".format(*both(colour))


HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
RGBA = re.compile(r"rgba\((\d+), ?(\d+), ?(\d+), ?([\d.]+)\)")


def recolour(css):
    """Colours of a style sheet for both themes. Shadows stay dark."""
    def value(m):
        text = m[2]
        if "shadow" in m[1]:
            text = re.sub(r"rgba\(21, ?25, ?30, ?([\d.]+)\)", r"rgba(0, 0, 0, \1)", text)
        else:
            def see(c):
                light, dark = both("#{:02x}{:02x}{:02x}".format(*map(int, c.groups()[:3])))
                return f"light-dark(rgba({triple(light)},{c[4]}), rgba({triple(dark)},{c[4]}))"
            text = RGBA.sub(see, text)
        return m[1] + ":" + HEX.sub(lambda c: pair(c[0]), text)
    return re.sub(r"([\w-]+)\s*:((?:[^;{}()]|\((?:[^()]|\([^()]*\))*\))+)(?=[;}])", value, css)


# --- Style sheets ---------------------------------------------------------------------

def rules(css):
    """(prelude, body) of every rule; body is None for a statement like @import."""
    css, at, out = re.sub(r"/\*.*?\*/", "", css, flags=re.S), 0, []
    while m := re.compile(r"[^{};]*[{;]").match(css, at):
        prelude, start = m[0][:-1].strip(), m.end()
        if m[0][-1] == ";":
            out.append((prelude, None))
            at = start
            continue
        depth, end = 1, start
        while depth:
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        out.append((prelude, css[start:end - 1].strip()))
        at = end
    return out


def pieces(selector):
    """Splits a selector list at the commas outside brackets."""
    out, depth = [""], 0
    for c in selector:
        depth += {"(": 1, ")": -1}.get(c, 0)
        if c == "," and not depth:
            out.append("")
        else:
            out[-1] += c
    return [s.strip() for s in out]


KNOWN_CLASSES = {"bar", "mark", "main", "find", "tone", "menu", "half", "skip", "drawer", "side", "search", "js"}
KNOWN_IDS = {"find", "tone", "menu", "drawer", "hits"}
KNOWN_TAGS = {"a", "b", "i", "span", "button", "input", "svg", "path", "circle", "kbd", "dialog", "form", "nav", "ul", "ol", "li", "p", "details", "summary", "img", "header", "mark"}


def for_header(selector):
    bare = re.sub(r"\[[^\]]*\]|::?[\w-]+", "", selector)
    return (set(re.findall(r"\.([\w-]+)", bare)) <= KNOWN_CLASSES and set(re.findall(r"#([\w-]+)", bare)) <= KNOWN_IDS
            and set(re.findall(r"(?<![\w.#-])[a-z][\w-]*", bare)) <= KNOWN_TAGS)


def at_root(selector):
    """The search and the menu are roots of the scope themselves, and a plain selector only finds what lies below a root."""
    if selector == "*":
        return ":scope,*"
    if re.match(r"dialog\b|\.drawer\b", selector):
        return f"{selector},:scope:is({re.match(r'[.]?[a-z]+', selector)[0]}){selector[len(re.match(r'[.]?[a-z]+', selector)[0]):]}"
    return ":scope" + selector if selector.startswith(".search") else selector


def chrome(css):
    """theme/chrome.css: the part of site.css for header, menu and search, limited to them."""
    outside, inside = [], []

    def walk(source, wrap):
        for prelude, body in rules(source):
            if body is None:
                continue
            if prelude.startswith("@media") or prelude.startswith("@supports"):
                walk(body, prelude)
            elif prelude.startswith("@"):
                outside.append(f"{wrap}{{{prelude}{{{body}}}}}" if wrap else f"{prelude}{{{body}}}")
            elif prelude == ":root":
                outside.append(":root{color-scheme:light dark}")
                tokens = re.sub(r"color-scheme:[^;]*;", "", body)      # comes from the root, where the switch sets it
                inside.append((wrap, f":scope{{{tokens}}}"))
            elif prelude.startswith((":root[data-theme", "::view-transition", "html::view-transition")):
                outside.append(f"{wrap}{{{prelude}{{{body}}}}}" if wrap else f"{prelude}{{{body}}}")
            elif prelude == "body":
                kept = [d for d in body.split(";") if not re.match(r"\s*(margin|padding|background|min-height|view-transition)", d)]
                inside.append((wrap, f":scope{{{';'.join(kept)}}}"))
            elif prelude not in ("html",):
                keep = [s for s in pieces(prelude) if for_header(s)]
                if keep:
                    inside.append((wrap, f"{','.join(map(at_root, keep))}{{{body}}}"))
    walk(css, "")
    scoped = "".join(f"{wrap}{{{rule}}}" if wrap else rule for wrap, rule in inside)
    return ("/* Header, menu and search of the site for the pages from tools/, and its look for the tools. Made by site/tool_pages.py from\n"
            "   site.css and adopted.css. */\n"
            + "\n".join(dict.fromkeys(outside)) + f"\n.site-chrome{{display:contents}}\n@scope ({CHROME}){{{scoped}}}\n" + adopted(css))


# Rules of site.css that the tools need as well: selector there, selector in the tools.
BORROW = {".is-wide main": ".sheet", ".page-head": ".sheet > header", ".page-head h1": ".ident h1", ".page-head p": ".ident p",
          "a": "a", "a:hover": "a:hover", "::selection": "::selection", ":focus-visible": ":focus-visible", "kbd": "kbd", "select": "select.pick",
          ".plain": ".btn", ".plain:hover": ".btn:hover", ".num input": '.fl-val input[type="number"]', ".num input:focus": '.fl-val input[type="number"]:focus',
          '.num input:is(:invalid, [aria-invalid="true"])': '.fl-val input[type="number"]:invalid'}
BORROW_ALL = (".seg", 'input[type="range"]')         # with everything that starts like this


def adopted(css):
    """The look of the site for the tools: tokens and borrowed rules of site.css, then theme/adopted.css."""
    out = []

    def walk(source, wrap):
        for prelude, body in rules(source):
            if body is None:
                continue
            if prelude.startswith("@media"):
                walk(body, prelude)
            elif prelude == ":root" and not wrap:
                out.append(f":scope{{{re.sub(r'color-scheme:[^;]*;', '', body)}}}")
            elif not prelude.startswith("@"):
                names = [BORROW.get(s) or (s if s.startswith(BORROW_ALL) else "") for s in pieces(prelude)]
                if any(names):
                    rule = f"{','.join(filter(None, names))}{{{body}}}"
                    out.append(f"{wrap}{{{rule}}}" if wrap else rule)
    walk(css, "")
    own = rules(Path(__file__).with_name("theme").joinpath("adopted.css").read_text("utf8"))
    free = "".join(f"{p}{{{b}}}\n" for p, b in own if p.startswith("@keyframes"))
    return f"{free}@scope (:root) to ({CHROME}) {{\n{''.join(out)}\n" + "".join(f"{p}{{{b}}}\n" for p, b in own if not p.startswith("@keyframes")) + "}\n"


def tool_style(css):
    css = recolour(css)
    css = css.replace("color-scheme: light;", "color-scheme: light dark;").replace("100vh", "(100vh - var(--bar))")
    css = re.sub(r"(max-height|min-height|height): \(100vh - var\(--bar\)\)", r"\1: calc(100vh - var(--bar))", css)
    css = css.replace("calc((100vh - var(--bar)) - 24px)", "calc(100vh - var(--bar))")
    css = re.sub(r"(border(?:-\w+)?): 1(?:\.5)?px solid var\(--ink\)", r"\1: 1px solid var(--line)", css)
    # Animations are looked up in the whole page, so they stay outside the limit.
    # The header sets its own values for the names that are used twice.
    found = [(p, b) for p, b in rules(css) if b is not None]
    free = [(p, b) for p, b in found if p.startswith("@keyframes") or re.fullmatch(r":root(\.embedded)?|html, body", p)]
    write = lambda some: "".join(f"{p}{{{b}}}\n" for p, b in some)
    return f"\n@layer tool {{\n{write(free)}@scope (:root) to ({CHROME}) {{\n{write(r for r in found if r not in free)}}}\n}}\n:root.embedded .site-chrome{{display:none}}\n"


# Runs before the scripts of the tool. A canvas knows no light-dark(), so its colours are translated when they are set, and a
# change of the theme draws every canvas anew: the tools draw when the resolution of the screen changes.
EARLY = """
(() => {
  const root = document.documentElement, dark = matchMedia("(prefers-color-scheme: dark)"), MAP = %s;
  const take = () => { try { const t = localStorage.theme; if (t) root.dataset.theme = t; } catch (e) { /* private window */ } };
  take();
  root.classList.add("js");
  if (new URLSearchParams(location.search).get("embed") === "1") root.classList.add("embedded");
  const night = () => root.dataset.theme ? root.dataset.theme === "dark" : dark.matches;
  const known = new Map();
  const turn = (c) => {
    if (typeof c !== "string") return c;
    const key = (night() ? "d" : "l") + c;
    if (!known.has(key)) {
      if (known.size > 4000) known.clear();
      const h = c.match(/^#(..)(..)(..)$/) || (c.match(/^#...$/) && [0, c[1] + c[1], c[2] + c[2], c[3] + c[3]]), f = c.match(/^rgba?\\(\\s*(\\d+)[,\\s]+(\\d+)[,\\s]+(\\d+)(?:\\s*[,/]\\s*([\\d.]+))?\\s*\\)$/);
      const rgb = h ? [1, 2, 3].map((i) => parseInt(h[i], 16)).join() : f ? [f[1], f[2], f[3]].join() : "", to = MAP[rgb];
      known.set(key, to ? `rgba(${to[night() ? 1 : 0]},${f && f[4] !== undefined ? f[4] : 1})` : c);
    }
    return known.get(key);
  };
  // The 1024 pixel picture of the sensor board on the 3D view is not part of the page and keeps its colours.
  const plain = (c) => c.width === 1024 && c.height === 1024 && !c.isConnected, pen = CanvasRenderingContext2D.prototype;
  for (const name of ["fillStyle", "strokeStyle"]) {
    const own = Object.getOwnPropertyDescriptor(pen, name);
    Object.defineProperty(pen, name, { ...own, set(c) { own.set.call(this, plain(this.canvas) ? c : turn(c)); } });
  }
  for (const type of [window.WebGLRenderingContext, window.WebGL2RenderingContext]) if (type) {
    const clear = type.prototype.clearColor;
    type.prototype.clearColor = function (r, g, b, a) { return a && r === 1 && g === 1 && b === 1 ? night() ? clear.call(this, .082, .094, .106, a) : clear.call(this, .988, .988, .992, a) : clear.call(this, r, g, b, a); };
  }
  const watchers = [], Watch = window.ResizeObserver;
  window.ResizeObserver = class extends Watch { constructor(f) { super(f); watchers.push(() => f([], this)); } };
  const ratio = Object.getOwnPropertyDescriptor(window, "devicePixelRatio");
  let nudge = 0;
  Object.defineProperty(window, "devicePixelRatio", { configurable: true, get: () => ratio.get.call(window) * (1 - nudge) });
  const redraw = () => { nudge = nudge ? 0 : 1e-6; for (const f of watchers) f(); dispatchEvent(new Event("resize")); };
  new MutationObserver(redraw).observe(root, { attributeFilter: ["data-theme"] });
  dark.addEventListener("change", redraw);
  addEventListener("storage", (e) => { if (e.key === "theme") take(); });
})();
"""


def edited(path, text):
    for old, new in EDITS.get(path, ()):
        if text.count(old) != 1:
            raise SystemExit(f"{path}: {text.count(old)} times instead of once: {old}")
        text = text.replace(old, new)
    return text


def wrap(site, path, here, text, frame, stamp, relative):
    """A page from tools/ with the header, the type and the themes of the site."""
    name = NAMES[path]
    whole = frame(site, here, name, "", "tools")
    title = re.search(r"<title>.*?</title>", whole)[0]
    root = relative("x", here)[:-1]
    bar = re.search(r'<a class="skip".*?</a>\s*<header class="bar">.*?</header>', whole, re.S)[0]
    drawer = re.search(r'<dialog class="drawer".*?</dialog>', whole, re.S)[0]
    script = re.search(r'<script src="[^"]*theme/site\.js[^"]*" defer[^>]*></script>', whole)[0]
    style = re.search(r"<style>(.*?)</style>", text, re.S)
    rest = text[style.end():]
    rest = edited(path, rest)
    canvas = "getContext" in rest
    colours = {}
    if canvas:
        found = {("#" + "".join(x * 2 for x in c[1:]) if len(c) == 4 else c).lower() for c in HEX.findall(rest)}
        found |= {"#{:02x}{:02x}{:02x}".format(*map(int, m)) for m in re.findall(r"\b(\d{1,3}), ?(\d{1,3}), ?(\d{1,3})\b(?=[,)\"])", rest) if all(int(v) < 256 for v in m)}
        colours = {triple(c): [triple(v) for v in both(c)] for c in sorted(found)}
    # Drawings in the markup and in the scripts of the tool take their colours as attributes.
    keys = "fill|stroke" if canvas else "fill|stroke|color"
    rest = re.sub(rf'\b({keys})(=|: )"(#[0-9a-fA-F]{{3,6}})"', lambda m: f'{m[1]}{m[2]}"{pair(m[3])}"', rest)
    rest = re.sub(r"document\.title = tr\(\"title\"\);", "", rest)
    rest = re.sub(r"<body([^>]*)>", lambda m: f'<body{m[1]} data-root="{root}" data-tool="{Path(path).stem}">\n<div class="site-chrome">\n{bar}\n{drawer}\n</div>', rest, count=1)
    rest, found = re.subn(r"<main\b(?![^>]*\bid=)", '<main id="main"', rest, count=1)
    if not found:
        rest = rest.replace('<div class="sheet"', '<div id="main" class="sheet"', 1)
    head = re.sub(r"<title>.*?</title>", lambda _: title, text[:style.start()], flags=re.S)
    icon = f'<link rel="icon" href="{root}theme/icon.svg" type="image/svg+xml">'
    head = re.sub(r'<link rel="icon"[^>]*>\s*', "", head)
    # The first paint waits for the end of the page, where the scripts of the tool have run.
    rest = rest.replace("</body>", '<i id="drawn" hidden></i>\n</body>')
    head += '<link rel="expect" href="#drawn" blocking="render">\n'
    return (f'{head}{icon}\n<link rel="stylesheet" href="{root}{stamp("theme/chrome.css")}">\n<style>{tool_style(style[1])}\n:root:not(.ready) :is(*, *::before, *::after) {{ transition: none !important; }}</style>\n'
            f'<script>{EARLY % json.dumps(colours, separators=(",", ":"))}</script>\n{script}{rest}')


# --- Pages in the frame of the site ---------------------------------------------------

def build(site, frame, write, relative, read, pages, parts):
    """Copper layers and learned set. parts: references that board.html can show."""
    import csv
    import io
    import layers
    data = layers.collect(read)
    for name, board in data.items():
        rows = csv.DictReader(io.StringIO(read(f"{layers.V1}{name}/bom.csv")))
        board["parts"] = {row["Reference"]: row["Value or candidate"] for row in rows if name != "carrier" or row["Reference"] in parts}
        site.files |= {f"{layers.V1}{name}/{name}.pdf", f"{layers.V1}{name}/bom.csv"}
    site.svgs.add(layers.V1 + "overview.svg")
    write("theme/layers-data.js", "LAYERS=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    here = "hardware/v1/layout.html"
    write(here, frame(site, here, "Copper layers", (pages / "layers.html").read_text("utf8"), "tools", "is-wide",
                      ("theme/layers-data.js", "theme/camera.js", "theme/layers.js")))
    here = "tools/hybrid-lernset.html"
    write(here, frame(site, here, "Learned set", (pages / "learned.html").read_text("utf8"), "tools", "is-wide", ("theme/learned-model.js", "theme/learned.js")))
