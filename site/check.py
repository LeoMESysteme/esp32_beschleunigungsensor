#!/usr/bin/env python3
"""Check the finished site in site/dist. Ends with an error when something is wrong.

    python site/check.py

Links, anchors and files of every page; no request to another host; no names, internal addresses, manufacturer documents
or 3D models; board data against README, circuit board and bill of materials; picture calibration of the board views;
scripts against their sources (check.mjs) and the two node tests of the shared models.
"""
import json
import os
import posixpath
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = Path(os.environ.get("SITE_DIST", HERE / "dist")).resolve()
sys.path.insert(0, str(HERE))
import board    # noqa: E402
import config   # noqa: E402

KICAD = Path(os.environ.get("KICAD_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe"))
LOADS = {("link", "href"), ("script", "src"), ("img", "src"), ("source", "srcset"), ("img", "srcset"), ("iframe", "src"), ("object", "data")}
errors = []


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.links, self.loads, self.styles, self.inside = set(), [], [], [], ""
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.inside = tag
        attrs = dict(attrs)
        for key in ("id", "name"):
            if attrs.get(key):
                self.ids.add(attrs[key])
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
    boards = set(board_data()["parts"]) | {i["id"] for i in board_data()["items"]}
    for name, page in pages.items():
        here = posixpath.dirname(name)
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
    return [(data["pages"][row[0]][1], row[1]) for row in data["rows"]]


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


MEASURE = """
import json, sys
from PIL import Image
out = {}
for name, path, left, top, mm, height in json.loads(sys.argv[1]):
    im = Image.open(path).convert("L")
    im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
    def edge(points):                              # largest step of brightness along a line of points
        v = [sum(im.getpixel((min(1799, x + a * dy), y + a * dx)) for a in range(-4, 5)) for x, y, dx, dy in points]
        steps = [abs(v[i + 3] - v[i - 3]) for i in range(3, len(v) - 3)]
        limit = max(steps) * .5
        return next(i for i, s in enumerate(steps) if s >= limit) + 3
    y, x = round(top + height * mm * .62), round(left + 14 * mm)
    bottom = round(top + height * mm)
    out[name] = [left - 40 + edge([(round(left) - 40 + i, y, 1, 0) for i in range(80)]) - left,
                 -40 + edge([(x, round(top) - 40 + i, 0, 1) for i in range(80)]),
                 40 - edge([(x, bottom + 40 - i, 0, 1) for i in range(80)])]
print(json.dumps(out))
"""


def check_views():
    if not KICAD.exists():
        return "skipped, KiCad 10 not found"
    jobs = [[name, str(ROOT / path), left, top, mm, board.BOARD[1]] for name, (path, left, top, mm) in board.VIEWS.items()]
    done = subprocess.run([str(KICAD), "-c", MEASURE, json.dumps(jobs)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        errors.append("board views: " + done.stderr.strip().splitlines()[-1])
        return "failed"
    worst = 0
    for name, offsets in json.loads(done.stdout).items():
        worst = max(worst, *map(abs, offsets))
        if max(map(abs, offsets)) > 12:             # 0.5 mm
            errors.append(f"board view {name}: outline is off by {offsets} pixels at 1800 pixels width")
    return f"{len(jobs)} pictures, board outline within {worst / 23.87:.2f} mm"


def check_scripts():
    environment = {**os.environ, "PYTHON": sys.executable}
    done = subprocess.run(["node", "--test", "site/check.mjs", "tests/test_energy_calculator.mjs", "tests/test_diagnosis_data.mjs"], cwd=ROOT, env=environment,
                          capture_output=True, text=True, encoding="utf8", stdin=subprocess.DEVNULL)
    if done.returncode:
        errors.append("node tests failed:\n" + done.stdout[-3000:])
    passed = re.search(r"pass (\d+)", done.stdout)
    return f"{passed[1] if passed else 0} tests passed"


if __name__ == "__main__":
    checks = {"Pages": check_pages, "Content": check_content, "Board data": check_board, "Board views": check_views, "Scripts": check_scripts}
    with ThreadPoolExecutor() as pool:
        for name, result in zip(checks, [pool.submit(f) for f in checks.values()]):
            print(f"{name}: {result.result()}")
    for error in errors:
        print("ERROR", error)
    sys.exit(bool(errors))
