"""Figures of docs/research/factory-bearing-data.md, drawn from the result tables.

    python -I figures.py        writes docs/research/figures/factory-data/*.svg
"""
from collections import defaultdict
import csv
from datetime import datetime
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS, OUT = HERE/"results", HERE.parents[2]/"docs/research/figures/factory-data"
INK, SOFT, GRID, SHADE, PALE = "#191919", "#666666", "#e4e4e4", "#f3f3f3", "#c4c4c4"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
PART = {1: "BPFI", 2: "BSF", 3: "BPFO"}
NAME = {"BPFO": "outer race", "BPFI": "inner race", "BSF": "rolling element"}


def rows(name):
    with open(RESULTS/name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def day(t):
    return datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S")


def num(v, digits=0):
    return f"{v:.{digits}f}".replace("-", "−")


class Sheet:
    def __init__(self, w, h):
        self.w, self.h, self.o = w, h, []

    def text(self, x, y, s, size=13, fill=SOFT, anchor="start", weight=400):
        self.o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>')

    def head(self, x, y, title, below):
        self.text(x, y, title, 16, INK, weight=600)
        self.text(x, y+20, below)

    def line(self, x1, y1, x2, y2, color=GRID, extra=""):
        self.o.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}"{extra}/>')

    def rect(self, x, y, w, h, fill):
        self.o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"/>')

    def dot(self, x, y, color, title="", hollow=False, r=3.4):
        look = f'fill="#ffffff" stroke="{color}" stroke-width="1.6"' if hollow else f'fill="{color}"'
        self.o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" {look}>' + (f"<title>{title}</title>" if title else "") + "</circle>")

    def wedge(self, x, y):
        self.o.append(f'<path d="M{x-5:.1f} {y-8:.1f}h10l-5 8z" fill="{INK}"/>')

    def path(self, points, color, width=1.6):
        self.o.append(f'<polyline fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}"/>')

    def save(self, name, title):
        OUT.mkdir(parents=True, exist_ok=True)
        body = "\n".join(self.o)
        (OUT/name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" font-family="Inter, Segoe UI, Arial, sans-serif" role="img">'
                              f'\n<title>{title}</title>\n<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>\n{body}\n</svg>\n', encoding="utf-8", newline="\n")
        print(name, (OUT/name).stat().st_size)


# ---------------------------------------------------------------- 1: every measurement of the damaged bearings
def machines():
    s = Sheet(1200, 640)
    lanes = [("lower", c) for c in (1, 2, 9, 6)] + [("node", 4)] + [("lower", c) for c in (7, 8)] + [("node", 5)] + [("lower", c) for c in (10, 3)]
    side = {"1": "DS", "2": "DS", "3": "FS", "4": "FS", "5": "DS", "6": "FS", "7": "Upper", "8": "DS", "9": "DS", "10": "DS"}
    data = {n: [r for r in rows(f"{n}_records.csv") if r["run"] == "primary"] for n in ("node", "lower")}
    facts = {(int(r["case"])): r for n in ("lower", "node") for r in rows(f"{n}_faults.csv") if r["run"] == "primary" and r["rule"] == "planned"}
    x0, zero, x1, top, step = 220, 690, 1160, 118, 46
    scale = (zero-x0-10)/132
    s.head(20, 36, "Every measurement of the ten damaged bearings, before and after the change", "one line per measurement: long and coloured when a race is named, short when nothing is named")
    for i, (c, t) in enumerate(((BLUE, "damaged race named"), (ORANGE, "other race named"), (AQUA, "rolling element hint"), (PALE, "nothing named"))):
        s.rect(x0+i*185, 74, 12, 12, c)
        s.text(x0+18+i*185, 85, t, fill=INK)
    s.wedge(x0+4*185+6, 84)
    s.text(x0+4*185+18, 85, "first fault label", fill=INK)
    for d in range(-120, 121, 30):
        x = zero+d*scale
        s.line(x, top-8, x, top+step*len(lanes)-6, GRID)
        s.text(x, top+step*len(lanes)+14, num(d), anchor="middle")
    s.text((x0+zero)/2, top+step*len(lanes)+36, "days before the bearing change (old bearing)", anchor="middle")
    s.text((zero+x1)/2, top+step*len(lanes)+36, "days on the new bearing", anchor="middle")
    s.line(zero, top-12, zero, top+step*len(lanes)-6, INK, ' stroke-width="1.6"')
    for i, (name, case) in enumerate(lanes):
        y = top+i*step+12
        fault = facts[case]
        part = fault["part"]
        s.text(20, y+1, f"Case {case}, {NAME[part]}", 13, INK)
        s.text(20, y+17, f"{'2 to 4 kHz' if name == 'node' else 'lower band'}, " + (f"{num(float(fault['lead_to_change_d']))} days" if fault["lead_to_change_d"] else "no lasting alarm"), 12)
        for file in ("test", "train"):
            seq = [r for r in data[name] if r["case"] == str(case) and r["file"] == file and r["side"] == side[str(case)]]
            origin = day(seq[-1]["time"]) if file == "test" else day(seq[0]["time"])
            marks = defaultdict(list)
            label = next((r for r in seq if int(r["label"]) > 0), None)
            for r in seq:
                d = (day(r["time"])-origin).total_seconds()/86400
                x = zero+d*scale+(4 if file == "train" else -4)
                if abs(d) > 128 or r["valid"] != "1":
                    continue
                race, hint = r["planned"].split(), "BSF" in r["hint"].split()
                color = BLUE if part in race else ORANGE if race else AQUA if hint else PALE
                marks[color].append(x)
            for color, h in ((PALE, 5), (AQUA, 13), (ORANGE, 13), (BLUE, 13)):
                if marks[color]:
                    s.o.append(f'<path d="{" ".join(f"M{x:.1f} {y-h:.0f}V{y+h:.0f}" for x in marks[color])}" stroke="{color}" stroke-width="1.7" fill="none"/>')
            if label:
                x = zero+(day(label["time"])-origin).total_seconds()/86400*scale-4
                s.wedge(max(x, x0+6), y-15)
    s.save("machines.svg", "Measurements of ten damaged bearings before and after the change")


# ---------------------------------------------------------------- 2: two years of one motor
def motor():
    s = Sheet(1200, 620)
    data = [r for r in rows("lower_records.csv") if r["run"] == "primary" and r["case"] in ("2", "9") and r["side"] == "DS" and r["valid"] == "1"]
    level = {(r["case"], r["file"], r["time"]): float(r["rms"]) for r in rows("records_sca_lower.csv") if r["side"] == "DS" and r["rms"]}
    data.sort(key=lambda r: r["time"])
    story = json.loads((RESULTS/"agitator.json").read_text())["DS"]
    start, end = datetime(2020, 4, 1), datetime(2022, 7, 10)
    x0, x1 = 70, 1170
    px = lambda t: x0+(x1-x0)*(t-start).total_seconds()/(end-start).total_seconds()      # noqa: E731
    top, high = 110, 270
    py = lambda v: top+high*(1-v/40)        # noqa: E731
    low, tall = 440, 110
    ry = lambda v: low+tall*(1-v/3)         # noqa: E731
    s.head(20, 34, "Two years of one motor: outer race score of every measurement", "envelope 0.5 to 2 kHz, filled: outer race named, hollow: not named, dashed: limit of 16 dB")
    s.text(20, 92, "dB")
    # shade the time with a fault label
    for a, b in (("2020-04-17", "2020-07-06"), ("2021-12-01", "2022-02-28")):
        x, w = px(datetime.fromisoformat(a)), px(datetime.fromisoformat(b))-px(datetime.fromisoformat(a))
        s.rect(x, top, w, high, SHADE)
        s.rect(x, low, w, tall, SHADE)
        s.text(x+w/2, top-8, "fault label", 12, INK, "middle")
    for v in range(0, 41, 8):
        s.line(x0, py(v), x1, py(v))
        s.text(x0-8, py(v)+4, str(v), anchor="end")
    s.line(x0, py(16), x1, py(16), SOFT, ' stroke-width="1.5" stroke-dasharray="6 4"')
    for year, month in [(2020, m) for m in (4, 7, 10)] + [(2021, m) for m in (1, 4, 7, 10)] + [(2022, m) for m in (1, 4, 7)]:
        x = px(datetime(year, month, 1))
        s.line(x, top+high, x, top+high+5, SOFT)
        s.line(x, low+tall, x, low+tall+5, SOFT)
        s.text(x, low+tall+20, f"{('Jan', 'Apr', 'Jul', 'Oct')[(month-1)//3]} {year}", anchor="middle")
    for r in data:
        t, v = day(r["time"]), float(r["db_BPFO"])
        named = "BPFO" in r["planned"].split()
        s.dot(px(t), py(min(v, 40)), BLUE, f"{r['time'][:10]}: {v:.1f} dB, label {r['label']}", not named, 2.6)
        s.dot(px(t), ry(min(3, level[r["case"], r["file"], r["time"]])), BLUE, f"{r['time'][:10]}: {level[r['case'], r['file'], r['time']]:.2f} m/s²", False, 2)
    for t, label in ((datetime(2020, 7, 8), "bearing changed"), (datetime(2022, 3, 2), "bearing changed")):
        s.line(px(t), top, px(t), top+high, INK, ' stroke-width="1.5"')
        s.line(px(t), low, px(t), low+tall, INK, ' stroke-width="1.5"')
        s.text(px(t)+6, top+14, label, 12, INK)
    a = day(story["lasting_outer_alarm"])
    s.line(px(a), top, px(a), top+high, BLUE, ' stroke-width="1.5" stroke-dasharray="3 3"')
    s.text(px(a)-8, top+14, "lasting alarm, 23 May 2021", 12, INK, "end")
    s.text(px(a)-8, top+30, f"{story['days_before_end']} days before the change", 12, INK, "end")
    s.text(20, low-22, "Level of the same measurements, m/s²", 13, INK, weight=600)
    for v in range(0, 4):
        s.line(x0, ry(v), x1, ry(v))
        s.text(x0-8, ry(v)+4, str(v), anchor="end")
    s.save("motor-history.svg", "Two years of one motor")


# ---------------------------------------------------------------- 3: record length and false alarms
def length():
    s = Sheet(1200, 470)
    table = rows("length_summary.csv")
    revs = ("22", "37", "53", "full")
    healthy = json.loads((RESULTS/"node_summary.json").read_text())["main | planned | all"]["per_machine"]
    from_factory = {"22": healthy["8/11"], "37": healthy["4"], "53": healthy["5"]}
    top, high = 100, 290

    def panel(x0, w, title, below, series):
        s.head(x0-50, 36, title, below)
        s.text(x0-50, 84, "%")
        for v in range(0, 101, 20):
            y = top+high*(1-v/100)
            s.line(x0, y, x0+w, y)
            s.text(x0-8, y+4, str(v), anchor="end")
        for i, r in enumerate(revs):
            x = x0+w*(i+.5)/4
            s.text(x, top+high+20, "whole record" if r == "full" else r, anchor="middle")
            s.text(x, top+high+36, "240 to 330" if r == "full" else ("0.9 s at 1500 rpm" if r == "22" else "1.5 s" if r == "37" else "2.1 s"), 12, anchor="middle")
        s.text(x0+w/2, top+high+60, "revolutions in the record", anchor="middle")
        for k, (color, label, points) in enumerate(series):
            at = {r: x0+w*(i+.5)/4+(k-(len(series)-1)/2)*16 for i, r in enumerate(revs)}
            y = lambda v: top+high*(1-v/100)        # noqa: E731
            for r, (hit, n, lo, hi) in points.items():
                s.line(at[r], y(lo), at[r], y(hi), color, ' stroke-width="2"')
            s.path([(at[r], y(100*p[0]/p[1])) for r, p in points.items()], color)
            for r, (hit, n, lo, hi) in points.items():
                s.dot(at[r], y(100*hit/n), color, f"{label}, {r} revolutions: {hit} of {n}", False, 5)
            s.dot(x0+w+18, top+12+k*22, color, "", False, 5)
            s.text(x0+w+30, top+16+k*22, label, fill=INK)

    def pick(name, what):
        return {r["revolutions"]: (int(r["hit"]), int(r["pieces"]), float(r["ci_low"]), float(r["ci_high"]))
                for r in sorted((r for r in table if r["set"] == name and r["what"] == what), key=lambda r: revs.index(r["revolutions"]))}

    def wilson(k, n, z=1.96):
        p = k/n
        c, h = (p+z*z/2/n)/(1+z*z/n), z*(p*(1-p)/n+z*z/4/n/n)**.5/(1+z*z/n)
        return 100*max(0, c-h), 100*min(1, c+h)

    factory = {r: (m["false"], m["valid"], *wilson(m["false"], m["valid"])) for r, m in from_factory.items()}
    panel(70, 370, "Healthy bearings: false race alarm", "share of records or pieces, bars: 95 % interval", [
        (BLUE, "UORED, lab", pick("UORED", "race alarm on healthy")), (ORANGE, "HUST, lab", pick("HUST", "race alarm on healthy")),
        (AQUA, "factory", factory)])
    panel(690, 370, "Damaged races: named", "the same pieces, laboratory only", [
        (BLUE, "Madrid", pick("Madrid", "damaged race named")), (ORANGE, "HUST", pick("HUST", "damaged race named"))])
    s.save("record-length.svg", "False alarms and detection against the record length")


# ---------------------------------------------------------------- 4: wrong bearing orders
def orders():
    s = Sheet(1200, 620)
    data = defaultdict(list)
    for r in rows("figure_spectra.csv"):
        data[r["id"]].append((float(r["order"]), float(r["db"])))
    x0, w, high = 60, 1110, 180
    sheets = (("13_500_S1_OR_F4_R1", 5.645, 6.143, "Madrid, deepest outer race fault", "order of the same size from another maker: 5.645, measured: 6.143"),
              ("B600", 4.915, 4.714, "HUST 6206, ball fault without load", "twice the ball spin in the data paper: 4.915, measured: 4.714"))
    for i, (name, table, real, title, below) in enumerate(sheets):
        top = 90+i*295
        s.head(20, top-54, title, below)
        s.text(20, top-8, "dB")
        px = lambda o: x0+w*o/10                                # noqa: E731
        py = lambda v: top+high*(1-max(0, min(60, v))/60)       # noqa: E731
        s.rect(px(table*.975), top, w*table*.05/10, high, "#fbd9c6")
        for v in range(0, 61, 20):
            s.line(x0, py(v), x0+w, py(v))
            s.text(x0-8, py(v)+4, str(v), anchor="end")
        s.path([(px(o), py(v)) for o, v in data[name]], BLUE, 1.3)
        for o in range(0, 11):
            s.text(px(o), top+high+18, str(o), anchor="middle")
        s.text(px(table)+(w*table*.025/10+8 if table > real else -w*table*.025/10-8), top+16, "searched here", 12, INK, "start" if table > real else "end")
        peak = max(v for o, v in data[name] if abs(o-real) < .05)
        s.text(px(real)+(8 if real > table else -8), max(top+34, py(peak)+10), f"line at {real:.2f}", 12, INK, "start" if real > table else "end")
    s.text(x0+w/2, 90+295+high+40, "order, lines per shaft revolution", anchor="middle")
    s.save("bearing-orders.svg", "Wrong bearing orders hide strong faults")


# ---------------------------------------------------------------- 5: rolling element faults
def balls():
    s = Sheet(1200, 480)
    top, high = 100, 290
    s.head(20, 36, "Ball line at twice the spin", "2 to 4 kHz, one dot per tuning record")
    x0, w = 60, 420
    py = lambda v: top+high*(1-v/50)        # noqa: E731
    s.text(20, 84, "dB")
    for v in range(0, 51, 10):
        s.line(x0, py(v), x0+w, py(v))
        s.text(x0-8, py(v)+4, str(v), anchor="end")
    s.line(x0, py(16), x0+w, py(16), SOFT, ' stroke-width="1.5" stroke-dasharray="6 4"')
    data = [r for r in rows("ball_patterns_tune.csv") if r["band"] == "2000-4000"]
    for i, name in enumerate(("HUST", "UORED", "Ottawa")):
        x = x0+w*(i+.5)/3
        s.text(x, top+high+22, name, 13, INK, "middle")
        for kind, color, dx in (("healthy", ORANGE, -26), ("ball", BLUE, 26)):
            g = sorted((r for r in data if r["set"] == name and r["kind"] == kind), key=lambda r: float(r["spin2"]))
            for j, r in enumerate(g):
                s.dot(x+dx+(j % 5-2)*6, py(float(r["spin2"])), color, f"{r['id']}, {kind}: {r['spin2']} dB", False, 4)
    s.dot(x0+110, top+high+48, ORANGE, "", False, 5)
    s.text(x0+122, top+high+52, "healthy", fill=INK)
    s.dot(x0+230, top+high+48, BLUE, "", False, 5)
    s.text(x0+242, top+high+52, "ball fault", fill=INK)
    # the pump: score above, level below
    x0, w, high, low, tall = 640, 530, 170, 330, 60
    s.head(600, 36, "Pump, case 5: the last ten days before the change", "ball score of every measurement, filled: hint given, hollow: no hint")
    s.text(600, 84, "dB")
    seq = [r for r in rows("node_records.csv") if r["run"] == "primary" and r["case"] == "5" and r["file"] == "test" and int(r["label"]) > 0]
    start, end = datetime(2021, 5, 31, 12), datetime(2021, 6, 9, 12)
    px = lambda t: x0+w*(t-start).total_seconds()/(end-start).total_seconds()      # noqa: E731
    py = lambda v: top+high*(1-v/30)        # noqa: E731
    ry = lambda v: low+tall*(1-v/3)         # noqa: E731
    for v in range(0, 31, 10):
        s.line(x0, py(v), x0+w, py(v))
        s.text(x0-8, py(v)+4, str(v), anchor="end")
    s.line(x0, py(16), x0+w, py(16), SOFT, ' stroke-width="1.5" stroke-dasharray="6 4"')
    s.text(600, low-18, "Level against the learned level", 13, INK, weight=600)
    for v in (0, 1, 2, 3):
        s.line(x0, ry(v), x0+w, ry(v))
        s.text(x0-8, ry(v)+4, f"{v} ×", anchor="end")
    for d in range(1, 10):
        s.text(px(datetime(2021, 6, d, 0)), low+tall+22, f"{d} Jun", anchor="middle")
    for r in seq:
        t = r["time"][:16].replace("T", " ")
        s.dot(px(day(r["time"])), py(float(r["db_BSF"])), BLUE, f"{t}: {float(r['db_BSF']):.1f} dB, hint: {'yes' if r['hint'] else 'no'}", "BSF" not in r["hint"], 5)
        s.dot(px(day(r["time"])), ry(float(r["rms_ratio"])), BLUE, f"{t}: {float(r['rms_ratio']):.2f} times the learned level", False, 4)
    s.save("rolling-elements.svg", "Rolling element faults")


if __name__ == "__main__":
    machines()
    motor()
    length()
    orders()
    balls()
