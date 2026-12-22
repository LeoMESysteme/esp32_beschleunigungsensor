"""Hand-written SVG line plots (no plotting library), in the style of
tools/research/order_analysis/figures.py: system font, light grid, few colours."""
import math

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
COLOURS = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#d63031", "#8a8a8a", "#0e3d7e"]


def esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def nice_ticks(lo, hi, n=5):
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=10 * mag)
    start = math.ceil(lo / step - 1e-9) * step
    ticks, v = [], start
    while v <= hi + 1e-9 * step:
        ticks.append(round(v, 12))
        v += step
    return ticks


def fmt(v):
    if v == 0:
        return "0"
    a = abs(v)
    if a >= 1e4 or a < 1e-3:
        e = int(math.floor(math.log10(a)))
        m = v / 10 ** e
        return (f"{m:g}e{e}" if abs(m - 1) > 1e-9 else f"1e{e}") if m > 0 else f"{m:g}e{e}"
    return f"{v:g}"


def thin(ys, limit=1500):
    """Indices to draw: every n-th point, plus the peaks between them. Without the peaks a
    ringing of a few samples is drawn too small."""
    step = max(1, len(ys) // limit)
    keep = set(range(0, len(ys), step))
    if step > 1:
        tol = 1e-3 * (max(ys) - min(ys))
        for a in range(0, len(ys) - 1, step):
            b = min(a + step, len(ys) - 1)
            block = range(a, b + 1)
            lo, hi = min(block, key=ys.__getitem__), max(block, key=ys.__getitem__)
            if ys[lo] < min(ys[a], ys[b]) - tol:
                keep.add(lo)
            if ys[hi] > max(ys[a], ys[b]) + tol:
                keep.add(hi)
    return sorted(keep)


def panels(path, title, xlabel, plots, width=820, panel_h=230, xlog=False, xlim=None,
           subtitle=None, desc="", right=190):
    """plots: list of dicts with keys series=[dict(x, y, label, colour, dash, width)],
    ylabel, hlines=[(y, label)], vlines=[(x, label) or (x, label, row)], ylim, ylog,
    bands=[(x, ylo, yhi, colour)]. desc: the message of the figure for screen readers."""
    left, top = 78, 58 if subtitle else 44
    gap, bottom = 34, 46
    h = top + len(plots) * panel_h + (len(plots) - 1) * gap + bottom
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" '
           f'viewBox="0 0 {width} {h}" font-family="{FONT}" font-size="12">',
           f'<title>{esc(title)}</title>',
           f'<desc>{esc(desc or subtitle or title)}</desc>',
           f'<rect width="{width}" height="{h}" fill="#ffffff"/>',
           f'<text x="{left}" y="22" font-size="15" font-weight="600" fill="{INK}">{esc(title)}</text>']
    if subtitle:
        out.append(f'<text x="{left}" y="40" font-size="12" fill="{INK2}">{esc(subtitle)}</text>')
    xs = [v for p in plots for s in p["series"] for v in s["x"]]
    x0, x1 = xlim or (min(xs), max(xs))
    pw = width - left - right
    tx = (lambda v: left + (math.log10(v) - math.log10(x0)) / (math.log10(x1) - math.log10(x0)) * pw) if xlog \
        else (lambda v: left + (v - x0) / (x1 - x0) * pw)
    for k, p in enumerate(plots):
        py0 = top + k * (panel_h + gap)
        ys = [v for s in p["series"] for v, xv in zip(s["y"], s["x"]) if x0 <= xv <= x1]
        for b in p.get("bands", []):
            ys += list(b[1]) + list(b[2])
        ylog = p.get("ylog", False)
        y0, y1 = p.get("ylim") or (min(ys), max(ys))
        if not p.get("ylim"):
            pad = (y1 - y0) * 0.06 or 1
            y0, y1 = y0 - pad, y1 + pad
        if ylog:
            ty = lambda v: py0 + panel_h - (math.log10(max(v, y0)) - math.log10(y0)) / (math.log10(y1) - math.log10(y0)) * panel_h
        else:
            ty = lambda v: py0 + panel_h - (min(max(v, y0), y1) - y0) / (y1 - y0) * panel_h
        out.append(f'<rect x="{left}" y="{py0}" width="{pw}" height="{panel_h}" fill="none" stroke="{AXIS}"/>')
        yt = [10 ** e for e in range(math.floor(math.log10(y0)), math.ceil(math.log10(y1)) + 1)
              if y0 <= 10 ** e <= y1] if ylog else nice_ticks(y0, y1)
        for v in yt:
            y = ty(v)
            out.append(f'<line x1="{left}" x2="{left + pw}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/>')
            out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end" fill="{INK2}">{fmt(v)}</text>')
        xt = [10 ** e for e in range(math.floor(math.log10(x0)), math.ceil(math.log10(x1)) + 1)
              if x0 <= 10 ** e <= x1] if xlog else nice_ticks(x0, x1, 8)
        for v in xt:
            x = tx(v)
            out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{py0}" y2="{py0 + panel_h}" stroke="{GRID}"/>')
            if k == len(plots) - 1:
                out.append(f'<text x="{x:.1f}" y="{py0 + panel_h + 16}" text-anchor="middle" fill="{INK2}">{fmt(v)}</text>')
        out.append(f'<text transform="translate({left - 58},{py0 + panel_h / 2}) rotate(-90)" '
                   f'text-anchor="middle" fill="{INK}">{esc(p.get("ylabel", ""))}</text>')
        for b in p.get("bands", []):
            bx, blo, bhi, col = b
            pts = [(tx(a), ty(c)) for a, c in zip(bx, bhi) if x0 <= a <= x1] + \
                  [(tx(a), ty(c)) for a, c in reversed(list(zip(bx, blo))) if x0 <= a <= x1]
            out.append('<polygon points="' + " ".join(f"{a:.1f},{c:.1f}" for a, c in pts) +
                       f'" fill="{col}" fill-opacity="0.18" stroke="none"/>')
        for yv, lab in p.get("hlines", []):
            if y0 <= yv <= y1:
                y = ty(yv)
                out.append(f'<line x1="{left}" x2="{left + pw}" y1="{y:.1f}" y2="{y:.1f}" stroke="{INK2}" stroke-dasharray="5 4"/>')
                out.append(f'<text x="{left + pw - 4}" y="{y - 4:.1f}" text-anchor="end" fill="{INK2}" font-size="11">{esc(lab)}</text>')
        for xv, lab, *row in p.get("vlines", []):
            if x0 <= xv <= x1:
                x = tx(xv)
                out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{py0}" y2="{py0 + panel_h}" stroke="{INK2}" stroke-dasharray="5 4"/>')
                out.append(f'<text x="{x + 4:.1f}" y="{py0 + 14 + 14 * (row[0] if row else 0)}" fill="{INK2}" font-size="11">{esc(lab)}</text>')
        out.append(f'<clipPath id="c{k}"><rect x="{left}" y="{py0}" width="{pw}" height="{panel_h}"/></clipPath>')
        ly = py0 + 10
        for i, s in enumerate(p["series"]):
            col = s.get("colour", COLOURS[i % len(COLOURS)])
            pts = []
            for i_pt in thin(list(s["y"])):
                xv, yv = s["x"][i_pt], s["y"][i_pt]
                if x0 <= xv <= x1 and (not ylog or yv > 0):
                    pts.append(f"{tx(xv):.1f},{ty(yv):.1f}")
            dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
            out.append(f'<polyline clip-path="url(#c{k})" points="{" ".join(pts)}" fill="none" '
                       f'stroke="{col}" stroke-width="{s.get("width", 1.6)}"{dash}/>')
            if s.get("label"):
                out.append(f'<line x1="{left + pw + 12}" x2="{left + pw + 32}" y1="{ly}" y2="{ly}" stroke="{col}" stroke-width="2.4"{dash}/>')
                out.append(f'<text x="{left + pw + 38}" y="{ly + 4}" fill="{INK}" font-size="11">{esc(s["label"])}</text>')
                ly += 17
    out.append(f'<text x="{left + pw / 2}" y="{h - 10}" text-anchor="middle" fill="{INK}">{esc(xlabel)}</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
