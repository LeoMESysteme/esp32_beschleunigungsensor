"""Data and fixed markup of the interactive board overview.

Contacts, nets, positions and part values are read from hardware/v1 at build time: the connector and pin tables of
README.md, the net of every pad from carrier.kicad_pcb, values and builds from bom.csv, wire colours from
wire_shapes.py and the picture positions of the labels from photo-overview.json. Only the short explanations are
written here.
"""
import ast
import csv
import html
import io
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
V1 = "hardware/v1/"
README, FIT, VERIFY = V1 + "README.md", V1 + "fit.md", V1 + "verification/README.md"

# Pictures of the stage: render (site/renders, made by render.py), docs picture with the same view, board face, text.
VIEWS = {
    "case": ("overview", V1 + "renders/photo-overview.jpg", "F", "Render of the open enclosure from above with battery, speed and sensor cables at the carrier"),
    "top": ("carrier-top", V1 + "renders/photo-carrier-top.jpg", "F", "Render of the carrier from above, SPI build"),
    "dms": ("carrier-dms-top", V1 + "renders/photo-carrier-dms-top.jpg", "F", "Render of the carrier from above, DMS build"),
    "bottom": ("carrier-bottom", V1 + "renders/photo-carrier-bottom.jpg", "B", "Render of the underside of the carrier"),
    "bare-top": ("layout-top", V1 + "renders/photo-layout-top.jpg", "F", "Render of the bare board from above, copper visible"),
    "bare-bottom": ("layout-bottom", V1 + "renders/photo-layout-bottom.jpg", "B", "Render of the underside of the bare board, copper visible"),
}
UNITS = 16000                       # width of a picture in the outlines, see trace.py
SCENES = [
    (V1 + "renders/photo-enclosure-closed.jpg", "Closed", "The closed case with the M8 cable, battery and speed cable.", FIT, "Enclosure fit"),
    (V1 + "renders/photo-enclosure-top.jpg", "Straight from above", "The open case without perspective. The leads clear the lid by 0.92 mm.", FIT + "#nominal-clearances", "Nominal clearances"),
    (V1 + "renders/photo-enclosure-floor.jpg", "Antenna on the floor", "The carrier is taken out. The antenna film lies flat on the case floor, one corner is cut off.", FIT + "#antenna", "Antenna"),
    (V1 + "renders/photo-enclosure-usb.jpg", "USB-C opening", "The wall opening is 9.2 × 3.5 mm and passes the receptacle shell.", FIT + "#usb-c-access", "USB-C access"),
    (V1 + "renders/photo-m8-socket.jpg", "M8 socket", "The six-pole Binder socket for the external sensor.", FIT + "#cable-entries", "Cable entries"),
    (V1 + "renders/photo-p4-detail.jpg", "Leads at P4", "Each lead is soldered into the hole with its contact number.", FIT + "#cable-entries", "Cable entries"),
]
OVERVIEW = VIEWS["case"][1]
PICTURES = [*(v[1] for v in VIEWS.values()), *(s[0] for s in SCENES)]
# What lights up for a connection beside the part of the same name.
TOGETHER = {"P1": ["P1", "P1 cable"], "P2": ["P2", "P2 cable"], "P4": ["m8-socket", "P4 cable", "P4"], "ANT": ["antenna"], "XIAO": ["U1", "USB"]}

# Connections view: label, short name, picture targets, zoom, explanation, links. Facts come from the linked pages.
CONNECTIONS = [
    ("P2", "Battery", ["P2"], 2.1,
     ["The battery input runs through the diode D1 and the fuse F1 to the converter U3.",
      "For work on the bench with USB, leave P2 disconnected and R1 open."],
     [(README + "#connectors", "Connectors and battery warning"), (README + "#power-and-control", "Power and control"), (FIT + "#cable-entries", "Cable entries")]),
    ("P1", "Speed", ["P1"], 2.1,
     ["Two-channel speed input. U4 switches the encoder supply, U5 and U6 are Schmitt triggers for the channels.",
      "Confirm the encoder levels and the power source before fitting the open-collector option."],
     [(README + "#power-and-control", "Power and control"), (V1 + "verification/spice.md#1-speed-inputs-a-and-b-thresholds", "Thresholds of the speed inputs"), (FIT + "#cable-entries", "Cable entries")]),
    ("P4", "Sensor on M8", ["M8", "P4 1", "P4 6"], 1.8,
     ["The six leads of the M8 socket are soldered. The parts on the board decide which sensor fits: IIS3DWB over SPI or a strain-gauge bridge (DMS).",
      "Changing the cable alone cannot switch the mode."],
     [(README + "#shared-sensor-port-p4", "Shared sensor port P4"), (FIT + "#cable-entries", "Soldering the leads"), (V1 + "verification/p4-sensoranschluss.md", "Wiring and assembly notes (German)")]),
    ("USB", "USB-C", ["USB"], 2.0,
     ["Supply, data and flashing on the bench. Keep USB and battery tests separate until the power paths are validated.",
      "The opening in the case wall has to match the height of the soldered receptacle."],
     [(FIT + "#usb-c-access", "USB-C access"), ("docs/usb-schnittstellen.md", "USB, shell and data formats"), ("docs/quickstart.md", "Quickstart")]),
    ("P5", "Service UART", ["P5"], 2.6,
     ["Three-pin header with 3.3 V levels for service work. TX and RX are named from the XIAO's side."],
     [(README + "#connectors", "Connectors"), (README + "#mcu-pin-map", "MCU pin map")]),
    ("ANT", "Antenna slot", ["ANT"], 2.3,
     ["The coax passes a 4.6 × 2.6 mm slot to the antenna, which lies flat on the case floor under the board.",
      "Radio is the open risk: expect detuning and less range, and compare the signal strength before ordering boards."],
     [(FIT + "#antenna", "Antenna: position, cut and risk")]),
    ("XIAO", "Seeed XIAO ESP32S3", ["XIAO"], 1.7,
     ["The processor module with Wi-Fi. Its pads carry these signals on the carrier."],
     [(README + "#mcu-pin-map", "MCU pin map"), ("docs/hardware/xiao-esp32s3-pinout.md", "XIAO pinout"), ("docs/firmware/datenpfad-und-verarbeitung.md", "Data path in the firmware")]),
    ("U12", "Bridge converter", ["U12"], 2.2,
     ["ADS1234 for strain-gauge bridges. Only the DMS build fits it, so its pads are empty in this picture.",
      "It uses channel 1 at gain 128 and 10 samples per second."],
     [(VERIFY + "#dms-configuration-and-bench-checks", "DMS configuration and bench checks"), (README + "#shared-sensor-port-p4", "SPI and DMS build")]),
    ("U2", "Port expander", ["U2"], 2.6,
     ["TCA6408A on the I²C bus. It switches the supplies of encoder, SD memory and sensor and controls the bridge converter."],
     [(README + "#power-and-control", "Power and control")]),
    ("U3", "Battery converter", ["U3"], 2.6,
     ["TPS63031, makes 3.3 V from the battery. R1 separates its output from the 3.3 V rail of the XIAO.",
      "Check regulation, sleep current and back-feed before fitting R1."],
     [(README + "#power-and-control", "Power and control"), ("docs/firmware/interval-energy-budget.md", "Energy budget")]),
]
WIRE_NAMES = {"red": "Red", "black": "Black", "yellow": "Yellow", "green": "Green"}


def table_after(text, heading):
    """Rows of the first Markdown table below a heading."""
    part = text.split("\n" + heading + "\n", 1)[1]
    rows = [[c.strip().strip("*`") for c in line.strip().strip("|").split("|")]
            for line in re.search(r"(?:^\|.*\n)+", part, re.M)[0].splitlines()]
    return rows[2:]


def contacts(cell):
    """'1 switched 3.3 V, 2 GND' as [(1, 'Switched 3.3 V'), ...]"""
    return [(n, name[0].upper() + name[1:]) for n, name in re.findall(r"(\d) ([^,]+)", cell)]


def cable_wires(source):
    """Wire colours of the battery and speed cable as modelled in wire_shapes.py."""
    found = {}
    for ref, colours in re.findall(r"^(P\d)_WIRES = (\(.*?\))", source, re.M):
        found[ref] = list(ast.literal_eval(colours))
    return found


def footprints(text):
    """Every footprint of the board: value, side, pads with net, and the box around its pads in study coordinates."""
    out = {}
    for block in re.findall(r"\n\t\(footprint .*?\n\t\)", text, re.S):
        ref = re.search(r'\(property "Reference" "([^"]+)"', block)
        at = re.search(r"\n\t\t\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)", block)
        if not ref or not at:
            continue
        x, y, turn = float(at[1]), float(at[2]), math.radians(float(at[3] or 0))
        pads, box, outline, bare = [], [], [], []       # the outline has the numbered pads first, in the order of pads
        for pad in re.findall(r'\n\t\t\(pad .*?\n\t\t\)', block, re.S):
            number = re.match(r'\s*\(pad "([^"]*)"', pad)[1]
            px, py, pa = re.search(r"\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)", pad).groups()
            w, h = map(float, re.search(r"\(size ([-\d.]+) ([-\d.]+)\)", pad).groups())
            if round(float(pa or 0)) % 180 == 90:       # pad angles are absolute
                w, h = h, w
            cx = x + float(px) * math.cos(turn) + float(py) * math.sin(turn)
            cy = y - float(px) * math.sin(turn) + float(py) * math.cos(turn)
            box += [(cx - w / 2, cy - h / 2), (cx + w / 2, cy + h / 2)]
            kind, ratio = re.search(r'\(pad "[^"]*" \w+ (\w+)', pad)[1], re.search(r"\(roundrect_rratio ([\d.]+)\)", pad)
            radius = min(w, h) * (.5 if kind in ("circle", "oval") else float(ratio[1]) if ratio else 0)
            (outline if number else bare).append(rounded(cx - 100, cy - 80, w, h, radius))
            net = re.search(r'\(net \d+ "([^"]*)"\)', pad)
            if number:
                pads.append([number, "" if not net or net[1].startswith("unconnected") else net[1].lstrip("/")])
        if box:
            xs, ys = [p[0] - 100 for p in box], [p[1] - 80 for p in box]
            out[ref[1]] = {"pads": pads, "outline": outline + bare, "through": bool(re.search(r'\(pad "[^"]+" thru_hole', block)), "box": [round(v, 2) for v in (min(xs), min(ys), max(xs), max(ys))],
                           "side": "B" if '(layer "B.Cu")' in block[:400] else "F"}
    return out


def rounded(x, y, w, h, r):
    """Rectangle with round corners as points."""
    points = []
    for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        turns = range(0, 91, 18 if r > .5 else 30) if r else (0,)
        points += [(x + sx * (w / 2 - r) + r * math.cos(math.radians(start + a)), y + sy * (h / 2 - r) + r * math.sin(math.radians(start + a))) for a in turns]
    return points


def project(m, x, y):
    """Board millimetres to picture coordinates 0..1."""
    w = m[6] * x + m[7] * y + m[8]
    return (m[0] * x + m[1] * y + m[2]) / w, (m[3] * x + m[4] * y + m[5]) / w


def inverse(m):
    a, b, c, d, e, f, g, h, i = m
    out = [e * i - f * h, c * h - b * i, b * f - c * e, f * g - d * i, a * i - c * g, c * d - a * f, d * h - e * g, b * g - a * h, a * e - b * d]
    return [float(f"{v / out[8]:.8g}") for v in out]


def path(points):
    xy = [(round(u * UNITS), round(v * UNITS)) for u, v in points]        # both axes in picture widths
    steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(xy, xy[1:])]
    return f"M{xy[0][0]} {xy[0][1]}l" + " ".join(f"{x} {y}" for x, y in steps if x or y) + "z"


def bounds(d):
    """Box around a path of relative steps: left, top, right, bottom."""
    xs, ys = [], []
    for start, steps in re.findall(r"M([\d-]+ [\d-]+)l([^z]*)z", d):
        x, y = map(int, start.split())
        xs.append(x), ys.append(y)
        numbers = list(map(int, steps.split()))
        for dx, dy in zip(numbers[::2], numbers[1::2]):
            x, y = x + dx, y + dy
            xs.append(x), ys.append(y)
    return [min(xs), min(ys), max(xs), max(ys)]


def outlines(boards, parts):
    """For every view the visible outline of each part; where the part is not fitted, its pads. Pads are listed by themselves
    when they are not the outline, also those that go through the board to this side."""
    traced, out = json.loads((HERE / "renders/shapes.json").read_text("utf8")), {}
    for name, (render, docs, face, text) in VIEWS.items():
        view = traced[render]
        to = view["to"][face]
        shapes = {k: d for k, d in view["shapes"].items() if k not in ("board", "case", "screws")}
        pads = {}
        for ref in [*parts, *(["P4"] if name != "case" else [])]:      # in the case its holes are under the leads
            if ref in boards and (boards[ref]["side"] == face or boards[ref]["through"]) and not re.match(r"H\d", ref):
                pads[ref] = "".join(path([(u, v * 5 / 8) for u, v in (project(to, x, y) for x, y in pad)]) for pad in boards[ref]["outline"])
                if boards[ref]["side"] == face:
                    shapes.setdefault(ref, pads[ref])
        mm = round((project(to, 31, 15)[0] - project(to, 30, 15)[0]) * UNITS)
        out[name] = {"file": render, "px": pixels(render), "alt": text, "face": face, "to": to, "back": inverse(to), "mm": mm,
                     "pads": {k: d for k, d in pads.items() if shapes.get(k) != d}, "shapes": {k: [d, *bounds(d)] for k, d in shapes.items()}}
    return out


def pixels(render):
    """Width of a picture in site/renders, from the size box of the AVIF file."""
    data = (Path(__file__).with_name("renders") / f"{render}.avif").read_bytes()[:4000]
    return max(int.from_bytes(data[m.end() + 4:m.end() + 8], "big") for m in re.finditer(b"ispe", data))


def collect(read):
    readme = read(README)
    boards = footprints(read(V1 + "carrier/carrier.kicad_pcb"))
    at = json.loads(read(V1 + "renders/photo-overview.json"))
    wires = cable_wires(read(V1 + "3d/wire_shapes.py"))
    connectors = {row[0]: row for row in table_after(readme, "## Connectors")}
    tables = {}
    for ref in ("P1", "P2", "P5"):
        rows = []
        for number, name in contacts(connectors[ref][2]):
            colour = wires.get(ref, [None] * 5)[int(number) - 1]
            rows.append([number, colour, WIRE_NAMES.get(colour, ""), name, net_of(boards[ref], number)])
        tables[ref] = {"head": ["", "Wire", "Contact", "Net"] if ref in wires else ["", "Contact", "Net"], "rows": rows, "wires": ref in wires}
    tables["P4"] = {"head": ["", "Wire", "SPI build", "DMS build"], "wires": True, "rows": [
        [number, wire.lower(), wire, spi, dms] for number, wire, spi, dms in table_after(readme, "### Shared sensor port P4")]}
    tables["XIAO"] = {"head": ["Pad", "GPIO", "Net or function"], "rows": table_after(readme, "## MCU pin map")}
    parts = {}
    for row in csv.DictReader(io.StringIO(read(V1 + "carrier/bom.csv"))):
        ref, found = row["Reference"], boards.get(row["Reference"])
        if found:
            parts[ref] = {"value": row["Value or candidate"], "side": row["Side"], "spi": row["Assembly"], "dms": row["DMS assembly"],
                          "box": found["box"], "pads": found["pads"], **({"through": True} if found["through"] else {})}
    for ref in ("U12", "U2", "U3"):
        tables[ref] = {"head": ["Pad", "Net"], "rows": [p for p in parts[ref]["pads"] if p[1]], "long": True}
    items = []
    for ref, name, targets, zoom, words, links in CONNECTIONS:
        x, y = (sum(at[t][i] for t in targets) / len(targets) for i in (0, 1))
        pin = at["M8 left"] if ref == "P4" else at[targets[0]]
        items.append({"id": ref, "name": name, "x": round(x, 4), "y": round(y, 4), "pin": pin, "zoom": zoom, "words": words, "with": TOGETHER.get(ref, [ref]),
                      "links": [[page_link(t), label] for t, label in links], "table": tables.get(ref)})
    scenes = [{"file": path.rsplit("photo-", 1)[1][:-4], "px": pixels(path.rsplit("photo-", 1)[1][:-4]), "name": name, "text": text, "link": [page_link(t), label]} for path, name, text, t, label in SCENES]
    return {"items": items, "parts": parts, "views": outlines(boards, parts), "scenes": scenes}


def net_of(part, number):
    return next((net for n, net in part["pads"] if n == number), "")


def page_link(target):
    path, _, anchor = target.partition("#")
    return path[:-3] + ".html" + ("#" + anchor if anchor else "")


def link_targets():
    """Every docs page and anchor used here, for check.py."""
    return [t for *_, links in CONNECTIONS for t, _ in links] + [s[3] for s in SCENES]


def pins(data, link=False):
    out = []
    for item in data["items"]:
        x, y = item["pin"]
        label = f'<b>{item["id"]}</b><span>{html.escape(item["name"])}</span>' if item["id"] != "USB" else "<b>USB-C</b>"
        tag = f'a href="board.html#{item["id"]}"' if link else 'button type="button"'
        out.append(f'<{tag} class="pin pin-{item["id"]}" style="left:{x * 100:.2f}%;top:{y * 100:.2f}%" data-id="{item["id"]}">{label}</{tag[:tag.index(" ")]}>')
    return "".join(out)


def film():
    """Buttons for the pictures of the case."""
    return "".join(f'<li><button type="button" data-shot="shot-{i}"><img src="renders/{path.rsplit("photo-", 1)[1][:-4]}-900.webp" width="900" height="562" alt="" loading="lazy" decoding="async"><span>{html.escape(name)}</span></button></li>'
                   for i, (path, name, *_) in enumerate(SCENES))


HERO = ("(min-width: 1281px) min(84.4vw, 169vh - 230px, 1587px), (min-width: 861px) min(100vw, max(512px, 160vh - 435px)), "
        "min(150vw, max(549px, 183vh - 238px))")               # width of the picture on the landing page, see --high in site.css


def stage(image_html, eager, sizes="(min-width: 1100px) 70vw, 100vw"):
    return image_html(OVERVIEW, VIEWS["case"][3], "board.html",
                      eager=eager, sizes=sizes)


def warning(site):
    """The battery warning exactly as the hardware page has it."""
    body = site.data[README]["body"]
    found = re.search(r'<aside class="callout warning">.*?</aside>', body, re.S)[0]
    if "Never plug the battery into P1" not in found:
        raise SystemExit("board overview: the battery warning of hardware/v1/README.md was not found")
    return found
