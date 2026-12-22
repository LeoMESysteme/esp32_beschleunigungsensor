"""Checks of the figures: both themes complete and readable, and live charts that say what the sources say.

The values are read by the functions of theme/figures.js from the shipped files, so the whole way from the drawing to the
readout is tested. They are compared with the numbers that the figures print or describe, and with the tables in tools/research
and hardware/v1/verification from which the figures were drawn.
"""
import csv
import json
import math
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import build
import charts
import figures

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
IMPACT, ORDER, ENERGY = (f"docs/firmware/figures/{x}/" for x in ("impact-threshold", "order-analysis", "interval-energy"))
SPICE = "hardware/v1/verification/spice/"
RUN = """
const { readFileSync } = require("node:fs"), vm = require("node:vm"), page = vm.createContext({});
vm.runInContext(readFileSync(process.argv[1], "utf8"), page);
const read = page.readFigure, jobs = JSON.parse(readFileSync(0, "utf8"));
console.log(JSON.stringify(jobs.map(({ axis, points, x, at }) => {
  if (points) at = read.height(points, x);
  return at === null ? null : { text: read.text(axis, at), value: axis.steps ? 0 : read.value(axis, at) };
})));
"""


def table(path):
    with open(ROOT / "tools/research" / path, newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


class Live:
    """The shipped live version of one figure."""

    def __init__(self, dist, path):
        text = (dist / figures.live(path)).read_text("utf8")
        self.path, self.data = path, json.loads(text[text.index("]=") + 2:])
        self.root, self.names = ET.fromstring(self.data["svg"]), [s[0] for s in self.data["s"]]
        self.lines, self.marks = {}, []
        for e in self.root.iter():
            if e.get("data-p") is None:
                continue
            key = int(e.get("data-p")), self.names[int(e.get("data-s"))]
            if e.get("data-c"):
                self.marks.append((*key, *map(float, e.get("data-c").split())))
            else:
                v = numbers(e.get("points") or e.get("d"))
                self.lines.setdefault(key, list(zip(v[::2], v[1::2])))

    def axis(self, panel, name):
        return self.data["p"][panel][name]

    def place(self, panel, x):
        """Pixel of a value, or of the label of a step."""
        a = self.axis(panel, "x")
        if "steps" in a:
            return next(p for p, t in a["steps"] if t == x)
        return ((math.log10(x) if a.get("log") else x) - a["a"]) / a["b"]


def numbers(text):
    return [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", text, re.I)]


class Jobs:
    """Collects what is to be read and what must come out, and asks figures.js once."""

    def __init__(self):
        self.jobs, self.wanted = [], []

    def add(self, live, axis, wanted, rounding, **where):
        self.jobs.append({"axis": axis, **where})
        self.wanted.append((live.path, wanted, rounding))

    def line(self, live, panel, name, x, wanted, rounding):
        self.add(live, live.axis(panel, "y"), wanted, rounding, points=live.lines[panel, name], x=live.place(panel, x))

    def mark(self, live, name, at, axis, wanted, rounding, panel=0):
        self.add(live, live.axis(panel, axis), wanted, rounding, at=at)

    def run(self, errors):
        done = subprocess.run(["node", "-e", RUN, str(HERE / "theme/figures.js")], input=json.dumps(self.jobs), capture_output=True, text=True, encoding="utf8")
        if done.returncode:
            errors.append("figures.js cannot be read by node: " + done.stderr[-600:])
            return
        for job, (path, wanted, rounding), got in zip(self.jobs, self.wanted, json.loads(done.stdout)):
            if got is None:
                errors.append(f"{path}: no readout where {wanted} is expected")
                continue
            if isinstance(wanted, str):
                if got["text"] != wanted:
                    errors.append(f"{path}: readout {got['text']!r} instead of {wanted!r}")
                continue
            axis = job["axis"]                          # drawn to 0.1 pixel, and the readout itself is rounded
            pixel = .11 * abs(axis["b"]) * (abs(got["value"]) * math.log(10) if axis.get("log") else 1)
            shown = re.match(r"[−\d.,]+", got["text"])[0].replace("−", "-").replace(",", "")
            digit = 10.0 ** -len(shown.partition(".")[2]) if "." in shown or abs(float(shown)) < 1e5 else abs(float(shown)) * .01
            if abs(float(shown) - wanted) > pixel + rounding + digit * .51:
                errors.append(f"{path}: readout {got['text']} instead of {wanted:.6g}")


def described_runtimes(jobs, live):
    """'Tuned, LoRa SF7: 434 days at 10 min' in the description and '1806 days at 2 h' beside the line."""
    source = ET.fromstring((ROOT / live.path).read_text("utf8"))
    words, n = " ".join(source.find(figures.NS + "desc").itertext()), 0
    for name in {name for _, name in live.lines}:
        part = re.search(re.escape(name) + r": ((?:\d+ days at [\d.]+ (?:min|s)(?:, )?)+)", words)
        for days, x in re.findall(r"(\d+) days at ([\d.]+)", part[1] if part else ""):
            jobs.line(live, 0, name, float(x), int(days), .5)
            n += 1
    texts = ["".join(t.itertext()).strip() for t in source.iter(figures.NS + "text")]
    for name, under in zip(texts, texts[1:]):
        if m := re.match(r"(\d+) days at (\d+) (h|s)$", under):
            jobs.line(live, 0, name, int(m[2]) * (60 if m[3] == "h" else 1), int(m[1]), .5)
            n += 1
    return n


def bars(live, errors):
    """The length of every bar against its text, and stacks against their total. The smallest values are drawn 1 or 2 pixels wide."""
    n = 0
    slack = 2.3 if live.path.startswith(tuple(charts.GAPS)) else .25
    for panel in live.data["p"]:
        for group in panel.get("g", []):
            for row in group["r"]:
                total = 0
                healthy = re.search(r"(^|· )(healthy|normal file)", group["n"], re.I)
                for s, text, note, x0, x1, *other in row["b"]:
                    if bool(healthy) != bool(other) and live.names[s].startswith(("right part only", "wrong part only")):
                        errors.append(f"{live.path}: {live.names[s]!r} is not the meaning of the colour in {group['n']!r}")
                    shown = re.search(r"[−\d.]+", text)[0].replace("−", "-")
                    step = 10.0 ** -len(shown.partition(".")[2])
                    total += float(shown)
                    n += 1
                    if x1 - x0 > 2.05 and abs((x1 - x0) * abs(panel["x"]["b"]) - abs(float(shown))) > slack * abs(panel["x"]["b"]) + step * .51:
                        errors.append(f"{live.path}: bar of {group['n']!r} reads {text}, its length says {(x1 - x0) * abs(panel['x']['b']):.4g}")
                    if m := re.match(r"(\d+) of (\d+)", note or ""):
                        if abs(100 * int(m[1]) / int(m[2]) - float(shown)) > step * .51:
                            errors.append(f"{live.path}: {group['n']!r} reads {text} for {note}")
                if row.get("sum"):
                    wanted = float(re.search(r"[\d.]+", row["sum"])[0])
                    if abs(total - wanted) > (.0021 if "mAh" in row["sum"] else 1.1):
                        errors.append(f"{live.path}: parts of {group['n']!r} give {total:.4g}, not {row['sum']}")
    return n


def from_tables(jobs, live):
    """Charts whose tables are in the repository. live: figure -> Live."""
    faults = {"Outer race (BPFO)": "db_outer", "Inner race (BPFI)": "db_inner", "Rolling element (BSF)": "db_ball", "Cage (FTF)": "db_cage"}
    f, trials = live[ORDER + "scores-vs-amplitude.svg"], table("order_analysis/trials.csv")
    for panel, seconds in enumerate(("5", "10.6496")):
        for r in trials:
            if r["seconds"] == seconds and r["ramp_rpm"] == "900" and float(r["amplitude_g"]) in (.01, .02, .04, .08):
                for name, key in faults.items():
                    jobs.line(f, panel, name, float(r["amplitude_g"]), float(r[key]), 0)
    f = live[ORDER + "resolution.svg"]
    for r in table("order_analysis/resolution.csv"):
        name = {"1": "1 s", "2": "2 s", "5": "5 s", "10.6496": "10.65 s"}.get(r["seconds"])
        ramp = f"{int(r['ramp_rpm']) / 15:g} %"
        if name and ramp in ("0 %", "2 %", "10 %", "60 %"):
            jobs.line(f, 0, name, ramp, 100 * float(r["fixed_peak_g"]) / float(r["peak_g"]), 0)
            jobs.line(f, 1, name, ramp, float(r["fixed_width_order"]) / float(r["fixed_step_order"]), 0)
    f = live[ORDER + "healthy-scores.svg"]
    lanes = [y for y, _ in f.data["p"][0]["l"]]
    for y, seconds in zip(lanes, ("1", "5", "10.6496")):
        r = next(r for r in table("order_analysis/healthy.csv") if r["seconds"] == seconds)
        for name, key in (("median", "median_db"), ("maximum", "max_db")):
            x = next(x for _, n, x, at in f.marks if n == name and abs(at - y) < 2)
            jobs.mark(f, name, x, "x", float(r[key]), 0)
    f, rules = live[IMPACT + "hard-groups.svg"], {"Stage A today": "stage_a", "v2, z = 4 (recommended)": "cluster_z4_run_v2", "v3 (rejected)": "cluster_z4_run"}
    rows = table("impact_threshold/validation.csv")
    cases = {"1 % three times as hard": "hard1", "2 % three times as hard": "hard2", "5 % three times as hard": "hard5", "2 % four times, impacts vary": "hard2v", "5 % eight times, every 8.4 s": "hard5far"}
    modes = {"2 min learning": "cont120", "10 min learning": "cont600", "1 h learning": "cont3600"}
    for _, name, x, y in f.marks:
        case, mode = min(f.data["p"][0]["l"], key=lambda l: abs(l[0] - y))[1].split(" · ")
        rate = float(next(r for r in rows if r["case"] == cases[case] and r["mode"] == modes[mode] and r["rule"] == rules[name])["per_hour"])
        jobs.mark(f, name, x, "x", "0 to 0.1" if rate <= .1 else rate, 0)
    f = live[IMPACT + "false-alarms-by-round.svg"]
    rules |= {"Q99.9, k = 10": "q999_k10", "tail2": "tail2", "v1 (first frozen)": "cluster_z4_run_v1", "v3 form, z = 3": "cluster_z3_run"}
    recurring = ("regular", "jitter", "slip", "gamma", "mix", "mix3", "uniform", "sparse", "loud", "drift")
    for step, stem in (("Selection", "selection"), ("Round 1", "validation_round1"), ("Round 2", "validation_round2"), ("Round 3", "validation")):
        rows, middle = table(f"impact_threshold/{stem}.csv"), dict((t, p) for p, t in f.axis(0, "x")["steps"])[step]
        for _, name, x, y in f.marks:
            mine = [r for r in rows if r["rule"] == rules[name] and r["case"] in recurring]
            if abs(x - middle) < 60 and mine:
                jobs.mark(f, name, y, "y", sum(int(r["events"]) for r in mine) * 3600 / sum(int(r["windows"]) for r in mine), 0)
    results = json.loads((ROOT / SPICE / "results.json").read_text("utf8"))
    f = live[SPICE + "figures/speed_abuse_dc.svg"]
    for volts, r in results["abuse"]["dc_sweep_10ohm_source"].items():
        x = float(volts.split()[0].replace("−", "-"))
        if -30 <= x < 35:                               # the line ends a hair before 35 V
            for panel, name, key in ((0, "I(D5)", "I_TVS_mA"), (1, "I(R17)", "I_R17_mA"), (1, "I(base)", "I_base_mA")):
                jobs.line(f, panel, name, x, r[key], .0006)
    f = live[SPICE + "figures/supply_turnon.svg"]
    for name, key in (("I(U3)", "U3_VMEAS"), ("I(U4)", "U4_ENC_RAW")):
        jobs.mark(f, name, min(y for _, y in f.lines[1, name]), "y", results["supply"][key]["inrush_peak_mA"], .06, 1)


def run(dist, errors):
    paths = sorted(p.relative_to(dist).as_posix()[:-9] + ".svg" for p in dist.rglob("*.dark.svg"))
    pages = "".join(p.read_text("utf8") for p in dist.rglob("*.html"))
    shown = {p for p in re.findall(r'data-figure="([^"]+)"', pages)}
    live, jobs, bar, ticks = {}, Jobs(), 0, 0
    figures.read_pages({p: build.read(p) for p in build.page_sources()})
    for path in paths:
        source = (dist / path).read_text("utf8")
        themed = figures.Themed((ROOT / path).read_text("utf8"), path)
        for text, *what in themed.low:
            errors.append(f"{path}: {text!r} has a low contrast: " + (f"{what[1]} in the {('light', 'dark')[what[0]]} theme" if themed.look else f"{what[1]} in the dark theme, {what[0]} in the light one"))
        errors += [f"{path}: {message} (figure_style.py)" for message in (themed.look.unknown if themed.look else [])]
        if themed.look and themed.look.kind == "chart" and path not in charts.PICTURES and not (dist / figures.live(path)).exists():
            errors.append(f"{path}: not read as a chart; name its kind in figure_style.KINDS, or the reason in charts.PICTURES")
        if "\x01" in source or "light-dark(" in source:
            errors.append(f"{path}: colours are not resolved")
        if (dist / figures.live(path)).exists():
            live[path] = Live(dist, path)
    for path, f in live.items():
        for name, *unit in f.data["s"]:
            if unit and {"I": "A", "V": "V"}.get(name[0]) != unit[0][-1]:
                errors.append(f"{path}: series {name!r} cannot have the unit {unit[0]!r}")
        for number, panel in enumerate(f.data["p"]):
            for name in "xy":
                axis = panel[name]
                for at, label in (axis or {}).get("at", []):
                    value = float(label.replace("−", "-").replace(",", ""))
                    plain = {k: v for k, v in axis.items() if k not in ("at", "e", "cut")} | {"at": []}
                    digits = 0 if "e" in label else 10.0 ** -len(label.partition(".")[2]) / 2 if path.endswith("spi-waveforms.svg") else 0
                    jobs.add(f, plain, value, digits + .1 * abs(axis["b"]) * (value * math.log(10) if axis.get("log") else 1), at=at)
                    ticks += 1
        bar += bars(f, errors)
        if "runtime-vs-" in path and not described_runtimes(jobs, f):
            errors.append(f"{path}: found no described values to compare")
    from_tables(jobs, live)
    jobs.run(errors)
    for path in shown ^ set(live):
        errors.append(f"{path}: live version and pages do not fit together")
    return f"{len(paths)} in both themes, {len(live)} live, {ticks} axis labels, {bar} bars and {len(jobs.jobs) - ticks} values compared with their sources"
