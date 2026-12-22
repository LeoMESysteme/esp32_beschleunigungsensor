"""Figures of docs/competitor-comparison.md, drawn from the tables of that page.

    python -B scripts/generate_competitor_figures.py

matrix.svg shows the first word of every table cell (yes, partly, no, unknown, or our own state).
battery-claims.svg shows the battery life the vendors state; every range is looked up in the table
or the text of the page, so the script stops when the page and the figure disagree. Our own bars come
from tools/research/interval_energy. positioning.svg is drawn by hand. Needs only the standard library.
"""
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/research/interval_energy"))
import figures  # noqa: E402
from budget import TUNED, Scenario, replace, runtime_days  # noqa: E402
from figures import BLUE, INK2, ORANGE, line, rect, t  # noqa: E402

PAGE = ROOT / "docs/competitor-comparison.md"
figures.OUT = ROOT / "docs/assets/competitors"
STATES = ("yes", "partly", "no", "unknown", "planned", "research")


def state(cell):
    """The judgement at the start of a cell. A cell without one (the price) gives None."""
    plain = cell.replace("*", "").strip()
    for start, name in (("✓", "yes"), ("✗", "no"), ("partly", "partly"), ("unknown", "unknown"),
                        ("planned", "planned"), ("research", "research")):
        if plain.startswith(start):
            return name
    return None


def table(text):
    """(column names, [(criterion, [state per column])]) of the two tables that start with "Capability"."""
    columns, rows, inside = None, [], False
    for row in text.splitlines():
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if row.startswith("| Capability |"):
            inside = True
            if columns not in (None, cells[1:]):
                raise SystemExit("The two tables have different columns")
            columns = cells[1:]
        elif not row.startswith("|"):
            inside = False
        elif inside and not row.startswith("| ---"):
            states = [state(c) for c in cells[1:]]
            if None not in states:
                rows.append((cells[0], states))
    return [c.replace("*", "") for c in columns], rows


def mark(x, y, name, own):
    colour = ORANGE if own else BLUE
    circle = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" '
    if name == "yes":
        return [circle + f'fill="{colour}"/>']
    if name == "partly":
        return [circle + f'fill="none" stroke="{colour}" stroke-width="2"/>',
                f'<path d="M{x:.1f} {y - 8:.1f}A8 8 0 0 0 {x:.1f} {y + 8:.1f}Z" fill="{colour}"/>']
    if name in ("planned", "research"):
        return [circle + f'fill="none" stroke="{colour}" stroke-width="2" stroke-dasharray="3 2.3"/>']
    if name == "no":
        return [f'<path d="M{x - 5:.1f} {y - 5:.1f}l10 10m0 -10l-10 10" fill="none" stroke="{INK2}" stroke-width="1.6"/>']
    return [t(x, y + 5, "?", "axis", "middle")]


def matrix(columns, rows):
    left, own, other, top, row = 262, 104, 84, 158, 30
    width, bottom = left + own + other * (len(columns) - 1) + 20, top + len(rows) * row
    centre = [left + own / 2] + [left + own + other * (i + .5) for i in range(len(columns) - 1)]
    body = [t(24, 36, "What our node and the competitors offer", "heading"),
            t(24, 60, "Vendors' statements, survey of 2026-12-21; our node as of 2026-12-22. A column stands for one or two "
              "products, see the tables.", "subtitle")]
    x = 32
    for name, own_mark, words in (("yes", False, "stated by the vendor"), ("partly", False, "partly, or only some products"), ("no", False, "no"),
                                  ("unknown", False, "not found"), ("yes", True, "ours, built (bench)"), ("planned", True, "ours, planned or research")):
        body += [*mark(x, 84, name, own_mark), t(x + 14, 88, words, "tick")]
        x += 34 + len(words) * 6.1
    body.append(rect(left + 4, top - 54, own - 8, bottom - top + 58, "#f5f5f5", 4))
    for x, name in zip(centre, columns):
        lines = textwrap.wrap(name, 11)
        for k, words in enumerate(lines):
            body.append(t(x, top - 11 - 15 * (len(lines) - 1 - k), words, "value", "middle"))
    for i, (criterion, states) in enumerate(rows):
        y = top + (i + .5) * row
        body += [line(24, y + row / 2, width - 20, y + row / 2, "grid"), t(24, y + 5, criterion, "label")]
        for j, (x, name) in enumerate(zip(centre, states)):
            body += mark(x - (34 if j == 0 else 0), y, name, j == 0)
            if j == 0:
                body.append(t(x - 20, y + 4, {"yes": "built", "no": "missing"}.get(name, name), "note"))
    desc = ("Matrix of " + ", ".join(columns) + ". " + "; ".join(
        f"{c}: " + ", ".join(f"{n} {s}" for n, s in zip(columns, states)) for c, states in rows) + ".")
    figures.svg("matrix", width, bottom + 24, "What our node and the competitors offer", desc, body)


CLAIMS = (  # (product, from, to, interval as stated, text that must be on the page)
    ("ABB Smart Sensor, C cell", None, 15, "interval not in our survey", "up to 15 years (high performance, C cell) [S7]"),
    ("SKF IMx-1", 4, 8, "overall values every 8 h, waveform weekly", "IMx-1 4–8 years at overall values every 8 h and a weekly waveform [S4]"),
    ("SKF Axios", None, 5, "once per hour", "Axios 5 years at one measurement per hour [S1]"),
    ("KCF", None, 5, "every 10 min", "up to 5 years at 10 min [S25]"),
    ("Schaeffler OPTIME", None, 5, "values every 4 h, waveform daily", "✓ up to 5 years [S5]"),
    ("ABB Smart Sensor, AA cell", None, 5, "interval not in our survey", "ABB up to 5 years (AA)"),
    ("Emerson AMS Wireless", 3, 5, "13 values per hour, 4 waveforms per day", "3–5 years at 13 values per hour and 4 waveforms per day [S11]"),
    ("Augury Halo", 3, 5, "interval not in our survey", "Augury 3–5 years [S20]"),
    ("Siemens MS200", 2, 5, "interval not in our survey", "MS200 2–5 years [S9]"),
    ("Banner Q45 radio node", 2, None, "interval not in our survey", "Q45 battery radio node more than 24 months [S13]"),
    ("Siemens CONNECT 400", None, 2, "every 5 min, one upload per day", "SC400 up to 2 years at a 5 min interval and one upload per day (s) [S10]"),
    ("Petasense VM4", 1, 2, "8 times per day", "Petasense 1–2 years at 8 measurements per day (pre-release sheet) [S22]"),
)
OURS = (  # (label, interval, scenario keywords)
    ("Model: tuned, Wi-Fi", "once per hour, sent every time", dict(interval_s=3600, **TUNED)),
    ("Model: tuned, Wi-Fi every 6th cycle", "every 10 min, sent once per hour", dict(send_every=6, alarms_per_day=0.1, **TUNED)),
    ("Model: today's firmware, ported", "every 10 min, sent every time", {}),
)


def claims(text):
    rows = []
    for product, low, high, interval, quote in CLAIMS:
        if quote not in text:
            raise SystemExit(f"Not on the page: {quote}")
        rows.append((product, low, high, interval, False))
    for label, interval, kw in OURS:
        s = Scenario(**kw)
        low, high = (runtime_days(x, 7000) / 365.25 for x in (replace(s, self_discharge="linear"), s))
        rows.append((label, low, high, interval, True))
    left, top, row, width, right = 262, 112, 30, 960, 40
    sx, bottom = (width - left - right) / 16, top + len(rows) * row + 14
    body = [t(24, 36, "Battery life: what vendors claim and what our model gives", "heading"),
            t(24, 60, "Years. The words behind a bar are the measuring interval that belongs to it. Vendor claims are not verified.", "subtitle"),
            rect(24, 76, 14, 14, BLUE, 3), t(44, 88, "claimed by the vendor", "label"),
            rect(200, 76, 14, 14, ORANGE, 3), t(220, 88, "our energy model, 7 Ah, not measured, node not built", "label")]
    for v in range(0, 17, 2):
        body += [line(left + v * sx, top - 4, left + v * sx, bottom, "base" if v == 0 else "grid"),
                 t(left + v * sx, bottom + 18, f"{v}", "tick", "middle")]
    desc = []
    for k, (label, low, high, interval, own) in enumerate(rows):
        y = top + k * row + (14 if own else 0)
        a, b, colour = left + (low or 0) * sx, left + (high or low) * sx, ORANGE if own else BLUE
        body.append(t(left - 12, y + 19, label, "label", "end"))
        if low is None:     # "up to": a thin line to the stated end
            body += [rect(left, y + 13, b - left, 4, colour), rect(b - 4, y + 6, 4, 18, colour)]
        elif high is None:  # "more than": from the stated value on
            b += 26
            body += [rect(a, y + 6, 4, 18, colour), rect(a, y + 13, 18, 4, colour),
                     f'<path d="M{b - 10:.1f} {y + 9}l10 6l-10 6z" fill="{colour}"/>']
        else:
            body.append(rect(a, y + 6, max(b - a, 3), 18, colour, 2))
        body.append(t(b + 8, y + 19, interval, "note") if b < 700 else t(b - 12, y + 9, interval, "note", "end"))
        years = f"{high:.1f}" if own else f"{high}"
        if high is None:
            desc.append(f"{label}: more than {low} years, {interval}")
            continue
        desc.append(f"{label}: " + (f"up to {years}" if low is None else f"{low:.1f} to {years}" if own else f"{low} to {years}") + f" years, {interval}")
    body += [line(24, top + len(CLAIMS) * row + 7, width - 24, top + len(CLAIMS) * row + 7, "grid"),
             t(left + 8 * sx, bottom + 40, "Battery life (years)", "axis", "middle")]
    figures.svg("battery-claims", width, bottom + 58, "Battery life claimed by vendors and given by our model", "; ".join(desc) + ".", body)
    print("\n".join(desc[-3:]))


if __name__ == "__main__":
    page = PAGE.read_text("utf-8")
    matrix(*table(page))
    claims(page)
    print(f"wrote 2 figures to {figures.OUT.relative_to(ROOT).as_posix()}")
