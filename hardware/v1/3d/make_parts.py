"""Write the mechanical 3D parts of the V1 assembly view (run with FreeCAD's freecadcmd).

- enclosure/case_*.step: the GSV-32L4 enclosure, cut out of the company assembly model and
  moved so that its origin is the carrier's top-left corner (board origin) with z = 0 at the
  boss seat, the carrier underside. Needs the Z: drive; the results are committed.
- df40_*.step: the Hirose DF40 pair at J1, from hirose/ or as placeholder blocks.
- spacer_m25_hex5.step: a 1 mm tall hex spacer (5 mm across flats, M2.5 hole). The
  footprint scales it in z to the stack height.

Usage: freecadcmd hardware/v1/3d/make_parts.py
"""
import math
import re
from pathlib import Path
import FreeCAD as App
import Part

HERE = Path(__file__).resolve().parent


def colour_step(path, rgb):
    """Give every solid of a STEP file one surface colour (FreeCAD's exportStep writes none)."""
    text = path.read_text()
    ids = [int(i) for i in re.findall(r"^#(\d+)\s*=", text, flags=re.M)]
    ctx = re.search(r"ADVANCED_BREP_SHAPE_REPRESENTATION\('',\([^)]*\),(#\d+)\)", text).group(1)
    solids = re.findall(r"^(#\d+)\s*=\s*MANIFOLD_SOLID_BREP", text, flags=re.M)
    n = max(ids)
    def new():
        nonlocal n
        n += 1
        return f"#{n}"
    lines, styled = [], []
    c = new(); lines.append(f"{c} = COLOUR_RGB('',{rgb[0]},{rgb[1]},{rgb[2]});")
    fc = new(); lines.append(f"{fc} = FILL_AREA_STYLE_COLOUR('',{c});")
    fa = new(); lines.append(f"{fa} = FILL_AREA_STYLE('',({fc}));")
    sf = new(); lines.append(f"{sf} = SURFACE_STYLE_FILL_AREA({fa});")
    ss = new(); lines.append(f"{ss} = SURFACE_SIDE_STYLE('',({sf}));")
    su = new(); lines.append(f"{su} = SURFACE_STYLE_USAGE(.BOTH.,{ss});")
    ps = new(); lines.append(f"{ps} = PRESENTATION_STYLE_ASSIGNMENT(({su}));")
    for s in solids:
        si = new(); lines.append(f"{si} = STYLED_ITEM('color',({ps}),{s});"); styled.append(si)
    lines.append(f"{new()} = MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',({','.join(styled)}),{ctx});")
    head, tail = text.rsplit("ENDSEC;\nEND-ISO-10303-21;", 1)
    path.write_text(head + "\n".join(lines) + "\nENDSEC;\nEND-ISO-10303-21;" + tail)

SOURCE = Path(r"Z:/Elektronik/Entwicklungs-Projekte/GSV-32L4/Project Outputs/GSV-32L4_SG_Gesamtkonstruktion_Bohrungen_R01.step")
# Carrier top-left corner in the enclosure frame (same alignment as hardware/v1/fit.md).
X0, Y0 = 189.5856, 141.9458
# Solid indices in the source: 773 bottom, 774 lid with the mounting ears, 775 gasket,
# 776-779 lid screws. 780 and later are the old glands and electronics.
PARTS = {"case_bottom": (773, 774), "case_lid": (774, 775), "case_gasket_screws": (775, 780)}

if SOURCE.exists():
    solids = Part.read(str(SOURCE)).Solids
    for name, (a, b) in PARTS.items():
        c = Part.makeCompound([s.copy() for s in solids[a:b]])
        c.translate(App.Vector(-X0, -Y0, 0))
        c.exportStep(str(HERE / "enclosure" / f"{name}.step"))
        print(name, "written")
else:
    print("enclosure source not found, kept the committed files")

# USB-C access in the end wall in front of the XIAO receptacle: a close-fitting shell cut. The XIAO
# sits against the inner wall (layout study, section 12), so its receptacle enters the wall by 1.43 mm
# and the cut only has to pass the receptacle shell: 8.94 x 3.21 mm with R1.25 corners, centred at
# y = -14.743, z = 4.455 (Seeed STEP on the carrier). The cut leaves 0.13 mm at the sides and 0.145 mm
# above and below. The plug latches through it (physical test with a 9 x 3.4 mm cut, same section).
# The enclosure must be exported from SOURCE before a smaller cut: material is only removed here.
USB_W, USB_H, USB_R, USB_Y, USB_Z = 9.2, 3.5, 1.38, -14.743, 4.455
bottom_path = HERE / "enclosure" / "case_bottom.step"
cutter = Part.makeBox(6.0, USB_W, USB_H, App.Vector(53.0, USB_Y - USB_W / 2, USB_Z - USB_H / 2))
cutter = cutter.makeFillet(USB_R, [e for e in cutter.Edges if e.BoundBox.XLength > 5.9])
bottom = Part.read(str(bottom_path))
before = bottom.Volume
bottom = Part.makeCompound([s.cut(cutter) for s in bottom.Solids])
bottom.exportStep(str(bottom_path))
print("case_bottom USB-C opening %.1f x %.1f mm, removed %.1f mm3" % (USB_W, USB_H, before - bottom.Volume))

r = 2.5 / math.cos(math.pi / 6)
hexagon = Part.makePolygon([App.Vector(r * math.cos(i * math.pi / 3), r * math.sin(i * math.pi / 3), 0) for i in range(7)])
spacer = Part.Face(hexagon).extrude(App.Vector(0, 0, 1)).cut(Part.makeCylinder(1.35, 1))
spacer.exportStep(str(HERE / "spacer_m25_hex5.step"))
# Hirose DF40 pair at J1. With the Hirose STEP models in hirose/ (downloaded from the product
# pages; Hirose allows internal use only, see hirose/Read me.pdf) they are turned into the
# footprint frame: length along x, mounting face at z = 0, centred. Without them the script
# writes blocks with the catalogue body sizes (p. 8 and 14).
import FreeCAD as App
DF40 = {"df40_rcpt_12": ("DF40B-12DS.stp", (5.0, 3.38, 1.45)), "df40_plug_12": ("DF40C-12DP.stp", (3.92, 2.97, 1.14))}
for name, (src, (w, d, h)) in DF40.items():
    path = HERE / "hirose" / src
    if path.exists():
        shape = Part.read(str(path))
        # Hirose models stand on y with their length along z: map (x, y, z) to (y, z, x).
        m = App.Matrix(0, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 0)
        shape = shape.transformGeometry(m)
        b = shape.BoundBox
        shape.translate(App.Vector(-(b.XMin + b.XMax) / 2, -(b.YMin + b.YMax) / 2, -b.ZMin))
        b = shape.BoundBox
        print(name, "from Hirose model, %.2f x %.2f x %.2f mm" % (b.XLength, b.YLength, b.ZLength))
    else:
        shape = Part.makeBox(w, d, h, App.Vector(-w / 2, -d / 2, 0))
        print(name, "placeholder block")
    out = HERE / f"{name}.step"
    shape.exportStep(str(out))
    colour_step(out, (0.08, 0.08, 0.08))  # DF40 housings are black; KiCad would show grey
print("spacer written")
