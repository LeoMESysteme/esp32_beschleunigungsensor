"""Build the documentation website from the Markdown pages of the repository.

    powershell -ExecutionPolicy Bypass -File site/build.ps1          (build, check)
    powershell -ExecutionPolicy Bypass -File site/build.ps1 -Serve   (the same, then a local preview)

Needs markdown-it-py, mdit-py-plugins and Pygments, which the ESP-IDF Python environment already has. A second Python
with Pillow converts the pictures (KiCad's, see IMAGE_PYTHON). Output: site/dist, static files without outside requests.
"""
import argparse
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = Path(os.environ.get("SITE_DIST", HERE / "dist")).resolve()
CACHE = HERE / "cache"
sys.path.insert(0, str(HERE))
import config
import figures
from store import stored
from mermaid import key as mermaid_key

IMAGE_PYTHON = os.environ.get("IMAGE_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe")
WIDTHS = (900, 1800, 2700, 3600)               # the browser takes the first one with enough pixels for the screen; never more than the source has
SHOT_WIDTHS = (800, 1600, 2400, 3200)          # the same for the previews in pages/shots
DOCS = "(min-width: 1700px) 1056px, (min-width: 1181px) calc(100vw - 624px), (min-width: 861px) calc(100vw - 314px), 94vw"        # width of the text column
BOARD_RENDERS = ("overview", "carrier-top", "carrier-dms-top", "carrier-bottom", "layout-top", "layout-bottom")      # with a soft version, see stage.js
esc = html.escape
missing_diagrams = []


def git(*args):
    return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True, encoding="utf8", check=True).stdout


def redact(text):
    for pattern, new in config.REDACT:
        text = re.sub(pattern, new, text)
    return text


def read(path):
    return redact((ROOT / path).read_text("utf8"))


def page_sources():
    """All Markdown pages that Git knows or would add, without the excluded ones."""
    found = git("ls-files", "--cached", "--others", "--exclude-standard", "*.md").splitlines()
    return sorted({f for f in found if not f.startswith(config.EXCLUDE) and not f.startswith("site/") and (ROOT / f).exists()})


def page_url(source):
    return source[:-3] + ".html"


def relative(target, page):
    """URL of a site file as seen from another one."""
    path, _, anchor = target.partition("#")
    url = posixpath.relpath(path, posixpath.dirname(page) or ".")
    return quote(url) + ("#" + anchor if anchor else "")


def slug(text):
    """Heading anchor as Forgejo and GitHub make it."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


# --- Markdown -------------------------------------------------------------------------

ICONS = {
    "warning": '<path d="M8 1.8 15 14H1z"/><path d="M8 6v4M8 12v.2"/>',
    "note": '<circle cx="8" cy="8" r="6.3"/><path d="M8 7.2v4M8 4.6v.2"/>',
    "tip": '<path d="M5.5 11.5h5M6.3 14h3.4M8 1.8a4.6 4.6 0 0 1 2.6 8.4H5.4A4.6 4.6 0 0 1 8 1.8z"/>',
}


def icon(name):
    return f'<svg viewBox="0 0 16 16" aria-hidden="true">{ICONS[name]}</svg>'


class Site:
    def __init__(self):
        from markdown_it import MarkdownIt
        from mdit_py_plugins.tasklists import tasklists_plugin
        from pygments.formatters import HtmlFormatter
        self.pages = page_sources()
        self.urls = {p: page_url(p) for p in self.pages}
        self.images, self.svgs, self.sources, self.files = set(), set(), {}, set()
        self.data = {}                      # page -> title, headings, sections, html
        self.formatter = HtmlFormatter(nowrap=True)
        md = MarkdownIt("commonmark", {"html": True, "linkify": True}).enable(["table", "strikethrough", "linkify"])
        md.linkify.set({"fuzzy_link": False, "fuzzy_email": False})
        md.use(tasklists_plugin)
        md.core.ruler.push("site", self.transform)
        for rule in ("link_open", "link_close", "image", "fence", "table_open", "table_close", "heading_open"):
            md.renderer.rules[rule] = getattr(self, "r_" + rule)
        self.md = md

    # Links: pages, shown sources, copied files, and things that stay in the repository.
    def resolve(self, target, page):
        """(kind, url) for a link of a page; kind is page, tool, image, file, source, out or repo."""
        if target.startswith("internal:"):
            return "repo", "a page on the internal server"
        if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
            return "out", target
        path, _, anchor = target.partition("#")
        path, here = unquote(path), page_url(page)
        if not path:
            return "page", "#" + unquote(anchor)
        full = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
        if (ROOT / full).is_dir() and full + "/README.md" in self.urls:
            full += "/README.md"
        tail = "#" + unquote(anchor) if anchor else ""
        if full in self.urls:
            return "page", relative(self.urls[full] + tail, here)
        kind = Path(full).suffix.lower()
        if full in config.TOOLS:
            return "tool", relative(config.MOVED.get(full, full) + tail, here)
        if not (ROOT / full).is_file() or full.startswith(config.EXCLUDE):
            return "repo", full
        if kind in (".jpg", ".png"):
            self.images.add(full)
            return "image", relative(picture(full, 1800), here)
        if kind == ".svg":
            self.svgs.add(full)
            return "image", relative(full, here)
        if full in config.DOWNLOADS:
            self.files.add(full)
            return "file", relative(full, here)
        if (kind in config.SOURCE_TYPES or Path(full).name in config.SOURCE_TYPES) and (ROOT / full).stat().st_size <= config.SOURCE_LIMIT:
            self.sources[full] = "source/" + full + ".html"
            return "source", relative(self.sources[full] + tail, here)
        return "repo", full

    def r_link_open(self, tokens, i, options, env):
        kind, url = self.resolve(tokens[i].attrGet("href"), env["page"])
        env.setdefault("open", []).append(kind)
        env.setdefault("links", []).append((kind, url))
        if kind == "repo":
            return f'<span class="repo" title="Only in the repository: {esc(url)}">'
        extra = {"out": ' class="out" rel="noopener"', "file": " download", "image": ' data-zoom=""'}.get(kind, "")
        return f'<a href="{esc(url)}"{extra}>'

    def r_link_close(self, tokens, i, options, env):
        return "</span>" if env["open"].pop() == "repo" else "</a>"

    def r_image(self, tokens, i, options, env):
        token = tokens[i]
        kind, url = self.resolve(token.attrGet("src"), env["page"])
        alt = "".join(c.content for c in token.children or [])
        if kind != "image":
            raise SystemExit(f"{env['page']}: picture {token.attrGet('src')} not found")
        full = posixpath.normpath(posixpath.join(posixpath.dirname(env["page"]), unquote(token.attrGet("src"))))
        return image_html(full, alt, page_url(env["page"]), eager=env.setdefault("pictures", 0) == 0 and not env.update(pictures=1))

    def r_fence(self, tokens, i, options, env):
        from pygments import highlight
        from pygments.lexers import get_lexer_by_name
        token, name = tokens[i], tokens[i].info.strip().split(" ")[0]
        if name == "mermaid":
            return self.diagram(token.content, env)
        code = esc(token.content)
        if name and name not in ("text", "csv"):
            code = highlight(token.content, get_lexer_by_name(name, stripnl=False), self.formatter)
        return f'<div class="code"><pre tabindex="0"><code>{code}</code></pre></div>\n'

    def diagram(self, text, env):
        drawn = HERE / "mermaid" / f"{mermaid_key(text)}.svg"
        if not drawn.exists():
            missing_diagrams.append(env["page"])
            return f'<div class="code"><pre tabindex="0"><code>{esc(text)}</code></pre></div>\n'
        svg = drawn.read_text("utf8")
        view = re.search(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+)', svg)
        return f'<figure class="diagram" tabindex="0" role="group" aria-label="Diagram" style="--w:{float(view[1]):.0f}px">{svg}</figure>\n'

    def r_table_open(self, tokens, i, options, env):
        return '<div class="table" tabindex="0" role="group" aria-label="Table"><table>\n'

    def r_table_close(self, tokens, i, options, env):
        return "</table></div>\n"

    def r_heading_open(self, tokens, i, options, env):
        token = tokens[i]
        return f'<{token.tag} id="{esc(token.meta["id"])}">'

    def transform(self, state):
        """Heading anchors, callouts, picture paragraphs and the link line below the title."""
        from markdown_it.token import Token
        tokens, used, env = state.tokens, {}, state.env
        env["headings"] = []
        for i, token in enumerate(tokens):
            if token.type == "heading_open":
                text = plain(tokens[i + 1])
                base = slug(text)
                count = used.get(base, 0)
                used[base] = count + 1
                token.meta = {"id": base + (f"-{count}" if count else "")}
                env["headings"].append((int(token.tag[1]), text, token.meta["id"]))
            elif token.type == "blockquote_open" and tokens[i + 2].type == "inline":
                mark = re.match(r"\[!(\w+)\][+-]?[ \t]*([^\n]*)\n?", tokens[i + 2].content)
                if not mark:
                    continue
                kind = {"caution": "warning", "important": "warning"}.get(mark[1].lower(), mark[1].lower())
                kind = kind if kind in ICONS else "note"
                close = next(k for k in range(i, len(tokens)) if tokens[k].type == "blockquote_close" and tokens[k].level == token.level)
                token.tag = tokens[close].tag = "aside"
                token.attrs = {"class": f"callout {kind}"}
                inline = tokens[i + 2]
                children, seen = [], False
                for c in inline.children:       # drop everything up to the first line break
                    if seen:
                        children.append(c)
                    elif c.type in ("softbreak", "hardbreak"):
                        seen = True
                inline.children = children
                head = Token("html_block", "", 0)
                head.content = f'<p class="callout-title">{icon(kind)}{esc(mark[2] or mark[1].capitalize())}</p>\n'
                env.setdefault("insert", []).append((i + 1, head))
            elif token.type == "paragraph_open":
                children = [c for c in tokens[i + 1].children if c.type != "softbreak"]
                shape = [c.type for c in children]
                if shape == ["image"] or shape == ["link_open", "image", "link_close"]:
                    target = posixpath.normpath(posixpath.join(posixpath.dirname(env["page"]), unquote(children[len(shape) // 2].attrGet("src"))))
                    if len(shape) == 3 and target in config.WIDGETS:      # its controls would follow the link
                        tokens[i + 1].children = [children[1]]
                    token.tag = tokens[i + 2].tag = "figure"
                elif i == 3 and "link_open" in shape[:1] and " · " in tokens[i + 1].content:
                    token.attrs = {"class": "related"}
        self.explain(tokens, env)
        for at, head in reversed(env.pop("insert", [])):
            tokens.insert(at, head)

    def explain(self, tokens, env):
        """Rows of the tables that explain terms, commands, counters or symptoms: each gets an address, and the search finds it."""
        found, used, head, row = env.setdefault("terms", []), set(), [], None
        for token in tokens:
            if token.type == "table_open":
                head = []
            elif token.type == "tr_open":
                row, cells = token, []
            elif token.type == "inline" and row:
                cells.append(token)
            elif token.type == "tr_close":
                if not head:
                    head = [plain(c) for c in cells]
                elif head[0] in config.TERM_TABLES and len(cells) > 1 and (name := plain(cells[0]).strip()):
                    anchor = base = "term-" + (slug(name)[:60].strip("-") or "x")
                    while anchor in used:
                        anchor += "-"
                    used.add(anchor)
                    row.attrSet("id", anchor)
                    codes = [c.content for c in cells[0].children if c.type == "code_inline"]
                    # `trigger learn <time>` is also "trigger learn", `CONFIG_X=y` "CONFIG_X" and "CS, active low" CS.
                    names = codes + [re.split(r"[=<\[]", c)[0].strip() for c in codes] if codes else re.split(r" *(?:[,/(]| or ) *", name) if len(name) < 40 else [name]
                    names = [n for n in dict.fromkeys(names) if len(n) > 1]
                    rest = [(h, plain(c).strip()) for h, c in zip(head[1:], cells[1:]) if plain(c).strip()]
                    found.append((anchor, name, names, " · ".join(t if len(head) == 2 else f"{h}: {t}" for h, t in rest)))
                row = None

    def convert(self, source):
        env = {"page": source}
        text = read(source)
        tokens = self.md.parse(text, env)
        body = self.md.renderer.render(tokens, self.md.options, env)
        heading = next((t for level, t, _ in env["headings"] if level == 1), Path(source).stem.capitalize())
        title = config.TITLES.get(source, heading)
        if not any(level == 1 for level, *_ in env["headings"]):
            body = f"<h1>{esc(title)}</h1>\n" + body
        elif title != heading:
            body = re.sub(r"(<h1[^>]*>).*?(?=</h1>)", lambda m: m[1] + esc(title), body, count=1, flags=re.S)
        self.data[source] = {"title": title, "terms": env["terms"], "heading": heading, "headings": env["headings"], "body": body, "links": env.get("links", []),
                             "sections": sections(tokens, heading), "ids": {h[2] for h in env["headings"]} | set(re.findall(r'\bid="([^"]+)"', body))}


def plain(inline):
    """Text of an inline token as a reader sees it."""
    return "".join(" " if c.type in ("softbreak", "hardbreak") else plain(c) if c.type == "image" and c.children else c.content
                   for c in inline.children or [] if c.type != "html_inline")


def sections(tokens, title):
    """(anchor, heading, text) for the search."""
    found, heading = [["", title, []]], False
    for token in tokens:
        if token.type == "heading_open":
            heading = True
            found.append([token.meta["id"], "", []])
        elif token.type == "inline":
            if heading:
                found[-1][1], heading = plain(token), False
            else:
                found[-1][2].append(plain(token))
        elif token.type == "fence" and token.info.strip() != "mermaid":
            found[-1][2].append(token.content)
    return [(a, h, re.sub(r"\s+", " ", " ".join(t)).strip()) for a, h, t in found if h and (t or a)]


# --- Pictures -------------------------------------------------------------------------

def render_name(path):
    """hardware/v1/renders/photo-x.jpg is shown as the render x of site/renders, which has no background of its own."""
    found = re.fullmatch(r"hardware/v1/renders/photo-([\w-]+)\.jpg", path)
    return found and (HERE / f"renders/{found[1]}.avif").exists() and found[1]


def widths(path, kind="avif"):
    """(name, pixels) of the stored widths. WebP is for old browsers only and stays small."""
    if render_name(path):
        import board
        size = board.pixels(render_name(path))
    else:
        size = image_size(path)[0]
    return [(x, min(x, size)) for i, x in enumerate(WIDTHS) if i < 2 or (kind == "avif" and WIDTHS[i - 1] < size)]


def picture(path, width, kind="webp"):
    return f"{'renders/' + render_name(path) if render_name(path) else posixpath.splitext(path)[0]}-{width}.{kind}"


SIZES = {}


def image_size(path):
    if path not in SIZES:
        if path.endswith(".svg"):
            head = (ROOT / path).read_text("utf8", "ignore")[:3000]
            tag = re.search(r"<svg[^>]*>", head, re.S)[0]
            box = re.search(r'viewBox="[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', tag)
            SIZES[path] = (round(float(box[1])), round(float(box[2])))
        else:
            SIZES[path] = jpeg_or_png_size((ROOT / path).read_bytes())
    return SIZES[path]


def jpeg_or_png_size(data):
    if data[:4] == b"\x89PNG":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    at = 2
    while at < len(data):
        marker, length = data[at + 1], int.from_bytes(data[at + 2:at + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[at + 7:at + 9], "big"), int.from_bytes(data[at + 5:at + 7], "big")
        at += 2 + length
    raise ValueError("no picture size")


def image_html(path, alt, page, eager=False, sizes=DOCS, cls=""):
    w, h = image_size(path)
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    common = f'width="{w}" height="{h}" alt="{esc(alt)}" {load} decoding="{"sync" if eager else "async"}"' + (f' class="{cls}"' if cls else "")
    if path.endswith(".svg"):
        address = lambda file: relative(file, page) + (stamp(file)[len(file):] if file.startswith("theme/") else "")
        return figures.html(path, read(path), alt, (w, h), address, eager)
    srcset = {k: ", ".join(f"{relative(picture(path, x, k), page)} {real}w" for x, real in widths(path, k)) for k in ("avif", "webp")}
    return (f'<picture><source type="image/avif" srcset="{srcset["avif"]}" sizes="{sizes}">'
            f'<img src="{relative(picture(path, 1800), page)}" srcset="{srcset["webp"]}" sizes="{sizes}" {common}'
            + (f' data-full="{relative(f"renders/{render_name(path)}.avif", page)}"' if render_name(path) else "") + "></picture>")


# Width and blur in pixels of the two soft versions of a board picture.
SOFT = {"soft": (1400, 3.3), "mild": (1800, 1.7)}
CONVERT = f"BLUR = {dict((k, v[1]) for k, v in SOFT.items())}" + """
import sys, json
from PIL import Image, ImageFilter
from concurrent.futures import ThreadPoolExecutor
def one(job):
    src, jobs = job
    im = Image.open(src)
    im = im.convert("RGBA" if "A" in im.mode else "RGB")
    for out, width, kind in jobs:
        if kind in ("soft", "mild"):            # the surroundings of a chosen part; blurred here, a live filter would cost frames
            small = im.convert("RGBa").resize((width, round(im.height * width / im.width)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(BLUR[kind]))
            small.convert("RGBA").save(out, quality=94, method=5)      # they are shown enlarged: no compression blocks
            continue
        small = im if im.width <= width else im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        small.save(out, "AVIF" if kind == "avif" else "WEBP", quality={"avif": 62, "webp": 80, "shot": 84}[kind], **({"speed": 6} if kind == "avif" else {"method": 5}))
with ThreadPoolExecutor(4) as pool:
    list(pool.map(one, json.load(sys.stdin)))
"""


SHOTS = HERE / "pages/shots"


def shot_widths(name):
    data = (SHOTS / f"{name}.webp").read_bytes()
    return [w for w in SHOT_WIDTHS if w <= int.from_bytes(data[26:28], "little") & 0x3fff]


def shot(name, width):
    return f"theme/shots/{name}{'' if width == SHOT_WIDTHS[0] else f'-{width}'}.webp"


def convert_images(paths):
    """AVIF and WebP in two widths, cached by the source's content date and size."""
    jobs = []
    for path in sorted(paths):
        source = HERE / f"renders/{render_name(path)}.avif" if render_name(path) else ROOT / path
        stat, todo = source.stat(), []
        for kind in ("avif", "webp"):
            for width, _ in widths(path, kind):
                out = CACHE / picture(path, width, kind)
                stamp = out.with_suffix(out.suffix + ".stamp")
                mark = f"{stat.st_mtime_ns} {stat.st_size}"
                if not out.exists() or not stamp.exists() or stamp.read_text() != mark:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    todo.append((str(out), width, kind, stamp, mark))
        for kind, (width, blur) in SOFT.items() if render_name(path) in BOARD_RENDERS else ():
            out = CACHE / f"renders/{render_name(path)}-{kind}.webp"
            stamp, mark = out.with_suffix(".webp.stamp"), f"{stat.st_mtime_ns} {stat.st_size} {width} {blur}"
            if not out.exists() or not stamp.exists() or stamp.read_text() != mark:
                todo.append((str(out), width, kind, stamp, mark))
        if todo:
            jobs.append((str(source), todo))
    for source in sorted(SHOTS.glob("*.webp")):
        stat, todo = source.stat(), []
        for width in shot_widths(source.stem):
            out = CACHE / shot(source.stem, width)
            stamp, mark = out.with_suffix(".webp.stamp"), f"{stat.st_mtime_ns} {stat.st_size}"
            if not out.exists() or not stamp.exists() or stamp.read_text() != mark:
                out.parent.mkdir(parents=True, exist_ok=True)
                todo.append((str(out), width, "shot", stamp, mark))
        if todo:
            jobs.append((str(source), todo))
    if jobs:
        if not Path(IMAGE_PYTHON).exists():
            sys.exit("No Python with Pillow found. Set IMAGE_PYTHON.")
        send = json.dumps([(src, [t[:3] for t in todo]) for src, todo in jobs])
        subprocess.run([IMAGE_PYTHON, "-I", "-c", CONVERT], input=send, encoding="utf8", check=True)
        for _, todo in jobs:
            for *_, stamp, mark in todo:
                stamp.write_text(mark)
    for path in paths:
        if render_name(path):
            copy(HERE / f"renders/{render_name(path)}.avif", f"renders/{render_name(path)}.avif")
            for kind in SOFT if render_name(path) in BOARD_RENDERS else ():
                copy(CACHE / f"renders/{render_name(path)}-{kind}.webp", f"renders/{render_name(path)}-{kind}.webp")
        for kind in ("avif", "webp"):
            for width, _ in widths(path, kind):
                copy(CACHE / picture(path, width, kind), picture(path, width, kind))
    for source in SHOTS.glob("*.webp"):
        for width in shot_widths(source.stem):
            copy(CACHE / shot(source.stem, width), shot(source.stem, width))
    return len(jobs)


# --- Output ---------------------------------------------------------------------------

written = set()


def write(path, text):
    out = DIST / path
    out.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode() if isinstance(text, str) else text
    if not out.exists() or out.read_bytes() != data:
        out.write_bytes(data)
    written.add(path)


def copy(src, path):
    write(path, Path(src).read_bytes())


def fill(template, **values):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m[1]]), template)


def nav_groups(site):
    listed = {p for _, pages in config.NAV for p, _ in pages}
    groups = [(name, [(p, label) for p, label in pages if p in site.urls]) for name, pages in config.NAV]
    rest = [(p, site.data[p]["title"]) for p in site.pages if p not in listed]
    current = [g for g in groups if g[0] not in config.ARCHIVE] + ([("More pages", rest)] if rest else [])
    return current + [g for g in groups if g[0] in config.ARCHIVE]


def nav_html(groups, page, here):
    out, archive, inside = [], [], False
    for name, pages in groups:
        current = any(p == page for p, _ in pages)
        items = "".join(f'<li><a href="{relative(page_url(p), here)}"{" aria-current=page" if p == page else ""}>{esc(label)}</a></li>'
                        for p, label in pages)
        if name in config.ARCHIVE:
            archive.append(f"<p>{esc(name)}</p><ul>{items}</ul>")
            inside |= current
        else:
            out.append(f'<details{" open" if current else ""}><summary>{esc(name)}</summary><ul>{items}</ul></details>')
    return "".join(out) + f'<details class="archive"{" open" if inside else ""}><summary>Archive</summary>{"".join(archive)}</details>'


def toc_html(headings):
    items = [(level, text, anchor) for level, text, anchor in headings if level in (2, 3)]
    if len(items) < 2:
        return ""
    if len(items) > 28:
        items = [i for i in items if i[0] == 2]
    links = "".join(f'<li class="l{level}"><a href="#{esc(anchor)}">{esc(text)}</a></li>' for level, text, anchor in items)
    return f'<nav class="toc" aria-label="On this page"><p>On this page</p><ul>{links}</ul></nav>'


BAR = (("documentation", "README.html", "Documentation"), ("board", "board.html", "Board"), ("energy", "energy.html", "Energy"),
       ("bearing", "bearing.html", "Bearing"), ("tools", "tools.html", "Tools"))


def stamp(path):
    """Short content mark for the address of a theme file, so that browsers may keep it until it changes."""
    if path not in STAMPS:
        source = HERE / path if (HERE / path).exists() else DIST / path
        data = stylesheet().encode() if path == "theme/site.css" else source.read_bytes()
        STAMPS[path] = f"{path}?{hashlib.sha1(data).hexdigest()[:8]}"
    return STAMPS[path]


def stylesheet():
    """One file for the browser from the parts in site/theme."""
    font = "fonts/inter-latin.woff2"
    return "".join((HERE / "theme" / f"{part}.css").read_text("utf8") for part in ("site", "tools", "figures", "widgets")).replace(font, stamp("theme/" + font)[6:])


STAMPS = {}


def frame(site, here, title, main, section="", body_class="", scripts=(), drawer=""):
    root = relative("x", here)[:-1]
    bar = "".join(f'<a href="{root}{url}"{" aria-current=true" if key == section else ""}>{label}</a>' for key, url, label in BAR)
    # The first paint waits for the scripts, so a page never shows half drawn; after a reload the old picture stays until then.
    tags = "".join(f'<script src="{root}{stamp(s)}" defer blocking="render"></script>' for s in dict.fromkeys(("theme/camera.js", "theme/site.js", *scripts)))
    # Preview pictures of the interactive pages exist for both themes.
    def duo(m):
        one = lambda cls, name: f'<img class="{cls}" src="{shot(name, SHOT_WIDTHS[0])}" srcset="{", ".join(f"{shot(name, w)} {w}w" for w in shot_widths(name))}"{m[2]}>'
        return f'<span class="duo">{one("day", m[1])}{one("night", m[1] + ".dark")}</span>'
    main = re.sub(r'<img src="theme/shots/([\w-]+)\.webp"([^>]*)>', duo, main)
    return fill(site.template, title=esc(title if title == config.TITLE else f"{title} · {config.TITLE}"), root=root, bar=bar, main=main,
                body=body_class, scripts=tags, drawer=drawer, name=config.TITLE,
                css=stamp("theme/site.css"), font=stamp("theme/fonts/inter-latin.woff2"))


# Before the first paint: place and open groups of the side navigation as on the page before.
KEEP_SIDE = ("<script>{let n=document.currentScript.previousElementSibling,h=n.querySelector('[aria-current]');try{let[t,o]=JSON.parse(sessionStorage.side);"
             "o.forEach((v,i)=>{if(v)n.children[i].open=true});n.scrollTop=t}catch(e){}"
             "let y=h?h.getBoundingClientRect().top-n.getBoundingClientRect().top:0;if(h&&(y<20||y>n.clientHeight-60))n.scrollTop+=y-n.clientHeight/2}</script>")


def build_previews(site, groups, data):
    """What the preview of a link shows: per page and section the heading, the first sentences and a picture."""
    out = {}
    for name, listed in groups:
        for source, _ in listed:
            here, body, parts = page_url(source), site.data[source]["body"], {}
            starts = [(m.start(), m[2]) for m in re.finditer(r'<h([1-4]) id="([^"]+)">', body)]
            for i, (at, anchor) in enumerate(starts):
                level = int(body[at + 2])
                end = next((a for a, _ in starts[i + 1:] if int(body[a + 2]) <= level), len(body)) if level > 1 else len(body)
                part = body[at:end]
                heading = "" if level == 1 else plain_html(re.search(r">(.*?)</h", part, re.S)[1])
                texts = (plain_html(p) for p in re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", part, re.S))
                words = next((t for t in texts if len(t) > 45 and not t.startswith("Status")), "")
                found = re.search(r'<img [^>]*?src="([^"]+)"', part[:9000 if level == 1 else None])
                pic = posixpath.normpath(posixpath.join(posixpath.dirname(here), unquote(found[1]))).replace("-1800.webp", "-900.webp") if found else ""
                entry = [heading, shorten(words, 210), *([pic] if pic else [])]
                parts[anchor] = entry
                if level == 1 or i == 0:
                    parts[""] = entry
            out[here] = [site.data[source]["title"], name, parts]
    places = {}
    for item in data["items"]:
        places[item["id"]] = ["USB-C" if item["id"] == "USB" else f'{item["id"]} {item["name"]}', item["words"][0], "overview", [item["x"], item["y"], item["zoom"] * 1.5]]
    for ref, part in data["parts"].items():
        view = data["views"]["top" if part["side"] == "F" else "bottom"]
        if shape := view["shapes"].get(ref):
            l, t, r, b = (v / 16000 for v in shape[1:])
            nets = sorted({n for _, n in part["pads"] if n})
            places["part-" + ref] = [f'{ref} {part["value"]}', "Nets: " + ", ".join(nets[:8]) if nets else "", view["file"], [round((l + r) / 2, 4), round((t + b) / 2 * 1.6, 4), round(max(1.6, min(7, .34 / max(r - l, b - t))), 2)]]
    places[""] = ["", "Every connector and part of the carrier with contacts, wires and nets.", "overview", [.5, .5, 1]]
    out["board.html"] = ["Board overview", "Interactive", places]
    for url, title, text, shot in (("energy.html", "Energy calculator", "Battery runtime and data volume for your interval, radio and battery.", "energy"),
                                   ("bearing.html", "Bearing diagnosis", "Why a damaged part has its own rhythm, and how the node names it.", "bearing"),
                                   ("hardware/v1/layout.html", "Copper layers", "Copper layers, pads and nets of the carrier and the earlier vibration board.", "layers"),
                                   ("tools/firmware-tour.html", "Firmware tour", "Steps through boot, sensor setup, one block and the USB frame.", "tour"),
                                   ("tools/xyz-live.html", "Live view", "Shows the stream of a connected node: signal, spectrum and position.", "live"),
                                   ("tools/hybrid-lernset.html", "Learned set", "How the node keeps the newest hour exactly and older hours as a histogram.", "learned")):
        out[url] = [title, "Interactive", {"": ["", text, f"theme/shots/{shot}.webp"]}]
    write("previews.js", "PREVIEWS=" + json.dumps(out, ensure_ascii=False, separators=(",", ":")))


def plain_html(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text))).strip()


def shorten(text, limit):
    return text if len(text) <= limit else text[:text.rindex(" ", 0, limit)].rstrip(" ,;:") + " …"


def build_pages(site, groups, dates):
    import tools_page
    order = [p for _, pages in groups for p, _ in pages]
    labels = {p: label for _, pages in groups for p, label in pages}
    group_of = {p: name for name, pages in groups for p, _ in pages}
    for source in site.pages:
        page, here = site.data[source], page_url(source)
        nav, at = nav_html(groups, source, here), order.index(source)
        steps = "".join(f'<a rel="{rel}" href="{relative(page_url(order[k]), here)}"><span>{word}</span>{esc(labels[order[k]])}</a>'
                        for rel, word, k in (("prev", "Previous", at - 1), ("next", "Next", at + 1)) if 0 <= k < len(order))
        live = "".join(f'<li><a href="{relative(url, here)}">{esc(label)}</a></li>' for url, label in config.INTERACTIVE.get(source, []))
        live += "".join(f'<li><a href="#figure-{esc(w["name"])}">{esc(w["title"])}</a></li>' for w in tools_page.widgets(site) if source in [page for page, _, _ in w["pages"]])
        side = (f'<nav class="live" aria-label="Interactive"><p>Interactive</p><ul>{live}</ul></nav>' if live else "") + toc_html(page["headings"])
        date = f"Changed {dates[source]} · " if source in dates else ""
        lang = ' lang="de"' if source in config.GERMAN else ""
        main = (f'<div class="docs"><nav class="side" aria-label="Documentation">{nav}</nav>{KEEP_SIDE}'
                f'<main id="main"{lang}><p class="where">{"Archive · " if group_of[source] in config.ARCHIVE else ""}{esc(group_of[source])}</p><article>{page["body"]}</article>'
                f'<footer class="page-end"><p>{date}Source <code>{esc(source)}</code></p><nav class="steps" aria-label="Neighbouring pages">{steps}</nav></footer></main>'
                f'<div class="aside">{side}</div></div>')
        scripts = [s for s, mark in (("theme/figures.js", "data-live="), ("theme/widgets.js", "data-widget=")) if mark in page["body"]]
        write(here, frame(site, here, page["title"], main, "documentation", "is-docs", scripts, nav))


def build_sources(site):
    import pygments
    from pygments import highlight
    from pygments.formatters import HtmlFormatter
    from pygments.lexers import TextLexer, get_lexer_for_filename
    from pygments.util import ClassNotFound
    form = HtmlFormatter(nowrap=False, linenos="inline", lineanchors="L", anchorlinenos=False, cssclass="code source")
    for path, here in sorted(site.sources.items()):
        text = read(path)
        try:
            lexer = get_lexer_for_filename(path, stripnl=False)
        except ClassNotFound:
            lexer = TextLexer(stripnl=False)
        code = stored("sources", (posixpath.basename(path), text, pygments.__version__), (__file__,), lambda: highlight(text, lexer, form)).replace('id="L-', 'id="L')
        main = (f'<main id="main" class="listing"><h1>{esc(posixpath.basename(path))}</h1>'
                f'<p class="related">{esc(path)} · {len(text.splitlines())} lines · copy of the file at build time</p>{code}</main>')
        write(here, frame(site, here, posixpath.basename(path), main, "documentation"))


def build_search(site, groups, data):
    """Index for theme/search.js: the sections, for every word the sections that contain it, and the places that are found by
    name. The texts for the extracts lie in one file per page, which is loaded when the page is among the results."""
    pages, rows, words, named = [], [], {}, []
    for name, listed in groups:
        for source, label in listed:
            page, texts = site.data[source], []
            pages.append([label, page_url(source), name, page["title"] if page["title"] != label else "", int(name in config.ARCHIVE or source in config.BELOW)])
            if name in config.TERM_GROUPS:
                named += [["term", "", term, label, f"{page_url(source)}#{anchor}", shorten(text, 170), more] for anchor, term, more, text in page["terms"]]
            for anchor, heading, text in page["sections"]:
                at, top = len(rows), heading == page["heading"] and not texts
                if top:
                    heading, text = " ".join(dict.fromkeys((label, page["title"], heading))), f"{page['title']}. {text}" if page["title"] != label else text
                rows.append([len(pages) - 1, "" if top else anchor, "" if top else heading])
                texts.append(text)
                for word in set(re.findall(r"[^\W_]+", (heading + " " + text).lower().replace("wi-fi", "wifi"))):
                    if 1 < len(word) < 25 and not (word.isdigit() and len(word) > 5):
                        words.setdefault(word, []).append(at)
            write(f"search/{len(pages) - 1}.js", f"SEARCH.texts[{len(pages) - 1}]=" + json.dumps(texts, ensure_ascii=False, separators=(",", ":")))
    packed = []
    for word in sorted(words):
        last, steps = 0, []
        for at in words[word]:
            steps.append(base36(at - last))
            last = at
        packed.append(word + " " + " ".join(steps))
    write("search-index.js", "SEARCH=" + json.dumps({"code": stamp("theme/search.js"), "pages": pages, "rows": rows, "places": search_places(site, data) + named, "also": config.synonyms(), "words": "\n".join(packed)},
                                                    ensure_ascii=False, separators=(",", ":")))


def search_places(site, data):
    """[kind, reference, name, where, address, text, further names] of the interactive pages, connections, parts and nets."""
    import tools_page
    parts, found = data["parts"], [["page", "", name, "Interactive", url, text] for url, _, name, text, _ in tools_page.ITEMS]
    found += [["page", "", "Tools", "Interactive", "tools.html", tools_page.ABOUT],
              ["page", "", "Data volume", "Energy calculator", "energy.html#volume", "Payload that reaches CAN Edge and the data a year."],
              ["page", "", "3D demonstration", "Bearing diagnosis", "bearing.html#demo", "A healthy bearing, a growing fault on the outer race and the verdict."]]
    found += [["page", "", w["title"], f"Interactive figure in {w['pages'][0][1]}", w["pages"][0][2], "Interactive figure on " + ", ".join(label for _, label, _ in w["pages"])] for w in tools_page.widgets(site)]
    shown = set()
    for item in data["items"]:
        own = [r for r in dict.fromkeys((item["id"], *item["with"])) if r in parts]
        shown.update(own)
        ref, name = ("USB-C", "") if item["id"] == "USB" else (item["id"], item["name"])
        found.append(["item", ref, name, "Board overview", "board.html#" + item["id"], item["words"][0], [w for r in own for w in (r, parts[r]["value"])]])
    natural = lambda text: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]
    nets = {}
    for ref in sorted(parts, key=natural):
        part = parts[ref]
        own = sorted({net for _, net in part["pads"] if net})
        for net in own:
            nets.setdefault(net, []).append(ref)
        build = {("Fit", "DNP"): ", only in the SPI build", ("DNP", "Fit"): ", only in the DMS build", ("DNP", "DNP"): ", left empty"}.get((part["spi"], part["dms"]), "")
        if ref not in shown:
            found.append(["part", ref, part["value"], "Board overview", "board.html#part-" + ref,
                          ("Top side" if part["side"] == "F" else "Underside") + build + (". Nets " + ", ".join(own) if own else "")])
    found += [["net", net, "net", "Board overview", "board.html#net-" + net, shorten(f"{len(refs)} parts: {', '.join(refs)}", 110)] for net, refs in sorted(nets.items())]
    return found


def base36(n):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = digits[n % 36]
    while n >= 36:
        n //= 36
        out = digits[n % 36] + out
    return out


def build_tools(site):
    """Offline pages of the repository with the header and the themes of this site, and links to its pages."""
    import tool_pages
    write("theme/chrome.css", tool_pages.chrome(stylesheet()))
    for path in config.TOOLS:
        if path in tool_pages.REBUILT:
            continue
        text, here = read(path), config.MOVED.get(path, path)
        if path.endswith(".js"):
            text = tool_pages.edited(path, text)
        if path.endswith(".html"):
            def link(m):
                name, hash_, anchor = m[2].partition("#")
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
                if target in site.urls:
                    return m[1] + relative(site.urls[target], here) + hash_ + anchor + m[3]
                if m[1].startswith("href=") and (ROOT / target).is_file():
                    site.sources[target] = "source/" + target + ".html"
                    return m[1] + relative(site.sources[target], here) + m[3]
                return m[0]
            text = re.sub(r'((?:href=)?["\'])((?:\.\./)*[\w./-]+\.(?:md|py)(?:#[\w-]*)?)(["\'])', link, text)
            text = tool_pages.wrap(site, path, here, text, frame, stamp, relative)
        write(here, text)


def build_custom(site):
    import board
    import tool_pages
    import tools_page
    data = board.collect(read)
    write("theme/board-data.js", "BOARD=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    for path in board.PICTURES:
        site.images.add(path)
    model = re.search(r'<script id="energy-model">(.*?)</script>', read("tools/energy-calculator.html"), re.S)[1]
    write("theme/energy-model.js", model)
    link = lambda target: relative(target, "index.html")

    def include(name, **values):
        text = (HERE / "pages" / name).read_text("utf8")
        # [[doc path#anchor|text]] links a docs page, [[pic path|alt|sizes]] shows a picture.
        text = re.sub(r"\[\[doc ([^|\]]+)\|([^\]]+)\]\]", lambda m: f'<a href="{doc(m[1])}">{m[2]}</a>', text)
        text = re.sub(r"\[\[pic ([^|\]]+)\|([^|\]]*)\|([^\]]+)\]\]", lambda m: pic(m[1], m[2], m[3]), text)
        return fill(text, **values)

    def doc(target):
        path, _, anchor = target.partition("#")
        if anchor and anchor not in site.data[path]["ids"]:
            raise SystemExit(f"no anchor {target}")
        return link(site.urls[path] + ("#" + anchor if anchor else ""))

    def pic(path, alt, sizes):
        site.images.add(path)
        return image_html(path, alt, "index.html", sizes=sizes)

    intro = re.search(r"<p>(.*?)</p>", site.data["README.md"]["body"], re.S)[1]
    write("index.html", frame(site, "index.html", config.TITLE, include(
        "home.html", intro=intro, pins=board.pins(data, link=True),
        stage=board.stage(image_html, eager=True, sizes=board.HERO)), "home", "is-home", ("theme/labels.js", "theme/board-data.js", "theme/stage.js", "theme/home.js")))
    write("board.html", frame(site, "board.html", "Board overview", include(
        "board.html", stage=board.stage(image_html, eager=True), warning=board.warning(site), pins=board.pins(data), film=board.film()), "board", "is-wide",
        ("theme/labels.js", "theme/board-data.js", "theme/camera.js", "theme/stage.js", "theme/board.js")))
    write("energy.html", frame(site, "energy.html", "Energy calculator", include("energy.html"), "energy", "is-wide",
                               ("theme/energy-model.js", "theme/volume.js", "theme/energy.js")))
    write("bearing.html", frame(site, "bearing.html", "Bearing diagnosis", include("bearing.html"), "bearing", "is-wide",
                                ("tools/diagnosis-data.js", "theme/bearing-rules.js", "theme/bearing.js")))
    tool_pages.build(site, frame, write, relative, read, HERE / "pages", data["parts"])
    write("tools.html", frame(site, "tools.html", "Tools", tools_page.render(site, doc), "tools", "is-wide"))
    return data


def check_links(site):
    """Anchors of links between docs pages. Broken ones stop the build in check.py; here they are only listed."""
    broken = []
    for source, page in site.data.items():
        for kind, url in page["links"]:
            if kind != "page" or "#" not in url:
                continue
            path, _, anchor = url.partition("#")
            target = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(path)))[:-5] + ".md" if path else source
            if target in site.data and anchor not in site.data[target]["ids"]:
                broken.append((source, url))
    return broken


def main():
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    start = time.perf_counter()
    site = Site()
    site.template = (HERE / "pages/frame.html").read_text("utf8")
    figures.read_pages({p: read(p) for p in site.pages})
    for source in site.pages:
        site.convert(source)
    dates, day = {}, ""
    for line in git("log", "--format=@%cs", "--name-only", "--", "*.md").splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line and line not in dates:
            dates[line] = day
    groups = nav_groups(site)
    build_tools(site)
    data = build_custom(site)
    build_pages(site, groups, dates)
    build_previews(site, groups, data)
    build_sources(site)
    build_search(site, groups, data)
    for path in site.svgs:
        for name, text in figures.files(path, read(path)).items():
            write(name, text)
    for path in site.files:
        write(path, read(path) if path.endswith(".csv") else (ROOT / path).read_bytes())
    for path in (HERE / "theme").rglob("*"):
        if path.is_file() and path.suffix != ".css":
            copy(path, path.relative_to(HERE).as_posix())
    write("theme/site.css", stylesheet())
    fresh = convert_images(site.images)
    for old in DIST.rglob("*"):                 # files of an earlier build
        if old.is_file() and old.relative_to(DIST).as_posix() not in written:
            old.unlink()
    size = sum((DIST / p).stat().st_size for p in written)
    print(f"{len(site.pages)} pages, {len(site.sources)} source views, {len(site.images)} pictures ({fresh} converted), "
          f"{len(site.svgs)} figures, {size / 1e6:.1f} MB in {time.perf_counter() - start:.1f} s")
    for page in sorted(set(missing_diagrams)):
        print(f"  {page}: diagram not drawn yet, run site/mermaid.py")
    for source, url in check_links(site):
        print(f"  {source}: no anchor for {url}")


if __name__ == "__main__":
    main()
