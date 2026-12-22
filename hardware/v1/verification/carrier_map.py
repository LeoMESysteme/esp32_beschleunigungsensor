"""Draws where the power and the signals of carrier Rev A go: power-path.svg and signal-paths.svg.

    python hardware/v1/verification/carrier_map.py

Parts, values and builds come from carrier/bom.csv, connections from the pad nets of carrier/carrier.kicad_pcb. Every line of
the drawings is checked against those nets first; a change of the board that breaks a path stops the script. Standard library only.
"""
import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CARRIER = HERE.parent / "carrier"
INK, SOFT, LINE = "#191919", "#666666", "#8a8a8a"
BLUE, ORANGE, GREEN, VIOLET, RED, PAPER, FILL = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#d63031", "#ffffff", "#f3f4f6"
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

BOM = {r["Reference"]: r for r in csv.DictReader((CARRIER / "bom.csv").open(encoding="utf8"))}
PADS = {}
for block in re.split(r"\n\s*\(footprint ", (CARRIER / "carrier.kicad_pcb").read_text("utf8"))[1:]:
    ref = re.search(r'\(property "Reference" "([^"]+)"', block)[1]
    for pad in re.split(r"\n\s*\(pad ", block)[1:]:
        name, net = re.match(r'"([^"]*)"', pad)[1], re.search(r'\(net \d+ "([^"]*)"\)', pad)
        if name:
            PADS[ref, name] = net[1].lstrip("/") if net else ""


def value(ref):
    return BOM[ref]["Value or candidate"]


def joined(net, *pads):
    """All pads (part, number) lie on this net."""
    for pad in pads:
        if PADS[pad] != net:
            raise SystemExit(f"{pad} has net {PADS[pad]!r}, the drawing says {net!r}")


def through(ref, a, b):
    """A part with two pads lies between two nets."""
    if {PADS[ref, "1"], PADS[ref, "2"]} != {a, b}:
        raise SystemExit(f"{ref} connects {PADS[ref, '1']} and {PADS[ref, '2']}, the drawing says {a} and {b}")


def dashed(dash):
    return f' stroke-dasharray="{dash}"' if dash else ""


class Drawing:
    def __init__(self, width, height, title, desc, larger=0):
        self.larger = larger                            # added to every font size
        self.head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="{FONT}">\n<title>{title}</title>\n<desc>{desc}</desc>\n<rect width="{width}" height="{height}" fill="{PAPER}"/>'
        self.o = []

    def text(self, x, y, t, size=13, colour=INK, anchor="start", weight=None):
        extra = f' font-weight="{weight}"' if weight else ""
        self.o.append(f'<text x="{x:g}" y="{y:g}" font-size="{size + self.larger:g}" fill="{colour}" text-anchor="{anchor}"{extra}>{str(t).replace("&", "&amp;").replace("<", "&lt;")}</text>')

    def path(self, d, colour=INK, width=2, dash=None, fill="none"):
        self.o.append(f'<path d="{d}" fill="{fill}" stroke="{colour}" stroke-width="{width}"{dashed(dash)}/>')

    def box(self, x, y, w, h, colour=LINE, fill=FILL, dash=None, width=1.5):
        self.o.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="4" fill="{fill}" stroke="{colour}" stroke-width="{width}"{dashed(dash)}/>')

    def dot(self, x, y, colour=INK, r=4):
        self.o.append(f'<circle cx="{x:g}" cy="{y:g}" r="{r}" fill="{colour}"/>')

    def arrow(self, x, y, colour, way="right", s=6):
        d = {"right": f"M{x-s*1.6} {y-s}L{x} {y}L{x-s*1.6} {y+s}Z", "left": f"M{x+s*1.6} {y-s}L{x} {y}L{x+s*1.6} {y+s}Z", "down": f"M{x-s} {y-s*1.6}L{x} {y}L{x+s} {y-s*1.6}Z"}[way]
        self.path(d, colour, 1, fill=colour)

    def resistor(self, x, y, colour=INK, w=30, down=False):
        self.o.append(f'<rect x="{x - (6 if down else w/2):g}" y="{y - (w/2 if down else 6):g}" width="{12 if down else w}" height="{w if down else 12}" fill="{PAPER}" stroke="{colour}" stroke-width="1.8"/>')

    def save(self, name):
        (HERE / name).write_text("\n".join([self.head, *self.o, "</svg>"]) + "\n", encoding="utf8", newline="\n")
        print(name)


def power():
    # The battery path, contact by contact, and what hangs on the 3.3 V rail.
    joined("BAT_IN", ("P2", "2"), ("D1", "2"))
    through("D1", "BAT_RECT", "BAT_IN")
    through("F1", "BAT_RECT", "BAT_PROT")
    joined("BAT_PROT", ("C1", "1"), ("R3", "1"), ("TP4", "1"), ("U3", "5"), ("U3", "6"))
    joined("GND", ("P2", "4"), ("P1", "2"), ("P4", "4"))
    joined("VBUCK", ("U3", "1"), ("U3", "10"))
    through("R1", "VBUCK", "V3")
    through("R3", "BAT_PROT", "VBAT_ADC")
    through("R4", "VBAT_ADC", "GND")
    joined("V3", ("U1", "12"), ("U2", "14"), ("U5", "5"), ("U6", "5"), ("U4", "1"), ("U8", "1"), ("U9", "1"), ("U13", "1"), ("TP2", "1"))
    joined("VBUS", ("U1", "14"), ("TP3", "1"))
    joined("VBAT_ADC", ("U1", "3"))
    if BOM["R1"]["Assembly"] != "DNP":
        raise SystemExit("R1 is fitted now, the drawing shows it open")
    d = Drawing(1180, 700, "Power path of carrier Rev A",
                f"The battery at P2 contact 2 runs through the diode D1 ({value('D1')}), the fuse F1 ({value('F1')}) and the converter U3 ({value('U3')}) to R1. R1 is not "
                "fitted, so the battery does not reach the 3.3 V rail V3 yet. On the bench USB-C feeds V3 through the regulator of the XIAO. Load switches, controlled by the "
                "I/O expander U2, connect the encoder at P1, the SD NAND and the sensor at P4 to V3. All connections are taken from the board file.")
    d.text(30, 34, "Power path of carrier Rev A", 18, weight=600)
    d.text(30, 55, "Traced through the pads of the board file. Blue: battery. Orange: USB. Green: 3.3 V. Violet: DMS build only", 13, SOFT)
    y = 130
    # battery
    d.box(30, y - 32, 118, 64, BLUE)
    d.text(89, y - 11, "P2 battery", 14, anchor="middle", weight=600)
    d.text(89, y + 7, "2 BAT+", 13, anchor="middle")
    d.text(89, y + 24, "4 GND", 13, SOFT, "middle")
    d.path(f"M148 {y}H222M250 {y}H330M382 {y}H560", BLUE, 3)
    d.path(f"M222 {y-14}V{y+14}L248 {y}Z", BLUE, 2, fill=PAPER)
    d.path(f"M250 {y-14}V{y+14}", BLUE, 3)
    d.text(236, y - 41, "D1 reverse polarity", 13, anchor="middle", weight=600)
    d.text(236, y - 24, value("D1"), 12, SOFT, "middle")
    d.box(330, y - 9, 52, 18, BLUE, PAPER)
    d.path(f"M330 {y}H382", BLUE, 1.5)
    d.text(384, y - 41, "F1 resettable fuse", 13, anchor="middle", weight=600)
    d.text(384, y - 24, value("F1").replace(" or 0R", ""), 12, SOFT, "middle")
    d.dot(425, y, BLUE)
    d.path(f"M425 {y}V{y+24}M413 {y+24}H437M413 {y+31}H437M425 {y+31}V{y+46}M416 {y+46}H434", BLUE, 2)
    d.text(443, y + 34, f"C1 {value('C1').split()[0].replace('u', ' µ')}F", 12, SOFT)
    d.dot(530, y, BLUE)
    d.path(f"M530 {y}V{y+64}", BLUE, 1.5)
    d.text(466, y + 82, "R3, R4: half of it to GPIO3", 12, SOFT)
    d.box(560, y - 38, 128, 76, BLUE)
    d.text(624, y - 14, "U3 converter", 14, anchor="middle", weight=600)
    d.text(624, y + 4, value("U3").replace("DSKR", ""), 12, SOFT, "middle")
    d.text(624, y + 22, f"with L1 {value('L1').split()[0].replace('uH', ' µH')}", 12, SOFT, "middle")
    # R1 open, rail
    rail = 290
    d.path(f"M688 {y}H770V{y+44}", BLUE, 3)
    d.path(f"M770 {y+92}V{rail}", GREEN, 3)
    d.dot(770, y + 48, BLUE, 5)
    d.dot(770, y + 90, GREEN, 5)
    d.path(f"M770 {y+90}L752 {y+54}", RED, 2.5)
    d.text(786, y + 62, "R1 open", 14, RED, weight=600)
    d.text(786, y + 80, "fit only for battery operation,", 12, SOFT)
    d.text(786, y + 96, "never together with USB", 12, SOFT)
    d.path(f"M40 {rail}H1140", GREEN, 5)
    d.text(40, rail - 12, "V3, the 3.3 V rail", 14, weight=600)
    # USB
    d.box(1040, y - 32, 110, 64, ORANGE)
    d.text(1095, y - 6, "USB-C", 14, anchor="middle", weight=600)
    d.text(1095, y + 13, "VBUS 5 V", 12, SOFT, "middle")
    d.path(f"M1040 {y}H998", ORANGE, 3)
    d.box(850, y - 38, 148, 76, ORANGE)
    d.text(924, y - 14, "U1 XIAO", 14, anchor="middle", weight=600)
    d.text(924, y + 4, "own 3.3 V regulator", 12, SOFT, "middle")
    d.text(924, y + 22, "and the ESP32-S3", 12, SOFT, "middle")
    d.path(f"M978 {y+38}V{rail}", GREEN, 3)
    d.arrow(978, rail - 3, GREEN, "down")
    # consumers
    PORT = {"2": "P0", "3": "P1", "4": "P2", "5": "P3", "7": "P4", "8": "P5", "9": "P6", "10": "P7"}      # TCA6408A, RGT package
    column = [("U4", "ENC_3V3", "Encoder", ["P1 contact 1"], None, GREEN), ("U9", "SD_3V3", "SD NAND", [f"U7 {value('U7').split('-')[0]}", "for recordings"], None, GREEN),
              ("U8", "HEAD_3V3", "Sensor IIS3DWB", ["P4 contact 6", "SPI build"], "R36", GREEN), ("U13", "EXC_3V3", "Bridge supply", ["P4 contact 6", "DMS build"], "R40", VIOLET)]
    for i, (ref, net, name, lines, link, colour) in enumerate(column):
        x = 120 + i * 200
        enable = PADS[ref, "3"]
        port = next(PORT[p] for (r, p), n in PADS.items() if r == "U2" and n == enable and p in PORT)
        joined(net, (ref, "6"))
        if link:
            through(link, net, "SENSOR_6")
            joined("SENSOR_6", ("P4", "6"))
        else:
            joined(net, ("P1", "1") if ref == "U4" else ("U7", "8"))
        d.dot(x, rail, colour)
        d.path(f"M{x} {rail}V346M{x} 410V{'498' if link else '560'}", colour, 2.5, "7 4" if colour == VIOLET else None)
        d.box(x - 62, 346, 124, 64, colour, dash="6 4" if colour == VIOLET else None)
        d.text(x, 370, f"{ref} switch", 14, anchor="middle", weight=600)
        d.text(x, 389, value(ref).replace("DCKR", ""), 12, SOFT, "middle")
        d.text(x, 404, f"on by U2 port {port}", 11.5, SOFT, "middle")
        d.text(x + 9, 436, net, 12, SOFT)
        if link:
            d.path(f"M{x} 528V560", colour, 2.5, "7 4" if colour == VIOLET else None)
            d.resistor(x, 513, colour, 30, True)
            d.text(x + 14, 510, f"{link} 0 Ω", 13, weight=600)
        d.arrow(x, 560, colour, "down")
        d.box(x - 78, 562, 156, 74, colour, PAPER, "6 4" if colour == VIOLET else None)
        d.text(x, 585, name, 14, anchor="middle", weight=600)
        for k, t in enumerate(lines):
            d.text(x, 604 + 17 * k, t, 12, SOFT, "middle")
    d.path("M520 654V662H720V654", RED, 1.5)
    d.text(620, 682, "R36 or R40, never both", 13, RED, "middle", 600)
    for ref in ("R36", "R40"):
        if (BOM[ref]["Assembly"] == "Fit") == (BOM[ref]["DMS assembly"] == "Fit"):
            raise SystemExit(f"{ref} is the same in both builds")
    # always on
    x = 960
    d.dot(x, rail, GREEN)
    d.path(f"M{x} {rail}V346", GREEN, 2.5)
    d.box(850, 346, 300, 142, GREEN)
    d.text(866, 370, "Always on", 14, weight=600)
    for k, t in enumerate((f"U2 {value('U2').replace('ARGTR', 'A')}, the I/O expander on I²C", "U5, U6 Schmitt triggers of the speed inputs", "Pull-ups of I²C (R6, R7)", "DMS build: U12 ADS1234, analog side over R46")):
        d.text(866, 393 + 20 * k, t, 12, SOFT)
    joined("V3", ("U12", "1"))
    through("R46", "V3", "AVDD")
    d.text(866, 478, "Test points: TP2 on V3, TP4 on BAT_PROT", 12.5, SOFT)
    joined("BAT_PROT", ("TP4", "1"))
    d.text(850, 520, "At power-up R8, R9, R10 and R12 hold all", 12.5, SOFT)
    d.text(850, 538, "switches off until the firmware sets U2.", 12.5, SOFT)
    for ref, net in (("R8", "EN_HEAD"), ("R9", "EN_SD"), ("R10", "EN_E"), ("R12", "EXC_EN")):
        through(ref, net, "GND")
    d.save("power-path.svg")


def signals():
    d = Drawing(1180, 850, "Signal paths of carrier Rev A",
                "Every signal between the XIAO, the parts on the board and the connectors P1, P4 and P5, with GPIO number, contact and series resistors. The sensor at P4 and "
                "the SD NAND share SCK, MOSI and MISO and have separate chip selects on GPIO4 and GPIO41. The DMS build uses contacts 1 and 2 of P4 for the bridge signal. "
                "All connections are taken from the board file.", larger=3)
    d.text(30, 34, "Signal paths of carrier Rev A", 18, weight=600)
    d.text(30, 60, "Traced through the pads of the board file. Green: speed. Blue: sensor and SD NAND on SPI. Violet: DMS build only. Grey: service and control", 13, SOFT)
    left, right = 210, 960
    XIAO = {"1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 43, "8": 44, "9": 7, "10": 8, "11": 9, "15": 39, "16": 40, "17": 41}

    def pin(pad, net, y, colour):
        joined(net, ("U1", pad))
        d.text(left - 12, y + 5, f"GPIO{XIAO[pad]}", 13, INK, "end")
        d.dot(left, y, colour)

    def part(x, y, ref, text=None, colour=INK, below=False):
        d.resistor(x, y, colour)
        d.text(x, y + 24 if below else y - 11, f"{ref} {text or value(ref).split()[0].replace('R', ' Ω')}", 12, anchor="middle")

    d.box(70, 84, left - 70, 736, LINE, FILL)
    d.text(86, 108, "U1 XIAO", 15, weight=600)
    # speed
    d.box(right, 96, 190, 146, GREEN)
    d.text(right + 95, 117, "P1 speed", 14, anchor="middle", weight=600)
    for i, (pad, ch, contact, y) in enumerate((("1", "A", "3", 154), ("2", "B", "4", 214))):
        tvs, rs, rb, clamp, cap, gate = f"D{4+i}", f"R{16+i}", f"R{18+i}", f"D{6+i}", f"C{10+i}", f"U{5+i}"
        joined(f"PULSE_{ch}", ("P1", contact), (tvs, "1"))
        through(rs, f"PULSE_{ch}", f"IN_{ch}")
        through(rb, f"IN_{ch}", "GND")
        joined(f"IN_{ch}", (clamp, "1"), (cap, "1"), (gate, "2"))
        joined(f"RPM_{ch}", (gate, "4"))
        pin(pad, f"RPM_{ch}", y, GREEN)
        d.path(f"M{left} {y}H{right}", GREEN, 2.5)
        d.path(f"M392 {y-15}L360 {y}L392 {y+15}Z", GREEN, 2, fill=PAPER)
        d.text(350, y - 20, f"{gate} Schmitt trigger", 12, anchor="middle")
        d.text(530, y - 9, f"{rb} {value(rb).split()[0].replace('k', ' k')}Ω, {clamp}, {cap} to GND", 12, SOFT, "middle")
        d.dot(530, y, GREEN, 3.5)
        part(680, y, rs, f"{value(rs).split()[0].replace('k', ' k')}Ω")
        d.dot(820, y, GREEN, 3.5)
        d.text(820, y - 8, f"{tvs} TVS to GND", 12, SOFT, "middle")
        d.arrow(left + 8, y, GREEN, "left")
        d.text(right + 12, y + 5, f"{contact} {ch}", 13)
    # battery voltage
    y = 270
    pin("3", "VBAT_ADC", y, LINE)
    d.path(f"M{left} {y}H{520}", LINE, 2)
    d.arrow(left + 8, y, LINE, "left")
    d.text(532, y + 5, "Battery voltage, halved by R3 and R4 (1 MΩ each)", 13)
    # SPI
    d.box(right, 262, 190, 300, BLUE)
    d.text(right + 95, 284, "P4 sensor on M8", 14, anchor="middle", weight=600)
    d.text(right + 95, 302, "SPI build / DMS build", 12, SOFT, "middle")
    d.box(560, 582, 200, 88, BLUE)
    d.text(660, 606, "U7 SD NAND", 14, anchor="middle", weight=600)
    d.text(660, 625, value("U7"), 12, SOFT, "middle")
    d.text(660, 643, "own supply through U9", 12, SOFT, "middle")
    rows = (("9", "SCK", "R29", "3", "R23", "SD_SCK", "3", "SCK / open", 326, 350), ("11", "MOSI", "R30", "1", "R24", "SD_DI", "5", "MOSI / +Ud", 374, 445),
            ("10", "MISO", "R14", "5", "R25", "SD_DO", "6", "MISO / open", 422, 540))
    for k, (pad, net, series, contact, branch, sd, sdpin, label, y, bx) in enumerate(rows):
        through(series, net, f"SENSOR_{contact}")
        joined(f"SENSOR_{contact}", ("P4", contact))
        through(branch, net, sd)
        joined(sd, ("U7", sdpin))
        pin(pad, net, y, BLUE)
        d.path(f"M{left} {y}H{right}", BLUE, 2.5)
        d.text(left + 22, y - 8, net, 12.5, SOFT)
        part(850, y, series)
        d.dot(bx, y, BLUE)
        by = 598 + 26 * k
        d.path(f"M{bx} {y}V{by}H560", BLUE, 2)
        d.resistor(bx, 530, BLUE, 30, True)
        d.text(bx + 11, 535, f"{branch} {value(branch).replace('R', ' Ω')}", 12)
        d.text(right + 12, y + 5, f"{contact} {label}", 13)
        d.arrow(right if net != "MISO" else left + 8, y, BLUE, "right" if net != "MISO" else "left")
    y = 470
    through("R15", "HEAD_CS", "SENSOR_2")
    through("R31", "HEAD_3V3", "SENSOR_2")
    joined("SENSOR_2", ("P4", "2"))
    pin("4", "HEAD_CS", y, BLUE)
    d.path(f"M{left} {y}H{right}", BLUE, 2.5)
    d.text(left + 22, y - 8, "HEAD_CS", 12.5, SOFT)
    part(850, y, "R15")
    d.arrow(right, y, BLUE)
    d.text(right + 12, y + 5, "2 CS / −Ud", 13)
    d.text(right + 12, 512, "4 GND / −Us", 13)
    d.text(right + 12, 542, "6 3.3 V / +Us", 13)
    y = 650
    joined("SD_CS", ("U7", "2"))
    through("R26", "SD_3V3", "SD_CS")
    pin("17", "SD_CS", y + 10, BLUE)
    d.path(f"M{left} {y+10}H560", BLUE, 2.5)
    d.arrow(560, y + 10, BLUE)
    d.text(left + 22, y + 2, "SD_CS", 12.5, SOFT)
    # DMS
    for r, c, n in (("R41", "1", "AINP"), ("R42", "2", "AINN")):
        through(r, f"SENSOR_{c}", n)
        joined(n, ("U12", "11" if n == "AINP" else "12"))
    joined("ADC_SCLK", ("U12", "27"))
    joined("ADC_DOUT", ("U12", "28"))
    d.box(790, 582, 150, 88, VIOLET, dash="6 4")
    d.text(865, 606, "U12 ADS1234", 14, anchor="middle", weight=600)
    d.text(865, 625, "channel 1, gain 128", 12, SOFT, "middle")
    d.text(865, 643, "DMS build only", 12, SOFT, "middle")
    d.path("M940 620H1050V564", VIOLET, 2, "6 4")
    d.text(958, 640, "P4 contacts 1 and 2 through", 12, SOFT)
    d.text(958, 656, f"R41, R42 ({value('R41').replace('R', ' Ω')})", 12, SOFT)
    pin("15", "ADC_SCLK", 704, VIOLET)
    pin("16", "ADC_DOUT", 730, VIOLET)
    d.path(f"M{left} 704H850V670M{left} 730H880V670", VIOLET, 2, "6 4")
    d.text(left + 22, 697, "ADC_SCLK, ADC_DOUT", 12.5, SOFT)
    # service
    joined("TX", ("P5", "1"))
    joined("RX", ("P5", "2"))
    joined("SDA", ("U2", "13"))
    joined("SCL", ("U2", "12"))
    pin("5", "SDA", 766, LINE)
    pin("6", "SCL", 788, LINE)
    d.path(f"M{left} 766H330M{left} 788H330", LINE, 2)
    d.text(342, 782, "I²C to the I/O expander U2 (R6, R7 4.7 kΩ pull-ups)", 13)
    d.text(740, 782, "GPIO43 TX, GPIO44 RX: service UART at P5, 3.3 V", 13)
    joined("TX", ("U1", "7"))
    joined("RX", ("U1", "8"))
    d.save("signal-paths.svg")


if __name__ == "__main__":
    power()
    signals()
