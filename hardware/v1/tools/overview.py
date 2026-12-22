"""Draw overview.svg: a Blender render of the open Rev A assembly with a connector overlay.

The render and the picture positions of all label targets come from one Blender run, so the lines end on the parts:

    python hardware/v1/tools/render_blender.py overview                 (photo-overview.jpg and .json in renders/)
    <FreeCAD>/bin/python.exe hardware/v1/tools/overview.py              (needs fontTools and Pillow, both in FreeCAD)

Text is set in Bahnschrift, the DIN 1451 face of Windows, and stored as outlines: an SVG shown as an image cannot load
fonts. The full text is in <desc>. A line is dark on light ground and light on dark ground, switched along its way.
"""
import base64
import io
import json
import os
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image

V1 = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else V1 / 'renders'
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else V1 / 'overview.svg'
FONT = Path(os.environ.get('OVERVIEW_FONT', r'C:\Windows\Fonts\bahnschrift.ttf'))
W, H = 1600, 1000
INK, SOFT, PALE, LINE, ALERT = '#15191d', '#4f585f', '#f4f5f6', '#9aa2a8', '#b3261e'
WIRE = {'brown': '#7b4526', 'white': '#ffffff', 'blue': '#2359b8', 'black': '#1b1e21', 'grey': '#8c9298', 'pink': '#e58aad',
        'red': '#c8261d', 'yellow': '#e6b413', 'green': '#24834a'}

photo = Image.open(SRC / 'photo-overview.jpg').convert('RGB')
light = photo.convert('L').resize((W, H), Image.LANCZOS)
at = {k: (x * W, y * H) for k, (x, y) in json.loads((SRC / 'photo-overview.json').read_text(encoding='utf8')).items()}
words = []          # everything that is set, for the description


class Face:
    """One static cut of the variable font; glyph outlines are defined once and reused."""
    defs = {}

    def __init__(self, key, weight):
        font = instantiateVariableFont(TTFont(FONT), {'wght': weight, 'wdth': 100})
        self.key, self.upm = key, font['head'].unitsPerEm
        self.glyphs, self.cmap, self.hmtx = font.getGlyphSet(), font.getBestCmap(), font['hmtx']

    def width(self, s, size):
        return sum(self.hmtx[self.cmap[ord(c)]][0] for c in s) * size / self.upm

    def set(self, x, y, s, size, fill=INK, anchor='start'):
        words.append(s)
        x -= {'start': 0, 'middle': .5, 'end': 1}[anchor] * self.width(s, size)
        k, out, pen_x = size / self.upm, [], 0
        for c in s:
            name, gid = self.cmap[ord(c)], f'{self.key}{ord(c):x}'
            if gid not in Face.defs:
                pen = SVGPathPen(self.glyphs, lambda v: f'{v:.0f}')
                self.glyphs[name].draw(TransformPen(pen, (1, 0, 0, -1, 0, 0)))
                Face.defs[gid] = pen.getCommands()
            if Face.defs[gid]:
                out.append(f'<use href="#{gid}" x="{pen_x}"/>')
            pen_x += self.hmtx[name][0]
        return f'<g transform="translate({x:.1f} {y:.1f}) scale({k:.5f})" fill="{fill}">{"".join(out)}</g>'


THIN, TEXT, BOLD = Face('a', 300), Face('b', 400), Face('c', 600)


def rule(x0, y, x1, w=.6, c=LINE):
    return f'<path d="M{x0:.1f} {y:.1f}H{x1:.1f}" stroke="{c}" stroke-width="{w}"/>'


def dark(x, y):
    x, y = min(max(int(x), 2), W - 3), min(max(int(y), 2), H - 3)
    return sum(light.getpixel((x + i, y + j)) for i in (-2, 0, 2) for j in (-2, 0, 2)) / 9 < 118


def leader(points, w=1.35):
    """Line from the label to its target with a small ring at the target. The tone follows the ground."""
    steps = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        n = max(1, round(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5 / 3))
        steps += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    steps.append(points[-1])
    runs = []
    for a, b in zip(steps, steps[1:]):
        tone = dark((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if runs and runs[-1][0] == tone:
            runs[-1][1].append(b)
        else:
            runs.append([tone, [a, b]])
    merged = []        # runs under 12 units are glints or gaps between parts, not a change of ground
    for tone, pts in runs:
        if merged and (len(pts) < 5 or merged[-1][0] == tone):
            merged[-1][1] += pts[1:]
        else:
            merged.append([tone, pts])
    x, y = points[-1]
    tone = merged[-1][0]
    return ''.join(f'<path d="M{"L".join(f"{px:.1f} {py:.1f}" for px, py in pts)}" stroke="{PALE if t else INK}" stroke-width="{w}" fill="none"/>'
                   for t, pts in merged) + (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.2" fill="{INK if tone else PALE}" stroke="{PALE if tone else INK}" '
                                            f'stroke-width="{w + .15}"/>')


def wire(x, y, colour):
    if colour == 'white':
        return f'<path d="M{x} {y}h30" stroke="#8d959b" stroke-width="6.2"/><path d="M{x + .7} {y}h28.6" stroke="#fff" stroke-width="4.8"/>'
    return f'<path d="M{x} {y}h30" stroke="{WIRE[colour]}" stroke-width="5"/>'


def heading(x, y, ref, name, right):
    return BOLD.set(x, y, ref, 27) + TEXT.set(x + BOLD.width(ref, 27) + 11, y, name, 21, SOFT) + rule(x, y + 13, right, 1.4, INK)


def row(x, y, right, number, colour, cells):
    """One contact: number, wire and its texts at the given offsets."""
    return (BOLD.set(x, y, number, 19) + (wire(x + 24, y - 6.7, colour) if colour else '')
            + ''.join(TEXT.set(x + dx, y, s, 20, SOFT if s == 'open' else INK) for dx, s in cells) + rule(x, y + 9, right))


def main():
    buf = io.BytesIO()
    photo.save(buf, 'JPEG', quality=86, optimize=True, progressive=True, subsampling=0)
    o = [THIN.set(54, 82, 'Carrier Rev A', 52), TEXT.set(57, 114, 'Connections in the open case, SPI build', 21, SOFT)]

    x, right = 492, 700                      # battery, left of its cable
    o.append(heading(x, 66, 'P2', 'Battery', right))
    for i, r in enumerate((('2', 'red', [(68, 'BAT +')]), ('4', 'black', [(68, 'GND')]), ('1, 3, 5', None, [(68, 'open')]))):
        o.append(row(x, 107 + 29 * i, right, *r))

    x, right = 958, 1186                     # speed, right of its cable
    o.append(heading(x, 66, 'P1', 'Speed', right))
    for i, (c, s) in enumerate((('red', '3.3 V, switched'), ('black', 'GND'), ('yellow', 'Channel A'), ('green', 'Channel B'), (None, 'open'))):
        o.append(row(x, 107 + 29 * i, right, str(i + 1), c, [(68, s)]))

    o += [BOLD.set(1240, 66, 'Same plug, different contacts', 21, ALERT), rule(1240, 79, 1546, 1.4, ALERT),
          *(TEXT.set(1240, 107 + 25 * i, s, 20) for i, s in enumerate(('In P1 the battery is reversed', 'and bypasses the fuse.', 'Label both cables.')))]

    x, right, y = 56, 346, 716               # sensor
    o += [heading(x, y, 'P4', 'Sensor on M8, soldered', right), TEXT.set(x + 68, y + 36, 'SPI', 17, SOFT), TEXT.set(x + 240, y + 36, 'DMS', 17, SOFT)]
    for i, (c, s, d) in enumerate((('brown', 'MOSI', '+Ud'), ('white', 'CS', '–Ud'), ('blue', 'SCK', 'open'), ('black', 'GND', '–Us'),
                                   ('grey', 'MISO', 'open'), ('pink', '3.3 V, switched', '+Us'))):
        o.append(row(x, y + 66 + 29 * i, right, str(i + 1), c, [(68, s), (240, d)]))
    mx, my = at['M8 left']
    o.append(leader([(204, y - 36), (204, my), (mx + 16, my)]))

    ux, uy = at['USB']
    o += [BOLD.set(1356, uy + 2, 'USB-C', 27), TEXT.set(1356, uy + 32, 'Bench supply,', 20), TEXT.set(1356, uy + 57, 'data and flashing', 20),
          leader([(1342, uy - 8), (ux, uy - 8)])]

    base, turn = 852, 806                    # parts on the board, below the case
    for key, tx, name, lines in (('ANT', 452, 'ANT', ('Slot for the antenna cable,', 'the antenna lies underneath')),
                                 ('P5', 760, 'P5', ('Service UART,', '3.3 V level')),
                                 ('U12', 948, 'U12', ('ADS1234, only fitted for', 'strain gauges (DMS)')),
                                 ('U3', 1226, 'U3', ('Converter from the', 'battery to 3.3 V'))):
        px, py = at[key]
        if abs(px - tx - 5) < 12:
            tx = px - 5                      # straight down
        o.append(leader([(tx + 5, base - 26), (tx + 5, turn), (px, turn), (px, py)]))
        o += [BOLD.set(tx, base, name, 27), *(TEXT.set(tx, base + 30 + 25 * i, s, 20) for i, s in enumerate(lines))]

    text = 'Render of the open enclosure from above with these labels: ' + ' '.join(words)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title description">\n'
           f'<title id="title">Carrier Rev A: connections in the open case</title>\n<desc id="description">{escape(text)}</desc>\n'
           '<defs>' + ''.join(f'<path id="{k}" d="{d}"/>' for k, d in Face.defs.items() if d) + '</defs>\n'
           f'<image width="{W}" height="{H}" href="data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode()}"/>\n' + '\n'.join(o) + '\n</svg>\n')
    OUT.write_text(svg, encoding='utf8', newline='\n')
    print(OUT.name, len(svg) // 1024, 'KiB, picture', len(buf.getvalue()) // 1024, 'KiB')


if __name__ == '__main__':
    main()
