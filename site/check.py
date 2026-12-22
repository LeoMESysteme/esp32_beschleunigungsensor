#!/usr/bin/env python3
"""Check the finished site in site/dist. Ends with an error when something is wrong.

    python site/check.py

Links, anchors and files of every page; no request to another host; no names, internal addresses, manufacturer documents
or 3D models; no assistant named; order of the headings, double anchors and pictures without a description (only a note); board data against README, circuit board and bill of materials; picture calibration of the board views;
scripts against their sources (check.mjs) and the two node tests of the shared models.
"""
import json
import os
import posixpath
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = Path(os.environ.get("SITE_DIST", HERE / "dist")).resolve()
sys.path.insert(0, str(HERE))
import board    # noqa: E402
import check_figures  # noqa: E402
import config   # noqa: E402
import layers   # noqa: E402

KICAD = Path(os.environ.get("KICAD_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe"))
LOADS = {("link", "href"), ("script", "src"), ("img", "src"), ("source", "srcset"), ("img", "srcset"), ("iframe", "src"), ("object", "data")}
# The assistants that no file of the site may name, written so that this file does not name them either.
ASSISTANTS = re.compile(rb"cl[a]ude|cod[e]x", re.I)
errors, notes = [], []            # notes are printed, but do not stop the publication


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.links, self.loads, self.styles, self.inside = set(), [], [], [], ""
        self.double, self.levels, self.unnamed = [], [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.inside = tag
        attrs = dict(attrs)
        for key in ("id", "name"):
            if attrs.get(key):
                if key == "id" and attrs[key] in self.ids:
                    self.double.append(attrs[key])
                self.ids.add(attrs[key])
        if re.fullmatch("h[1-6]", tag):
            self.levels.append(int(tag[1]))
        if tag == "img" and "alt" not in attrs:
            self.unnamed.append(attrs.get("src", ""))
        if attrs.get("style"):
            self.styles.append(attrs["style"])
        for key, value in attrs.items():
            if (tag, key) in LOADS and value is not None:
                self.loads += [part.split()[0] for part in value.split(",") if part.strip()] if key == "srcset" else [value]
            elif tag == "a" and key == "href" and value is not None:
                self.links.append(value)

    def handle_data(self, data):
        if self.inside == "style":
            self.styles.append(data)

    def handle_endtag(self, tag):
        self.inside = ""


def check_pages():
    files = {p.relative_to(DIST).as_posix() for p in DIST.rglob("*") if p.is_file()}
    pages = {name: Page((DIST / name).read_text("utf8")) for name in files if name.endswith(".html")}
    links = anchors = 0
    docs = {source[:-3] + ".html" for _, listed in config.NAV for source, _ in listed}
    boards = set(board_data()["parts"]) | {i["id"] for i in board_data()["items"]}
    for name, page in pages.items():
        here = posixpath.dirname(name)
        if name in docs:
            notes.extend(f"{name}: a level {b} heading follows level {a}" for a, b in zip(page.levels, page.levels[1:]) if b > a + 1)
            notes.extend(f"{name}: anchor {anchor} stands twice" for anchor in page.double)
        notes.extend(f"{name}: picture without a description: {src}" for src in page.unnamed)
        styles = [u for css in page.styles for u in re.findall(r"url\(['\"]?([^)'\"]+)", css)]
        for url in page.loads + styles:
            if url.startswith(("data:", "#")):
                continue
            links += 1
            target = posixpath.normpath(posixpath.join(here, unquote(url.split("?")[0].split("#")[0])))
            if re.match(r"(?:[a-z]+:)?//", url):
                errors.append(f"{name}: loads from another host: {url}")
            elif target not in files:
                errors.append(f"{name}: missing file {url}")
        for url in page.links:
            if re.match(r"(https?|mailto|data):", url):
                continue
            links += 1
            path, _, anchor = url.partition("#")
            path = path.split("?")[0]
            target = posixpath.normpath(posixpath.join(here, unquote(path))) if path else name
            if target not in files:
                errors.append(f"{name}: dead link {url}")
            elif anchor and target in pages:
                anchors += 1
                anchor = unquote(anchor)
                if anchor not in pages[target].ids and not (target == "board.html" and anchor.split("/")[-1] in boards):
                    errors.append(f"{name}: dead anchor {url}")
    entries = 0
    for page, anchor in search_targets():
        entries += 1
        if page not in pages or anchor and anchor not in pages[page].ids:
            errors.append(f"search index: dead entry {page}#{anchor}")
    return f"{len(pages)} pages, {links} links and files, {anchors} anchors, {entries} search entries"


def search_targets():
    text = (DIST / "search-index.js").read_text("utf8")
    data = json.loads(text.partition("=")[2])
    return [(data["pages"][row[0]][1], row[1]) for row in data["rows"]] + [tuple(p[4].split("#")) for p in data["places"] if p[0] == "term"]


def check_content():
    scanned = 0
    for path in DIST.rglob("*"):
        name = path.relative_to(DIST).as_posix()
        if path.suffix.lower() in (".step", ".stp", ".glb", ".gltf", ".wrl", ".blend", ".ttf", ".otf", ".kicad_pcb"):
            errors.append(f"{name}: file type must not be shipped")
        if "docs/lokal" in name:                    # the pages may name this local folder, its files stay out
            errors.append(f"{name}: local file")
        if path.suffix == ".pdf" and name not in config.DOWNLOADS:
            errors.append(f"{name}: document is not on the download list")
        if path.suffix in (".html", ".js", ".css", ".svg", ".csv"):
            scanned += 1
            text = path.read_text("utf8")
            for pattern in config.FORBIDDEN:
                if found := re.search(pattern, text, re.I):
                    errors.append(f"{name}: contains {found[0]!r}")
            if path.suffix != ".html" and (found := re.search(r"@import|url\(['\"]?(?:https?:)?//[^)]*|(?:fetch|importScripts|Worker|WebSocket|sendBeacon)\(\s*[\"'`](?:https?:|wss?:)?//[^\"'`]*", text)):
                errors.append(f"{name}: request to another host: {found[0][:80]}")
    return f"{scanned} text files without private data or requests to other hosts"


def check_assistants():
    """Contents and names of all files: pages, search index, source views, figures and pictures with their metadata."""
    files = [p for p in DIST.rglob("*") if p.is_file()]
    for path in files:
        name = path.relative_to(DIST).as_posix()
        if found := ASSISTANTS.search(name.encode()):
            errors.append(f"{name}: file name contains {found[0].decode()!r}")
        data = re.sub(rb"[A-Za-z0-9+/]{200,}", b"", path.read_bytes())      # embedded pictures and models can hold any letters
        if found := ASSISTANTS.search(data):
            errors.append(f"{name}: names an assistant: {data[max(0, found.start() - 40):found.end() + 40].decode('utf8', 'replace')!r}")
    return f"{len(files)} files name no assistant"


def board_data():
    return json.loads((DIST / "theme/board-data.js").read_text("utf8").partition("=")[2])


def check_board():
    data, readme = board_data(), (ROOT / board.README).read_text("utf8")
    items, parts = {i["id"]: i for i in data["items"]}, data["parts"]
    count = 0

    def same(what, shown, source):
        nonlocal count
        count += 1
        if shown != source:
            errors.append(f"board: {what}: shows {shown!r}, source {source!r}")

    # Name of a contact in the README against the net the circuit board has on that pad.
    nets = {"Switched 3.3 V": "ENC_3V3", "GND": "GND", "A": "PULSE_A", "B": "PULSE_B", "BAT+": "BAT_IN", "XIAO TX": "TX", "XIAO RX": "RX", "Unused": ""}
    for ref in ("P1", "P2", "P5"):
        for number, colour, _, name, net in items[ref]["table"]["rows"]:
            same(f"{ref} contact {number}", net, nets[name])
            same(f"{ref} pad {number}", dict(parts[ref]["pads"]).get(number, ""), net)
            if ref != "P5":
                same(f"{ref} wire {number}", colour is None, name == "Unused")
            row = next(line for line in readme.splitlines() if line.startswith(f"| {ref} |"))
            same(f"{ref} contact {number} in README", f"{number} {name}".lower() in row.lower(), True)
    for number, colour, name, spi, dms in items["P4"]["table"]["rows"]:
        same(f"P4 lead {number}", f"| {number} | {name} | {spi} | {dms} |" in readme and colour == name.lower(), True)
        same(f"P4 pad {number}", dict(parts["P4"]["pads"])[number], "GND" if number == "4" else f"SENSOR_{number}")
    # The pin map of the README against the nets at the module.
    order = [net for _, net in parts["U1"]["pads"]]
    listed = [n.strip() for row in items["XIAO"]["table"]["rows"] for n in re.split(r", (?=[A-Z_]+\b)", re.sub(r", verify.*", "", row[2]))]
    same("XIAO nets", sorted(listed), sorted(n for n in order if n not in ("V3", "GND", "VBUS")))
    # Every fitted part of the bill of materials is on the board view, on the right side.
    pcb = board.footprints((ROOT / board.V1 / "carrier/carrier.kicad_pcb").read_text("utf8"))
    for ref, part in parts.items():
        same(f"{ref} side", part["side"], pcb[ref]["side"])
        x0, y0, x1, y1 = part["box"]
        same(f"{ref} on the board", -1 < x0 < x1 < 56 and -1 < y0 < y1 < 31, True)
    return f"{len(parts)} parts, {count} comparisons with README, circuit board and bill of materials"


def check_views():
    """Outlines of the renders against the pads of the circuit board: the middle of a fitted part lies over its pads."""
    data, worst, count, pads = board_data(), 0, 0, 0
    copper = json.loads((DIST / "theme/layers-data.js").read_text("utf8").partition("=")[2])["carrier"]
    names, (dx, dy) = [n[0] for n in copper["nets"]], (100 - layers.SHIFT[0], 80 - layers.SHIFT[1])      # the two have different corners
    if lost := {net for p in data["parts"].values() for _, net in p["pads"] if net} - set(names):
        errors.append(f"board: nets without a place in the copper layers: {sorted(lost)}")
    for name, view in data["views"].items():
        if name == "case":                          # seen at an angle, leads and case hide parts
            continue
        for ref, (_, left, top, right, bottom) in view["shapes"].items():
            part = data["parts"].get(ref)
            if not part or ref == "U1":             # the USB receptacle of the module is a shape of its own
                continue
            x, y = board.project(view["back"], (left + right) / 2 / board.UNITS, (top + bottom) / 2 / board.UNITS * 1.6)
            x0, y0, x1, y1 = part["box"]
            off = max(abs(x - (x0 + x1) / 2), abs(y - (y0 + y1) / 2))
            worst, count = max(worst, off), count + 1
            if off > .35:
                errors.append(f"board view {name}: outline of {ref} is {off:.2f} mm beside its pads")
        # Pads by themselves, as a net shows them, against the pads of the copper layers, which come from KiCad's own reader.
        for ref, part in data["parts"].items():
            if part["side"] != view["face"] and not part.get("through"):
                continue
            drawn = (view["pads"].get(ref) or view["shapes"].get(ref, [""])[0]).split("z")
            for i, (number, net) in enumerate(part["pads"]):
                left, top, right, bottom = board.bounds(drawn[i] + "z") if i < len(drawn) and drawn[i] else (0, 0, 0, 0)
                x, y = board.project(view["back"], (left + right) / 2 / board.UNITS, (top + bottom) / 2 / board.UNITS * 1.6)
                near = min((max(abs(x - p[4] / 100 + dx), abs(y - p[5] / 100 + dy)) for p in copper["pads"] if p[0] == ref and p[1] == number and (p[2] < 0 or names[p[2]] == net)), default=99)
                pads += 1
                if near > .06:
                    errors.append(f"board view {name}: pad {number} of {ref} on {net or 'no net'} is {near:.2f} mm beside the copper")
        missing = [r for r, p in data["parts"].items() if p["side"] == view["face"] and r not in view["shapes"] and not r.startswith("H")]
        if missing:
            errors.append(f"board view {name}: no outline for {missing}")
    lost = {n for i in data["items"] for n in i["with"]} - set(data["views"]["case"]["shapes"]) - {"P4"}
    if lost:
        errors.append(f"open case: no outline for {sorted(lost)}")
    for file in {v["file"] for v in data["views"].values()} | {s["file"] for s in data["scenes"]}:
        if not (HERE / f"renders/{file}.avif").exists():
            errors.append(f"site/renders/{file}.avif is missing, run site/render.py {file}")
    return f"{count} outlines within {worst:.2f} mm of their pads, {pads} pads at their copper"


def check_scripts():
    pages = "".join(p.read_text("utf8") for p in (DIST / "docs").rglob("*.html")) + "".join(p.read_text("utf8") for p in [*DIST.glob("*.html"), *(DIST / "hardware").rglob("*.html")])
    for figure, (name, *_) in config.WIDGETS.items():
        if f'data-widget="{name}"' not in pages:
            errors.append(f"interactive figure {name}: no page shows {figure}")
        for file in (f"theme/widgets/{name}.js", f"widget-tests/{name}.mjs"):
            if not (HERE / file).exists():
                errors.append(f"interactive figure {name}: site/{file} is missing")
    environment = {**os.environ, "PYTHON": sys.executable}
    done = subprocess.run(["node", "--test", "site/check.mjs", "site/check_tools.mjs", "tests/test_energy_calculator.mjs", "tests/test_diagnosis_data.mjs",
                           *(f"site/widget-tests/{name}.mjs" for name in sorted({w[0] for w in config.WIDGETS.values()}))], cwd=ROOT, env=environment,
                          capture_output=True, text=True, encoding="utf8", stdin=subprocess.DEVNULL)
    if done.returncode:
        errors.append("node tests failed:\n" + done.stdout[-3000:])
    passed = re.search(r"pass (\d+)", done.stdout)
    return f"{passed[1] if passed else 0} tests passed"


CHECKS = {"Figures": lambda: check_figures.run(DIST, errors), "Pages": check_pages, "Content": check_content, "Assistants": check_assistants, "Board data": check_board, "Board views": check_views, "Scripts": check_scripts}


def run(name):
    """One check in a process of its own: (what it covered, its errors, its notes)."""
    errors.clear(), notes.clear()
    return CHECKS[name](), list(errors), list(notes)


if __name__ == "__main__":
    found = []
    with ProcessPoolExecutor(len(CHECKS)) as pool:
        for name, (covered, wrong, remarks) in zip(CHECKS, pool.map(run, CHECKS)):
            print(f"{name}: {covered}")
            for remark in remarks:
                print("  note", remark)
            found += wrong
    for error in found:
        print("ERROR", error)
    sys.exit(bool(found))
