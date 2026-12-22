"""Render the V1 boards and the assembly for the documentation (KiCad 10 kicad-cli).

KiCad 8 has no `pcb render`, so this script uses a KiCad 10 installation. The boards stay
in KiCad 8 format. Temporary copies next to the board keep relative model paths valid.
Only assembly models lose the DNP flag. The render mask is translucent.

Usage: python hardware/v1/tools/render.py [view ...]     (writes hardware/v1/renders/*.jpg)
"""
import csv
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V1 = Path(__file__).resolve().parents[1]
OUT = V1 / "renders"
CLI = Path(os.environ.get("KICAD10_CLI", r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"))
MODELS = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KiCad 8.0.9" / "share" / "kicad" / "3dmodels"
FRONT = ["--perspective", "--rotate", "-58,0,-38", "--zoom", "1.0"]
REAR = ["--perspective", "--rotate", "-58,0,142", "--zoom", "1.0"]
TOP = ["--zoom", "1.05"]
CASE = ["--perspective", "--rotate", "-46,0,142", "--zoom", "0.59"]
NO_HARNESS = ["Assembly_Harness", "Assembly_Enclosure"]
NO_CASE = ["Assembly_Enclosure"]
SIZE = (1600, 1000)

# name: (board, footprints or models to drop, size, camera arguments)
VIEWS = {
    "carrier-front": ("carrier", NO_HARNESS, SIZE, FRONT),
    "assembly-front": ("carrier", NO_CASE, SIZE, FRONT[:-1] + ["0.77"]),
    "carrier-rear": ("carrier", NO_HARNESS, SIZE, REAR),
    "assembly-rear": ("carrier", NO_CASE, SIZE, REAR[:-1] + ["0.77"]),
    "carrier-dms-top": ("carrier", NO_HARNESS, SIZE, TOP),
    "carrier-top": ("carrier", NO_HARNESS, SIZE, TOP),
    "assembly-top": ("carrier", NO_CASE, SIZE, ["--zoom", "0.87"]),
    "carrier-bottom": ("carrier", NO_HARNESS, SIZE, ["--side", "bottom", "--zoom", "1.05"]),
    "enclosure-open": ("carrier", ["case_lid", "case_gasket_screws"], SIZE, CASE),
    "enclosure-closed": ("carrier", [], SIZE, ["--perspective", "--rotate", "-58,0,-38", "--zoom", "0.66"]),
    "vibration": ("vibration", [], (1000, 1300), ["--perspective", "--rotate", "-35,0,-20", "--zoom", "0.9"]),
    "logo": ("vibration", [], (1500, 1000), ["--perspective", "--rotate", "-30,0,-15", "--zoom", "2.2", "--pan", "0,1.8,0"]),
}



MASK = "#0C0C0CB4"  # render-only mask colour: near black at about 70 % opacity


def strip(text, names):
    text = text.replace("exclude_from_bom dnp)", "exclude_from_bom)")
    text = re.sub(r'(\(type "(?:Top|Bottom) Solder Mask"\)\s*\(color )"Black"', r'\1"' + MASK + '"', text)
    # KiCad render can display DNP parts. Omit their models but preserve all copper.
    text = re.sub(r'\t\(footprint .*?\n\t\)\n',
                  lambda m: re.sub(r'\t\t\(model .*?\n\t\t\)\n', '', m[0], flags=re.S)
                  if '(attr smd dnp)' in m[0] else m[0], text, flags=re.S)
    text = re.sub(r'\(opacity [\d.]+\)', '', text)
    for n in names:
        if n.startswith("Assembly_"):
            text = re.sub(r'\t\(footprint "V1:' + n + r'".*?\n\t\)\n', "", text, flags=re.S)
        else:
            text = re.sub(r'\t\t\(model "[^"]*' + n + r'\.step".*?\n\t\t\)\n', "", text, flags=re.S)
    return text


def dms_population(text):
    """Use the BOM variant to swap fitted parts on the temporary board only."""
    with (V1 / 'carrier' / 'bom.csv').open(encoding='utf8') as file:
        rows = {r['Reference']: r['DMS assembly'] for r in csv.DictReader(file)}

    def populate(match):
        fp = match[0]
        if '(attr smd' not in fp:
            return fp
        ref = re.search(r'\(property "Reference" "([^"]+)"', fp)[1]
        attr = '(attr smd dnp)' if rows[ref] == 'DNP' else '(attr smd)'
        return re.sub(r'\(attr smd(?: dnp)?\)', attr, fp)

    return re.sub(r'\t\(footprint .*?\n\t\)\n', populate, text, flags=re.S)


def render(name):
    board, drop, (w, h), camera = VIEWS[name]
    src = V1 / board / f"{board}.kicad_pcb"
    pcb = src.with_name(f"_render_{name}.kicad_pcb")
    text = src.read_text("utf8")
    if name == "carrier-dms-top":
        text = dms_population(text)
    pcb.write_text(strip(text, drop), "utf8", newline="\n")
    try:
        cmd = [str(CLI), "pcb", "render", "-D", f"KICAD8_3DMODEL_DIR={MODELS}", "--use-board-stackup-colors",
               "--quality", "high", "--floor", "--background", "opaque", "-w", str(w), "-h", str(h),
               *camera, "-o", str(OUT / f"{name}.jpg"), str(pcb)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"{name}: {r.stderr or r.stdout}")
        print(name, "ok")
    finally:
        pcb.unlink()
        pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    names = sys.argv[1:] or list(VIEWS)
    if names == ["--assembly-step"]:
        src = V1 / "carrier" / "carrier.kicad_pcb"
        pcb = src.with_name("_assembly.kicad_pcb")
        pcb.write_text(strip(src.read_text("utf8"), VIEWS["enclosure-open"][1]), "utf8", newline="\n")
        try:
            subprocess.run([str(CLI), "pcb", "export", "step", "--force", "--no-dnp", "--subst-models",
                            "--user-origin", "100x80mm", "-D", f"KICAD8_3DMODEL_DIR={MODELS}",
                            "-o", str(V1 / "assembly.step"), str(pcb)], check=True)
        finally:
            pcb.unlink()
            pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)
    else:
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(render, names))
