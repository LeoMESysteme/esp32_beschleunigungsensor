"""SVG figures for docs/firmware/interval-energy-explained.md, drawn from budget.py.

    python -B tools/research/interval_energy/figures.py            # write the figures
    python -B tools/research/interval_energy/figures.py --print    # also print the numbers

Needs only the Python standard library. Every number in the figures comes from the
model in budget.py, so the figures change when its constants change. The ranges of the
sensitivity chart are listed in SENSITIVITY with their basis.
"""
import argparse
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import budget  # noqa: E402
import target  # noqa: E402
from budget import Scenario, TUNED, cycle, runtime_days  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "docs" / "firmware" / "figures" / "interval-energy"
MAH = 7000

# Categorical slots in fixed order (validated default palette, light surface).
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
INK, INK2, GRID = "#191919", "#5c5c5c", "#e3e3e3"

STYLE = f"""  <style>
    text {{ font-family: "Segoe UI", Arial, sans-serif; fill: {INK}; }}
    .heading {{ font-size: 22px; font-weight: 700; }}
    .subtitle {{ font-size: 14px; fill: {INK2}; }}
    .panel {{ font-size: 15px; font-weight: 700; }}
    .tick {{ font-size: 12px; fill: {INK2}; }}
    .axis {{ font-size: 13px; fill: {INK2}; }}
    .label {{ font-size: 13px; }}
    .value {{ font-size: 12px; font-weight: 600; }}
    .note {{ font-size: 12px; fill: {INK2}; }}
    .grid {{ stroke: {GRID}; stroke-width: 1; }}
    .base {{ stroke: {INK2}; stroke-width: 1; }}
  </style>
"""


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(name, width, height, title, desc, body):
    text = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="{name}-title {name}-desc">\n'
            f'  <title id="{name}-title">{esc(title)}</title>\n'
            f'  <desc id="{name}-desc">{esc(desc)}</desc>\n{STYLE}'
            f'  <rect width="{width}" height="{height}" fill="#ffffff"/>\n'
            + "".join(f"  {line}\n" for line in body) + "</svg>\n")
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"{name}.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def t(x, y, s, cls="label", anchor="start", extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}"{extra}>{esc(s)}</text>'


def rect(x, y, w, h, fill, rx=0):
    return (f'<rect x="{x:.2f}" y="{y:.2f}" width="{max(w, 0):.2f}" height="{h:.2f}" '
            f'fill="{fill}" rx="{rx}"/>')


def line(x1, y1, x2, y2, cls="grid", extra=""):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" class="{cls}"{extra}/>'


# --- Figure 1: charge per cycle, stacked by phase ------------------------------------

GROUPS = (  # (label, colour, phases)
    ("Record (incl. sensor start)", BLUE, ("sensor start", "record")),
    ("Compute", ORANGE, ("compute",)),
    ("Radio connect, send, TX, RX", AQUA, ("wifi connect", "wifi send", "lora tx", "lora rx")),
    ("Radio waiting", YELLOW, ("wifi wait", "lora wait")),
    ("Boot and save", MAGENTA, ("boot", "save")),
)
CASES = (  # (firmware, radio label, scenario keywords)
    ("Baseline", "Wi-Fi, 3 s connect", dict(radio="wifi")),
    ("Baseline", "Wi-Fi, 32 s CAN Edge wait", dict(radio="wifi", wifi_wait_s=32)),
    ("Baseline", "LoRa SF7", dict(radio="lora")),
    ("Baseline", "LoRa SF12", dict(radio="lora", lora_sf=12)),
    ("Tuned", "Wi-Fi, 3 s connect", dict(radio="wifi", **TUNED)),
    ("Tuned", "Wi-Fi, 32 s wait in power save", dict(radio="wifi", wifi_wait_s=32, **TUNED)),
    ("Tuned", "LoRa SF7", dict(radio="lora", **TUNED)),
    ("Tuned", "LoRa SF12", dict(radio="lora", lora_sf=12, **TUNED)),
)


def grouped_charge(s):
    p = cycle(s)
    out = []
    for label, colour, names in GROUPS:
        out.append(sum(p[n][0] * p[n][1] for n in names if n in p) / 3600)
    return out


def fig_charge(verbose):
    width, left, right, top, row, bar = 960, 250, 90, 132, 34, 22
    plot_w = width - left - right
    xmax = 1.3
    sx = plot_w / xmax
    rows = [(fw, radio, grouped_charge(Scenario(**kw))) for fw, radio, kw in CASES]
    gap = 26
    height = top + len(rows) * row + gap + 70
    body = [t(24, 36, "Where the charge of one measurement cycle goes", "heading"),
            t(24, 60, "Battery-side charge per cycle in mAh, 10.65 s measurement, sleep excluded "
              "(sleep adds 0.005 mAh at 10 min). Model estimate, not measured.", "subtitle")]
    # legend
    lx = 24
    for label, colour, _ in GROUPS:
        body.append(rect(lx, 78, 14, 14, colour, 3))
        body.append(t(lx + 20, 90, label, "label"))
        lx += 34 + len(label) * 7.0
    ybottom = top + len(rows) * row + gap
    for i in range(0, 14):
        v = i / 10
        x = left + v * sx
        body.append(line(x, top - 8, x, ybottom, "grid"))
        if i % 2 == 0:
            body.append(t(x, ybottom + 18, f"{v:.1f}", "tick", "middle"))
    body.append(t(left + plot_w / 2, ybottom + 42, "Charge per cycle (mAh)", "axis", "middle"))
    y = top
    for k, (fw, radio, parts) in enumerate(rows):
        if k == 4:
            y += gap
        if k in (0, 4):
            body.append(t(24, y - 6 + (0 if k == 0 else 0), f"{fw} firmware", "panel"))
        yy = y + 6
        body.append(t(left - 10, yy + bar / 2 + 5, radio, "label", "end"))
        x = left
        for (label, colour, _), q in zip(GROUPS, parts):
            if q <= 0:
                continue
            w = q * sx
            body.append(rect(x, yy, max(w - 2, 0.8), bar, colour))
            x += w
        total = sum(parts)
        body.append(t(x + 6, yy + bar / 2 + 5, f"{total:.3f}", "value"))
        if verbose:
            print(f"{fw:8} {radio:32} " + " ".join(f"{q:.4f}" for q in parts) + f"  = {total:.4f}")
        y += row
    body.append(line(left, top - 8, left, ybottom, "base"))
    desc = ("Stacked horizontal bars of the charge per cycle by phase group. "
            + "; ".join(f"{fw} {radio}: {sum(p):.3f} mAh, of which record {p[0]:.3f}, compute "
                        f"{p[1]:.3f}, radio {p[2]:.3f}, radio waiting {p[3]:.3f}, boot and save {p[4]:.3f}"
                        for fw, radio, p in rows) + ".")
    svg("charge-per-cycle", width, height, "Charge per measurement cycle by phase", desc, body)


# --- Figure 2: runtime against interval ----------------------------------------------

LINES = (  # (label, colour, keywords, dashed)
    ("Tuned, LoRa SF7", BLUE, dict(radio="lora", **TUNED), False),
    ("Tuned, Wi-Fi 3 s", ORANGE, dict(radio="wifi", **TUNED), False),
    ("Baseline, LoRa SF7", AQUA, dict(radio="lora"), False),
    ("Baseline, Wi-Fi 3 s", YELLOW, dict(radio="wifi"), False),
    ("Baseline, Wi-Fi 32 s CAN Edge wait", MAGENTA, dict(radio="wifi", wifi_wait_s=32), True),
)


def fig_runtime(verbose):
    width, height, left, right, top, bottom = 960, 600, 80, 250, 116, 70
    pw, ph = width - left - right, height - top - bottom
    xmin, xmax, ymax = 5, 120, 2000
    sx, sy = pw / (xmax - xmin), ph / ymax

    def px(m):
        return left + (m - xmin) * sx

    def py(d):
        return top + ph - d * sy

    minutes = [5 + i for i in range(0, 116)]
    body = [t(24, 36, "Battery life against measurement interval", "heading"),
            t(24, 60, "7 Ah Li-ion, 85 % usable, 10.65 s measurement, self-discharge 2 % per month of the "
              "remaining charge (lines). Model estimate, not measured.", "subtitle"),
            t(24, 80, "Shaded: tuned LoRa SF7 down to the conservative bound, 2 % of the nominal "
              "capacity per month.", "subtitle"),
            t(24, 100, "Dots: the 10, 30 and 60 min values of the budget tables.", "subtitle")]
    for d in range(0, ymax + 1, 250):
        body.append(line(left, py(d), left + pw, py(d), "grid"))
        body.append(t(left - 8, py(d) + 4, f"{d}", "tick", "end"))
    for yrs in (1, 2, 3, 4, 5):
        d = 365.25 * yrs
        body.append(line(left, py(d), left + pw, py(d), "base",
                         ' stroke-dasharray="2 4" stroke-opacity="0.6"'))
        body.append(t(left + pw - 6, py(d) - 5, f"{yrs} year" + ("s" if yrs > 1 else ""), "note", "end"))
    for m in (5, 10, 20, 30, 45, 60, 90, 120):
        body.append(line(px(m), top, px(m), top + ph, "grid"))
        body.append(t(px(m), top + ph + 18, f"{m}", "tick", "middle"))
    body.append(t(left + pw / 2, height - 22, "Measurement interval (min)", "axis", "middle"))
    body.append(t(18, top + ph / 2, "Runtime (days)", "axis", "middle",
                  f' transform="rotate(-90 18 {top + ph / 2:.1f})"'))
    # band for tuned LoRa
    kw = LINES[0][2]
    upper = [(m, runtime_days(Scenario(interval_s=60 * m, **kw), MAH)) for m in minutes]
    lower = [(m, runtime_days(Scenario(interval_s=60 * m, self_discharge="linear", **kw), MAH))
             for m in minutes]
    pts = [f"{px(m):.1f},{py(d):.1f}" for m, d in upper] + \
          [f"{px(m):.1f},{py(d):.1f}" for m, d in reversed(lower)]
    body.append(f'<polygon points="{" ".join(pts)}" fill="{BLUE}" fill-opacity="0.14"/>')
    ends = []
    for label, colour, kw, dashed in LINES:
        data = [(m, runtime_days(Scenario(interval_s=60 * m, **kw), MAH)) for m in minutes]
        path = " ".join(f"{'M' if i == 0 else 'L'}{px(m):.1f},{py(d):.1f}" for i, (m, d) in enumerate(data))
        dash = ' stroke-dasharray="7 5"' if dashed else ""
        body.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2.5"{dash}/>')
        for m in (10, 30, 60):
            d = runtime_days(Scenario(interval_s=60 * m, **kw), MAH)
            body.append(f'<circle cx="{px(m):.1f}" cy="{py(d):.1f}" r="4.5" fill="{colour}" '
                        f'stroke="#ffffff" stroke-width="2"/>')
            if verbose:
                print(f"{label:36} {m:3d} min {d:7.0f} days")
        ends.append([py(data[-1][1]), label, colour, data[-1][1]])
    # direct labels at the right end, spread to avoid overlap
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 38)
    for yv, label, colour, d in ends:
        body.append(rect(left + pw + 12, yv - 7, 12, 12, colour, 2))
        body.append(t(left + pw + 30, yv + 4, label, "label"))
        body.append(t(left + pw + 30, yv + 19, f"{d:.0f} days at 2 h", "note"))
    body.append(line(left, top + ph, left + pw, top + ph, "base"))
    desc = ("Line chart of runtime in days on 7 Ah against the measurement interval from 5 to 120 "
            "minutes. " + "; ".join(
                f"{label}: " + ", ".join(
                    f"{runtime_days(Scenario(interval_s=60 * m, **kw), MAH):.0f} days at {m} min"
                    for m in (10, 30, 60))
                for label, _, kw, _ in LINES)
            + ". Tuned LoRa SF7 with linear self-discharge: "
            + ", ".join(f"{runtime_days(Scenario(interval_s=60 * m, self_discharge='linear', **LINES[0][2]), MAH):.0f}"
                        for m in (10, 30, 60)) + " days at 10, 30 and 60 min.")
    svg("runtime-vs-interval", width, height, "Battery life against measurement interval", desc, body)


# --- Figure 3: sensitivity (tornado) --------------------------------------------------

# (label, favourable label, unfavourable label, apply(scenario, value), favourable value,
#  unfavourable value, basis of the range). apply returns (scenario, {budget constant: value})
# or None when the assumption does not apply to the scenario.
SENSITIVITY = (
    ("Order analysis axes (one, compute factor 1.19)", "none (1.0)", "three (1.56)",
     lambda s, v: (replace(s, compute_factor=budget.order_compute_factor(v)), {}), 0, 3,
     "measured on the board: 0.435 s per axis"),
    ("CPU current while computing (65.9 mA, one core)", "", "87.9 mA",
     lambda s, v: ((s, {"CPU_MA": {**budget.CPU_MA, 240: v}}) if v else None), None, 87.9,
     "datasheet table 5-9, one core with 128-bit access: upper end for the SIMD loops"),
    ("Awake share while recording with light sleep (15 %)", "10 %", "30 %",
     lambda s, v: (replace(s, record_awake=v) if s.record_light_sleep else None, {}), 0.10, 0.30,
     "30 % from the budget page; 10 % chosen here"),
    ("Self-discharge (2 %/month of the remaining charge)", "1 %/month", "2 % of nominal",
     lambda s, v: (replace(s, self_discharge_pct_month=1) if v == "low"
                   else replace(s, self_discharge="linear"), {}), "low", "high", "budget page, section 3"),
    ("Usable capacity (85 %)", "95 %", "60 % (cold)",
     lambda s, v: (replace(s, usable=v), {}), 0.95, 0.60, "60 % from the budget page; 95 % chosen here"),
    ("Wi-Fi connect time (3 s)", "1 s", "5 s",
     lambda s, v: (replace(s, wifi_connect_s=v) if s.radio == "wifi" else None, {}), 1.0, 5.0,
     "1 s from the budget page; 5 s chosen here"),
    ("Memory and board current while awake (5 mA)", "0 mA", "10 mA",
     lambda s, v: (s, {"MEM_MA": v}), 0.0, 10.0, "budget page: ±5 mA"),
    ("Board light-sleep current (2 mA, Seeed)", "0.46 mA", "2.45 mA",
     lambda s, v: ((s, {"XIAO_LIGHT_SLEEP_MA": v})
                   if (s.record_light_sleep or s.esp_sleeps_on_air) else None),
     0.46, 2.45, "chip plus PSRAM (0.47 mA at the battery); Seeed Plus column"),
    ("Boot time (0.35 s baseline, 0.15 s tuned)", "−0.1 s", "+0.2 s",
     lambda s, v: (replace(s, boot_s=s.boot_s + v), {}), -0.1, 0.2, "budget page: ±0.2 s"),
    ("Board deep-sleep current (14 µA, Seeed)", "7.5 µA", "33.5 µA",
     lambda s, v: (s, {"XIAO_DEEP_SLEEP_MA": v}), 0.0075, 0.0335,
     "chip 7–8 µA; Seeed Plus column 33.51 µA"),
    ("LoRa wait for the second receive window (2 s)", "1 s", "4 s",
     lambda s, v: (replace(s, lora_wait_s=v) if s.radio == "lora" else None, {}), 1.0, 4.0,
     "chosen here"),
    ("User LED left on in sleep (off)", "", "on",
     lambda s, v: ((replace(s, led_in_sleep=True), {}) if v == "on" else None), None, "on",
     "budget page, section 5"),
)
BASES = (
    ("Baseline firmware, Wi-Fi 3 s, 10 min", dict(radio="wifi", interval_s=600)),
    ("Tuned firmware, LoRa SF7, 10 min", dict(radio="lora", interval_s=600, **TUNED)),
    ("Tuned firmware, LoRa SF7, 1 h", dict(radio="lora", interval_s=3600, **TUNED)),
)


def varied_days(base, fn, value):
    if value is None:
        return None
    result = fn(base, value)
    if result is None or result[0] is None:
        return None
    s, consts = result
    saved = {k: getattr(budget, k) for k in consts}
    try:
        for k, v in consts.items():
            setattr(budget, k, v)
        return runtime_days(s, MAH)
    finally:
        for k, v in saved.items():
            setattr(budget, k, v)


def sensitivity_rows():
    """Return per base (label, base days, [(assumption, low %, high %, low lbl, high lbl)])."""
    out = []
    for title, kw in BASES:
        base = Scenario(**kw)
        d0 = runtime_days(base, MAH)
        rows = []
        for label, lo_lbl, hi_lbl, fn, lo, hi, _ in SENSITIVITY:
            lo_d, hi_d = varied_days(base, fn, lo), varied_days(base, fn, hi)
            pct = [None if d is None else 100 * (d / d0 - 1) for d in (lo_d, hi_d)]
            rows.append((label, pct[0], pct[1], lo_lbl, hi_lbl))
        out.append((title, d0, rows))
    return out


def fig_tornado(verbose):
    data = sensitivity_rows()
    swing = {}
    for _, _, rows in data:
        for label, lo, hi, *_ in rows:
            s = max(abs(v) for v in (lo, hi, 0) if v is not None)
            swing[label] = max(swing.get(label, 0), s)
    order = sorted(swing, key=lambda k: -swing[k])
    order = [k for k in order if swing[k] >= 0.5]
    width, label_w, panel_w, gap, top, row = 1300, 410, 260, 44, 130, 30
    lim = 100.0
    height = top + len(order) * row + 70
    body = [t(24, 36, "Which assumptions move the battery life most", "heading"),
            t(24, 60, "Change in runtime on 7 Ah when one assumption takes its low or high value, "
              "everything else unchanged. Model value in brackets.", "subtitle")]
    body.append(rect(24, 74, 14, 14, BLUE, 3))
    body.append(t(44, 86, "favourable end of the range", "label"))
    body.append(rect(250, 74, 14, 14, ORANGE, 3))
    body.append(t(270, 86, "unfavourable end of the range", "label"))
    body.append(t(500, 86, "Bars are clipped at ±100 %; a dash means the assumption does not apply.",
                  "note"))
    for p, (title, d0, rows) in enumerate(data):
        x0 = label_w + p * (panel_w + gap)
        cx = x0 + panel_w / 2
        sc = (panel_w / 2 - 4) / lim
        body.append(t(cx, top - 26, title, "panel", "middle"))
        body.append(t(cx, top - 10, f"{d0:.0f} days", "note", "middle"))
        for v in (-100, -50, 0, 50, 100):
            x = cx + v * sc
            body.append(line(x, top, x, top + len(order) * row, "base" if v == 0 else "grid"))
            body.append(t(x, top + len(order) * row + 18,
                          f"{v:+d} %".replace("-", "\u2212") if v else "0", "tick", "middle"))
        lookup = {r[0]: r for r in rows}
        for i, label in enumerate(order):
            _, lo, hi, lo_lbl, hi_lbl = lookup[label]
            yy = top + i * row + 6
            if lo is None and hi is None:
                body.append(t(cx, yy + 13, "–", "note", "middle"))
                continue
            for v, colour, lbl in ((lo, BLUE, lo_lbl), (hi, ORANGE, hi_lbl)):
                if v is None:
                    continue
                c = max(-lim, min(lim, v))
                xa, xb = sorted((cx, cx + c * sc))
                body.append(rect(xa, yy, max(xb - xa, 1.0), 18, colour, 2))
                txt = f"{v:+.0f} %".replace("-", "\u2212")
                if c >= 0:
                    tx, anchor = (xb + 4, "start") if xb + 40 < x0 + panel_w else (xb - 4, "end")
                else:
                    tx, anchor = (xa - 4, "end") if xa - 40 > x0 else (xa + 4, "start")
                inside = (anchor == "end" and c >= 0) or (anchor == "start" and c < 0)
                fill = ' style="fill:#ffffff"' if inside else ""
                body.append(t(tx, yy + 13, txt, "value", anchor, fill))
            if verbose:
                print(f"{title[:24]:24} {label[:48]:48} "
                      f"{'' if lo is None else f'{lo:+6.1f}'} {'' if hi is None else f'{hi:+6.1f}'}")
    for i, label in enumerate(order):
        entry = next(e for e in SENSITIVITY if e[0] == label)
        yy = top + i * row + 6
        body.append(t(label_w - 14, yy + 9, label, "label", "end"))
        rng = f"range {entry[1]} to {entry[2]}" if entry[1] else f"case: {entry[2]}"
        body.append(t(label_w - 14, yy + 22, rng, "note", "end"))
    desc_parts = []
    for title, d0, rows in data:
        items = [f"{r[0]}: {'n/a' if r[1] is None else f'{r[1]:+.0f} %'} low, "
                 f"{'n/a' if r[2] is None else f'{r[2]:+.0f} %'} high" for r in rows if r[0] in order]
        desc_parts.append(f"{title} ({d0:.0f} days): " + "; ".join(items))
    svg("sensitivity", width, height, "Sensitivity of battery life to the model assumptions",
        "Tornado charts in three panels. " + ". ".join(desc_parts) + ".", body)


# --- Figure 4: runtime against measurement duration ------------------------------------

def fig_duration(verbose):
    width, height, left, right, top, bottom = 960, 540, 80, 250, 96, 70
    pw, ph = width - left - right, height - top - bottom
    xmax, ymax = 30, 2400
    sx, sy = pw / xmax, ph / ymax

    def px(v):
        return left + v * sx

    def py(d):
        return top + ph - d * sy

    body = [t(24, 36, "Battery life against measurement duration", "heading"),
            t(24, 60, "7 Ah, self-discharge 2 % per month of the remaining charge. Model estimate. "
              "Vertical lines: the order analysis study's limits.", "subtitle")]
    for d in range(0, ymax + 1, 400):
        body.append(line(left, py(d), left + pw, py(d), "grid"))
        body.append(t(left - 8, py(d) + 4, f"{d}", "tick", "end"))
    for v in (0, 5, 10, 15, 20, 25, 30):
        body.append(t(px(v), top + ph + 18, f"{v}", "tick", "middle"))
    for v, lbl in ((5, "5 s: lower limit"), (10.65, "10.65 s: recommended")):
        body.append(line(px(v), top, px(v), top + ph, "base", ' stroke-dasharray="4 4"'))
        body.append(t(px(v) + 4, top + 12, lbl, "note"))
    body.append(t(left + pw / 2, height - 22, "Measurement duration per cycle (s)", "axis", "middle"))
    body.append(t(18, top + ph / 2, "Runtime (days)", "axis", "middle",
                  f' transform="rotate(-90 18 {top + ph / 2:.1f})"'))
    series = (("Tuned, LoRa SF7, 1 h", BLUE, dict(radio="lora", interval_s=3600, **TUNED)),
              ("Tuned, LoRa SF7, 10 min", ORANGE, dict(radio="lora", interval_s=600, **TUNED)),
              ("Baseline, Wi-Fi 3 s, 1 h", AQUA, dict(radio="wifi", interval_s=3600)),
              ("Baseline, Wi-Fi 3 s, 10 min", YELLOW, dict(radio="wifi", interval_s=600)))
    xs = [1 + i * 0.5 for i in range(59)]
    ends = []
    for label, colour, kw in series:
        data = [(v, runtime_days(Scenario(measure_s=v, **kw), MAH)) for v in xs]
        path = " ".join(f"{'M' if i == 0 else 'L'}{px(v):.1f},{py(d):.1f}" for i, (v, d) in enumerate(data))
        body.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2.5"/>')
        for v in (5, 10.65):
            d = runtime_days(Scenario(measure_s=v, **kw), MAH)
            body.append(f'<circle cx="{px(v):.1f}" cy="{py(d):.1f}" r="4.5" fill="{colour}" '
                        f'stroke="#ffffff" stroke-width="2"/>')
            if verbose:
                print(f"{label:30} {v:5.2f} s {d:7.0f} days")
        ends.append([py(data[-1][1]), label, colour, data[-1][1]])
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 38)
    for yv, label, colour, d in ends:
        body.append(rect(left + pw + 12, yv - 7, 12, 12, colour, 2))
        body.append(t(left + pw + 30, yv + 4, label, "label"))
        body.append(t(left + pw + 30, yv + 19, f"{d:.0f} days at 30 s", "note"))
    body.append(line(left, top + ph, left + pw, top + ph, "base"))
    desc = ("Line chart of runtime in days on 7 Ah against the measurement duration from 1 to 30 s. "
            + "; ".join(f"{label}: " + ", ".join(
                f"{runtime_days(Scenario(measure_s=v, **kw), MAH):.0f} days at {v:g} s"
                for v in (2, 5, 10.65, 30)) for label, _, kw in series) + ".")
    svg("runtime-vs-duration", width, height, "Battery life against measurement duration", desc, body)


# --- Figure 5: one cycle as current over time -------------------------------------------

STRIPS = (  # (title, keywords)
    ("Today's firmware, ported unchanged, Wi-Fi", dict(radio="wifi")),
    ("Tuned firmware, Wi-Fi", dict(radio="wifi", **TUNED)),
    ("Tuned firmware, LoRa SF7", dict(radio="lora", **TUNED)),
)


def fig_strip(verbose):
    """The awake part of one cycle in three cases. Time times current is the charge, so the areas compare."""
    width, left, right, top, panel, gap = 960, 80, 30, 128, 148, 58
    pw, tmax, imax = width - left - right, 18.0, 180.0
    sx, sy = pw / tmax, panel / imax
    short = {"record": "Record", "compute": "Compute", "wifi connect": "Connect", "boot": "Boot",
             "lora wait": "Wait", "wifi send": "", "lora tx": "", "lora rx": "", "save": "", "sensor start": ""}
    colour = {n: c for _, c, names in GROUPS for n in names}
    body = [t(24, 36, "One measuring cycle: battery current over time", "heading"),
            t(24, 60, "10.65 s measurement, order analysis on one axis. The coloured area is charge: a small area "
              "is a cheap phase. Model estimate, not measured.", "subtitle")]
    lx = 24
    for label, c, _ in GROUPS:
        body += [rect(lx, 74, 14, 14, c, 3), t(lx + 20, 86, label, "label")]
        lx += 46 + len(label) * 6.2
    desc = []
    for k, (title, kw) in enumerate(STRIPS):
        s = Scenario(**kw)
        p, y0 = cycle(s), top + k * (panel + gap)
        base = y0 + panel
        for v in (0, 50, 100, 150):
            body += [line(left, base - v * sy, left + pw, base - v * sy, "base" if v == 0 else "grid"),
                     t(left - 8, base - v * sy + 4, f"{v}", "tick", "end")]
        for v in range(0, 19, 2):
            body.append(t(left + v * sx, base + 17, f"{v}", "tick", "middle"))
        at, parts = 0.0, []
        for name, (sec, ma) in p.items():
            if name == "sleep":
                continue
            x, w, q = left + at * sx, sec * sx, sec * ma / 3600
            body.append(rect(x, base - ma * sy, max(w, 1.0), ma * sy, colour[name]))
            if short[name] and w > 50:
                # Next to a higher bar the label ends with its own bar instead of standing in its middle.
                tx, anchor = (x + w - 4, "end") if name == "compute" else (x + w / 2, "middle")
                body.append(t(tx, base - ma * sy - 20, f"{short[name]} {sec:.1f} s", "note", anchor))
                body.append(t(tx, base - ma * sy - 6, f"{ma:.0f} mA, {q:.3f} mAh", "value", anchor))
            parts.append(f"{name} {sec:.2f} s at {ma:.0f} mA")
            at += sec
        total, days = budget.cycle_mah(p), runtime_days(s, MAH)
        body.append(t(left, y0 - 14, title, "panel"))
        body.append(t(left + pw, y0 - 14, f"{total:.3f} mAh per cycle, {days:.0f} days at 10 min on 7 Ah", "value", "end"))
        sec, ma = p["sleep"]
        body.append(t(left + pw, y0 + 2, f"then {sec:.0f} s of sleep at {ma:.3f} mA", "note", "end"))
        desc.append(f"{title}: {total:.3f} mAh per cycle, {days:.0f} days at 10 min on 7 Ah; " + ", ".join(parts))
        if verbose:
            print(desc[-1])
    height = top + 3 * panel + 2 * gap + 52
    body.append(t(left + pw / 2, height - 14, "Time since wake-up (s)", "axis", "middle"))
    mid = top + (3 * panel + 2 * gap) / 2
    body.append(t(20, mid, "Battery current (mA)", "axis", "middle", f' transform="rotate(-90 20 {mid:.1f})"'))
    svg("cycle-strip", width, height, "One measuring cycle as battery current over time",
        "Three strips of battery current against time for the awake part of a cycle. " + ". ".join(desc) + ".", body)


# --- Figure 6: from today's firmware towards the target ---------------------------------------

def fig_target(verbose):
    """Waterfall of the charge one 10 min interval costs, against the charge the target allows."""
    rows, limit = target.steps(), target.allowed_ma() * target.INTERVAL_S / 3600
    width, left, right, top, row, bar = 960, 262, 130, 124, 46, 26
    pw, xmax = width - left - right, 0.35
    sx = pw / xmax
    bottom = top + len(rows) * row
    body = [t(24, 36, "From today's firmware towards one year of battery life", "heading"),
            t(24, 60, "Battery charge of one 10 min interval in mAh, sleep included. Wi-Fi, 7 Ah, 10.65 s measurement. "
              "Model estimate, not measured.", "subtitle"),
            rect(24, 76, 14, 14, BLUE, 3), t(44, 88, "still spent", "label"),
            rect(130, 76, 14, 14, AQUA, 3), t(150, 88, "saved by this step", "label"),
            rect(290, 76, 14, 14, ORANGE, 3), t(310, 88, "added by this step", "label")]
    for i in range(0, 8):
        x = left + i * 0.05 * sx
        body += [line(x, top - 6, x, bottom, "base" if i == 0 else "grid"), t(x, bottom + 18, f"{i * 0.05:.2f}", "tick", "middle")]
    before, desc = None, []
    for k, (label, s) in enumerate(rows):
        q, days, y = target.interval_mah(s), runtime_days(s, MAH), top + k * row + 8
        body.append(t(left - 12, y + bar / 2 + 5, label, "label", "end"))
        spent = q if before is None else min(q, before)
        body.append(rect(left, y, spent * sx, bar, BLUE))
        edge = spent
        if before is not None:
            edge = max(q, before)
            body.append(rect(left + spent * sx + 2, y, (edge - spent) * sx - 2, bar, AQUA if q < before else ORANGE))
        change = "" if before is None else f"{q - before:+.3f}".replace("-", "\u2212")
        shown = "" if not change else f" ({change})"
        x = left + edge * sx + 8
        if x < left + limit * sx + 4:       # keep the number clear of the target line
            x = left + limit * sx + 8
        body.append(t(x, y + bar / 2 + 5, f"{q:.3f}{shown}", "value"))
        body.append(t(width - 24, y + bar / 2 + 5, f"{days:.0f} days", "panel", "end"))
        desc.append(f"{label}: {q:.3f} mAh, {days:.0f} days")
        before = q
    x = left + limit * sx
    body += [line(x, top - 6, x, bottom + 2, "base", f' style="stroke:{INK}" stroke-width="2" stroke-dasharray="6 4"'),
             t(x + 6, top - 12, f"365 days allow {limit:.3f} mAh", "value"),
             t(left + pw / 2, bottom + 42, "Charge per 10 min interval (mAh)", "axis", "middle")]
    if verbose:
        print("\n".join(desc))
    svg("path-to-target", width, bottom + 60, "Path from today's firmware towards 365 days of battery life",
        f"Waterfall. 365 days on 7 Ah allow {limit:.3f} mAh per 10 min interval. " + "; ".join(desc) + ".", body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--print", action="store_true", help="print the plotted numbers")
    args = parser.parse_args()
    fig_charge(args.print)
    fig_runtime(args.print)
    fig_tornado(args.print)
    fig_duration(args.print)
    fig_strip(args.print)
    fig_target(args.print)
    print(f"wrote 6 figures to {OUT.relative_to(ROOT).as_posix()}")
