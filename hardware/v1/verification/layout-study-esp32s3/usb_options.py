"""Sketches of five USB-C options at the end wall, with the XIAO PCB end against the inner wall face (owner request).

    python usb_options.py     # writes usb-A.svg ... usb-E.svg and usb-options.svg, prints the numbers

Standard library only; uses the geometry of layout_study.py. Each sketch: left the end wall seen from outside (y-z),
right a section through wall, receptacle and plug at y = 14.75 (x-z). To scale, mm.

Dimensions used (see layout-study.md, USB options):
- XIAO receptacle 8.94 x 3.26 mm, front 1.53 mm beyond the XIAO PCB end (Seeed STEP);
- Type-C plug shell 8.25 x 2.40 mm, 6.65 mm long in front of the overmold (Type-C plug envelope; shown in
  connector makers' mating drawings, e.g. GCT USB4720);
- overmold: Type-C specification maximum 12.35 x 6.50 mm; typical cables 10-12 x 5-6.5 mm;
- full mating needs the overmold face within about 0.3 mm of the receptacle front (study assumption, check with the
  chosen cable and receptacle drawings);
- IP67 panel-mount USB-C receptacles need a round cutout of about 16 mm plus a rear nut (RS PRO 2317890 listing).
"""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import layout_study as ls  # noqa: E402

os_ = ls.os_
COL = ls.COL
WI, WO = ls.INNER_WALL, ls.OUTER_WALL           # 54.79, 57.01
ZC = 4.45                                       # receptacle centre above the boss seat
GAP = ls.XIAO_GAP                               # 0.10: XIAO PCB end to the inner wall
PCB_END = WI - GAP
FRONT = PCB_END + 1.53                          # receptacle front: 56.22
SHELL = (8.25, 2.40, 6.65)                      # plug shell w, h, length in front of the overmold
OVERMOLD_MAX = (12.35, 6.50)
OVERMOLD_TYP = (11.0, 5.5)
RECEPT = (8.94, 3.26)
MATE_GAP = 0.30
FLOOR, LIP, LID, RIM = -4.0, 9.8, 13.3, 10.7
COLUMN_GAP = 17.66                              # between the USB-end columns at the inner face (model)

OPTIONS = {
    'A': dict(title='A  Shell-only cutout', cut=(9.5, 3.8), cut_min=(9.1, 3.4), overmold_in=False),
    'B': dict(title='B  Overmold cutout', cut=(13.0, 7.0), cut_min=(12.5, 6.7), overmold_in=True),
    'C': dict(title='C  Shell-only cutout with silicone dust cap', cut=(9.5, 3.8), cut_min=(9.1, 3.4), overmold_in=False),
    'D': dict(title='D  Sealed panel-mount USB-C (IP67) with a short cable', cut=None, overmold_in=True),
    'E': dict(title='E  No hole: USB only with the lid off', cut=None, overmold_in=False),
}


def mating(opt):
    """Overmold face position when pushed home and the shortfall against full mating (mm)."""
    recess = WO - FRONT
    if opt['overmold_in']:
        return dict(recess=recess, overmold_face=FRONT + MATE_GAP, shortfall=0.0)
    return dict(recess=recess, overmold_face=WO, shortfall=max(0.0, recess - MATE_GAP))


class Sketch:
    def __init__(self, key, k=14.0):
        self.key, self.k, self.o = key, k, []
        self.fx0 = 30 + 3 * k                          # face view origin (y = 4 at fx0 - ...)
        self.sx0 = self.fx0 + 26 * k                   # section view origin
        self.top = 74

    def F(self, y, z):                                 # face view: y 4..25.5 left to right, z up
        return self.fx0 + self.k * (y - 4.0), self.top + self.k * (16.5 - z)

    def S(self, x, z):                                 # section: x 40..76
        return self.sx0 + self.k * (x - 40.0), self.top + self.k * (16.5 - z)

    def rect(self, T, a0, a1, b0, b1, fill, stroke, op=1.0, dash='', sw=1.0, rx=0.0):
        p, q = T(a0, b1), T(a1, b0)
        da = ' stroke-dasharray="%s"' % dash if dash else ''
        self.o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" fill-opacity="%.2f" stroke="%s" stroke-width="%.1f"%s/>'
                      % (p[0], p[1], q[0] - p[0], q[1] - p[1], self.k * rx, fill, op, stroke, sw, da))

    def text(self, T, a, b, s, size=10, colr=None, anchor='middle', bold=False):
        p = T(a, b)
        self.o.append('<text x="%.1f" y="%.1f" font-size="%g" text-anchor="%s" fill="%s"%s>%s</text>'
                      % (p[0], p[1], size, anchor, colr or COL['text'], ' font-weight="700"' if bold else '', os_.esc(s)))

    def raw(self, s):
        self.o.append(s)

    def build(self):
        key, opt = self.key, OPTIONS[self.key]
        m = mating(opt)
        F, S = self.F, self.S
        self.raw('<text x="10" y="24" font-size="17" font-weight="700" fill="%s">%s</text>' % (COL['text'], os_.esc(opt['title'])))
        self.raw('<text x="10" y="44" font-size="11.5" fill="%s">%s</text>' % (COL['dim'], os_.esc(
            'XIAO PCB end %.2f mm from the inner wall (touches the columns in the model, fits in the physical test, section 12), receptacle front x %.2f, %.2f mm behind the outer face' % (GAP, FRONT, WO - FRONT))))
        self.raw('<text x="%.1f" y="62" font-size="11" fill="%s">end wall from outside (y-z)</text>' % (self.fx0, COL['dim']))
        self.raw('<text x="%.1f" y="62" font-size="11" fill="%s">section at y = 14.75 (x-z)</text>' % (self.sx0, COL['dim']))
        # ---------- face view: wall between the columns, floor, lid
        self.rect(F, 4.0, 25.5, -6.2, RIM, COL['case'], COL['case_line'])
        self.rect(F, 4.0, 25.5, RIM, 15.8, '#c9c9c9', COL['case_line'], 0.8)               # lid flange zone
        for y in (14.75 - COLUMN_GAP / 2, 14.75 + COLUMN_GAP / 2):
            p, q = F(y, FLOOR), F(y, LIP)
            self.raw('<path d="M%.1f,%.1f V%.1f" stroke="%s" stroke-dasharray="3 2"/>' % (p[0], p[1], q[1], COL['dim']))
        p, q = F(4.0, FLOOR), F(25.5, FLOOR)
        self.raw('<path d="M%.1f,%.1f H%.1f M%.1f,%.1f H%.1f" stroke="%s" stroke-dasharray="3 2"/>' % (p[0], p[1], q[0], p[0], F(0, LIP)[1], q[0], COL['dim']))
        self.text(F, 25.4, FLOOR + 0.25, 'floor inside', 8.5, COL['dim'], 'end')
        self.text(F, 25.4, LIP + 0.25, 'lid lip inside', 8.5, COL['dim'], 'end')
        self.text(F, 14.75, -5.6, 'columns 17.66 apart inside (dashed)', 8.5, COL['dim'])
        # ---------- section: floor, wall, lid, board, XIAO
        self.rect(S, 40, WI, -6.2, FLOOR, COL['case'], COL['case_line'])
        self.rect(S, 40, WI, LID, 15.8, COL['case'], COL['case_line'])
        lid_on = key != 'E'
        if not lid_on:
            self.rect(S, 40, WO, LID, 15.8, 'none', COL['dim'], 0, '4 3')
            self.text(S, 47, 14.2, 'lid removed', 10, COL['dim'])
        self.rect(S, 40, 52.6, 0, 1.6, COL['board'], COL['board_line'])
        self.rect(S, 52.6, 54.5, 0, 1.6, 'none', COL['added'], 0, '3 2')
        pcb_end = PCB_END if key != 'E' else WI - 0.3 - 1.53
        self.rect(S, 40, pcb_end, 1.6, 2.85, COL['module'], COL['module_line'])
        self.text(S, 46, 2.0, 'XIAO PCB', 9, COL['module_line'])
        rfront = FRONT if key != 'E' else min(FRONT, WI - 0.3)
        rfront = rfront if key != 'D' else FRONT
        cut = opt.get('cut')
        if cut:
            w, h = cut
            self.rect(S, WI, WO, -6.2, ZC - h / 2, COL['case'], COL['case_line'])
            self.rect(S, WI, WO, ZC + h / 2, RIM, COL['case'], COL['case_line'])
            if lid_on:
                self.rect(S, WO - 2.2, WO, RIM, 15.8, COL['case'], COL['case_line'], 0.7)
            for (cw, ch), dash, colr in ((cut, '', COL['board_line']), (opt['cut_min'], '4 2', COL['text'])):
                self.rect(F, 14.75 - cw / 2, 14.75 + cw / 2, ZC - ch / 2, ZC + ch / 2, 'white', colr, 0.95 if not dash else 0, dash, 1.3, min(ch / 2, 1.0))
        elif key in ('D', 'E'):
            self.rect(S, WI, WO, -6.2, RIM, COL['case'], COL['case_line'])
        # receptacle and plug
        if key in ('A', 'B', 'C'):
            self.rect(S, FRONT - 7.3, FRONT, ZC - RECEPT[1] / 2, ZC + RECEPT[1] / 2, COL['usb'], COL['part'])
            self.text(S, FRONT - 4.3, ZC - 0.3, 'receptacle', 9)
            self.rect(F, 14.75 - RECEPT[0] / 2, 14.75 + RECEPT[0] / 2, ZC - RECEPT[1] / 2, ZC + RECEPT[1] / 2, '#e8e8e8', '#455a64', 0.8, '', 0.8, RECEPT[1] / 2)
        if key in ('A', 'B'):
            of = m['overmold_face']
            tip = of - SHELL[2]
            self.rect(S, tip, of, ZC - SHELL[1] / 2, ZC + SHELL[1] / 2, '#cfd8dc', '#455a64', 0.75)
            ow, oh = OVERMOLD_MAX
            self.rect(S, of, of + 12, ZC - oh / 2, ZC + oh / 2, '#90a4ae', '#455a64', 0.9)
            self.text(S, of + 6, ZC - 0.3, 'overmold', 9.5, 'white')
            self.rect(F, 14.75 - ow / 2, 14.75 + ow / 2, ZC - oh / 2, ZC + oh / 2, 'none', '#455a64', 0, '2 2', 0.9, 1.2)
            self.rect(F, 14.75 - OVERMOLD_TYP[0] / 2, 14.75 + OVERMOLD_TYP[0] / 2, ZC - OVERMOLD_TYP[1] / 2, ZC + OVERMOLD_TYP[1] / 2, 'none', '#78909c', 0, '1 2', 0.9, 1.2)
            self.rect(F, 14.75 - SHELL[0] / 2, 14.75 + SHELL[0] / 2, ZC - SHELL[1] / 2, ZC + SHELL[1] / 2, '#cfd8dc', '#455a64', 0.7, '', 0.8, SHELL[1] / 2)
            colr = COL['board_line'] if m['shortfall'] == 0 else COL['warn']
            msg = ('fully mated: overmold %.2f mm inside the cut' % (WO - of)) if m['shortfall'] == 0 else \
                  ('overmold stops at the outer face: plug %.2f mm short of full mating' % m['shortfall'])
            self.text(S, 58, 11.6, msg, 10.5, colr, bold=True)
        if key == 'C':
            # silicone cap: stem in the receptacle, flange on the outer face, tether
            self.rect(S, FRONT - 5.0, WO, ZC - 1.1, ZC + 1.1, '#f6c445', '#9a7b12', 0.85)
            self.rect(S, WO, WO + 1.5, ZC - 3.2, ZC + 3.2, '#f6c445', '#9a7b12', 0.9, '', 1.0, 0.4)
            p = S(WO + 1.5, ZC - 3.2)
            q = S(WO + 1.0, ZC - 8.5)
            self.raw('<path d="M%.1f,%.1f Q%.1f,%.1f %.1f,%.1f" stroke="#9a7b12" stroke-width="2" fill="none"/>' % (p[0], p[1], p[0] + 30, (p[1] + q[1]) / 2, q[0], q[1]))
            self.rect(F, 14.75 - 6.0, 14.75 + 6.0, ZC - 3.2, ZC + 3.2, '#f6c445', '#9a7b12', 0.45, '', 1.0, 1.5)
            self.text(S, 63, 9.0, 'silicone cap: stem in the receptacle, 12 x 6.4 flange, tether', 10, '#9a7b12', bold=True)
            self.text(S, 63, 7.8, 'mating with a cable as in A', 10, COL['warn'])
        if key == 'D':
            d_hole, d_nut, depth = 16.0, 20.0, 15.0
            zc = (FLOOR + LIP) / 2
            for d, colr, dash in ((d_nut, COL['warn'], '4 2'), (d_hole, COL['text'], '')):
                cx, cy = F(14.75, zc)
                self.raw('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" fill-opacity="0.35" stroke="%s" stroke-width="1.3" stroke-dasharray="%s"/>'
                         % (cx, cy, self.k * d / 2, 'white' if not dash else 'none', colr, dash))
            self.text(F, 14.75, zc + 8.7, 'Ø16 cutout, nut about Ø20', 9.5, COL['warn'], bold=True)
            self.rect(S, WI - depth, WI, zc - 6.5, zc + 6.5, '#ffe0e0', COL['warn'], 0.8)
            self.rect(S, WO, WO + 3.0, zc - 9.0, zc + 9.0, '#ffe0e0', COL['warn'], 0.8)
            self.text(S, WI - depth / 2, zc, 'panel connector body', 9.5, COL['warn'])
            self.text(S, 58, 13.0 if False else 11.8, 'needs Ø16 + nut: wall offers %.1f mm (floor to lid lip) x %.2f mm' % (LIP - FLOOR, COLUMN_GAP), 10, COL['warn'], bold=True)
            self.text(S, 58, 10.6, 'body overlaps the XIAO: the XIAO must move about %.0f mm away' % (depth + 1.53 + 1), 10, COL['warn'])
        if key == 'E':
            self.rect(S, WI - 0.3 - 7.3, WI - 0.3, ZC - RECEPT[1] / 2, ZC + RECEPT[1] / 2, COL['usb'], COL['part'])
            self.text(S, WI - 4.0, ZC - 0.3, 'receptacle', 9)
            self.rect(S, WI - 0.3, WI + 9.0, ZC - SHELL[1] / 2, ZC + SHELL[1] / 2, 'none', COL['warn'], 0, '3 2')
            self.text(S, 58.5, 8.0, 'a plug cannot enter: wall in front', 10, COL['warn'], bold=True)
            # pogo pads from above
            p = S(44.0, 1.6)
            self.raw('<path d="M%.1f,%.1f V%.1f" stroke="%s" stroke-width="2.4" marker-end="url(#arr)"/>' % (p[0], S(0, 15.5)[1], p[1] - 4, COL['board_line']))
            self.text(S, 46.0, 16.0, 'pogo adapter on 4 carrier pads beside the XIAO (VBUS, D-, D+, GND)', 10, COL['board_line'], bold=True)
            self.text(S, 47.0, 6.6, 'XIAO PCB end %.2f mm from the wall' % (WI - pcb_end), 9.5, COL['module_line'])
            self.text(F, 14.75, 4.5, 'no opening', 12, COL['dim'], bold=True)
        # labels
        for z, lab in ((0, 'boss seat 0'), (1.6, 'carrier 1.6'), (ZC, 'USB centre %.2f' % ZC), (FLOOR, 'floor -4.0'), (LID, 'lid 13.3')):
            self.text(S, 40, z - 0.15, lab + ' ', 8.5, COL['dim'], 'end')
        p1, p2 = S(WI, -5.0), S(WO, -5.0)
        self.raw('<path d="M%.1f,%.1f H%.1f" stroke="%s"/>' % (p1[0], p1[1], p2[0], COL['text']))
        self.text(S, (WI + WO) / 2, -5.5, 'wall 2.22', 8.5)
        H = self.top + self.k * 23 + 16
        W = self.S(76, 0)[0] + 10
        defs = '<defs><marker id="arr" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="%s"/></marker></defs>' % COL['board_line']
        return defs + '\n'.join(self.o), W, H


SUMMARY = {
    'A': 'Cut 9.5 x 3.8 (min 9.1 x 3.4); overmold stays outside; plug %.2f mm short: does not mate fully with standard cables',
    'B': 'Cut 13.0 x 7.0 (min 12.5 x 6.7); overmold enters %.2f mm; mates with any cable',
    'C': 'A plus silicone cap; same mating limit as A; dust and splash only',
    'D': 'IP67 panel-mount: Ø16 + nut does not fit the 13.8 mm wall height; body needs ~15 mm inside',
    'E': 'No opening; receptacle must stay inside the wall; program by pogo pads or by lifting the carrier',
}


def summary_args(key, m):
    return (m['shortfall'],) if key == 'A' else (WO - m['overmold_face'],) if key == 'B' else ()


def main():
    panels = []
    for key in OPTIONS:
        body, w, h = Sketch(key).build()
        m = mating(OPTIONS[key])
        (HERE / ('usb-%s.svg' % key)).write_text(os_.svg_doc(body, w, h, OPTIONS[key]['title'], SUMMARY[key] % summary_args(key, m) + '. End wall from outside and section, computed from the case model.'), encoding='utf8', newline='\n')
        panels.append((key, body, w, h))
        print(key, OPTIONS[key]['title'], {k: round(v, 2) for k, v in m.items()})
    # overview: 2 columns, scaled 0.55
    s = 0.55
    cw = max(p[2] for p in panels) * s
    ch = max(p[3] for p in panels) * s
    out = ['<text x="10" y="24" font-size="18" font-weight="700" fill="%s">USB-C options at the end wall (XIAO PCB end %.1f mm from the inner wall)</text>' % (COL['text'], GAP)]
    for i, (key, body, w, h) in enumerate(panels):
        x, y = 10 + (i % 2) * (cw + 20), 40 + (i // 2) * (ch + 10)
        out.append('<g transform="translate(%.1f,%.1f) scale(%g)">%s</g>' % (x, y, s, body.replace('id="arr"', 'id="arr%s"' % key).replace('url(#arr)', 'url(#arr%s)' % key)))
    i = len(panels)
    x, y = 10 + (i % 2) * (cw + 20), 40 + (i // 2) * (ch + 10)
    for j, key in enumerate(OPTIONS):
        m = mating(OPTIONS[key])
        t = SUMMARY[key] % summary_args(key, m)
        out.append('<text x="%.1f" y="%.1f" font-size="10" fill="%s"><tspan font-weight="700">%s</tspan>  %s</text>' % (x, y + 30 + 22 * j, COL['text'], key, os_.esc(t)))
    (HERE / 'usb-options.svg').write_text(os_.svg_doc('\n'.join(out), 20 + 2 * cw + 20, 40 + 3 * (ch + 10), 'Five USB-C options at the end wall',
        'Outside view and section for A shell-only cut, B overmold cut, C cut with dust cap, D sealed panel connector and E no hole. Option A with the cap of C was chosen after a physical test.'), encoding='utf8', newline='\n')
    print('wrote usb-A..E.svg and usb-options.svg')


if __name__ == '__main__':
    main()
