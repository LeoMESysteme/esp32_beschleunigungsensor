"""Render the V1 boards and the assembly for the documentation (KiCad 10 kicad-cli).

KiCad 8 has no `pcb render`, so this script uses a KiCad 10 installation. The boards stay
in KiCad 8 format. Views without the daughterboard or the enclosure render a temporary
copy of carrier.kicad_pcb in the same folder, so ${KIPRJMOD} paths still resolve. In that
copy the daughterboard model is a KiCad 10 STEP export with mask, silkscreen and copper, and
the enclosure loses its DNP flag (renders leave DNP models out). Every view renders such a copy, in
which the black solder mask is a little more translucent than KiCad's predefined "Black", so that the
tracks under it show as on a real board. The board files keep "Black".

Usage: python hardware/v1/tools/render.py [view ...]     (writes hardware/v1/renders/*.jpg)
"""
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
FRONT = ["--perspective", "--rotate", "-58,0,-38", "--zoom", "1.15"]
REAR = ["--perspective", "--rotate", "-58,0,142", "--zoom", "1.15"]
TOP = ["--zoom", "1.05"]
CASE = ["--perspective", "--rotate", "-58,0,-38", "--zoom", "0.85"]
NO_SENSOR = ["Assembly_Sensor", "Assembly_Enclosure"]
NO_CASE = ["Assembly_Enclosure"]
SIZE = (1600, 1000)

# name: (board, footprints or models to drop, size, camera arguments)
VIEWS = {
    "carrier-front": ("carrier", NO_SENSOR, SIZE, FRONT),
    "assembly-front": ("carrier", NO_CASE, SIZE, FRONT),
    "carrier-rear": ("carrier", NO_SENSOR, SIZE, REAR),
    "assembly-rear": ("carrier", NO_CASE, SIZE, REAR),
    "carrier-top": ("carrier", NO_SENSOR, SIZE, TOP),
    "assembly-top": ("carrier", NO_CASE, SIZE, TOP),
    "carrier-bottom": ("carrier", NO_SENSOR, SIZE, ["--side", "bottom", "--zoom", "1.05"]),
    "enclosure-open": ("carrier", ["case_lid"], SIZE, CASE),
    "enclosure-closed": ("carrier", [], SIZE, CASE),
    "vibration": ("vibration", [], (1000, 1300), ["--perspective", "--rotate", "-35,0,-20", "--zoom", "0.9"]),
    "logo": ("vibration", [], (1500, 1000), ["--perspective", "--rotate", "-30,0,-15", "--zoom", "2.2", "--pan", "0,1.8,0"]),
}


STACK = V1 / "carrier" / "_render_vibration.step"
MASK = "#0C0C0CB4"  # render-only mask colour: near black at about 70 % opacity


def strip(text, names):
    text = text.replace("${KIPRJMOD}/../vibration/vibration.step", "${KIPRJMOD}/" + STACK.name)
    text = text.replace("exclude_from_bom dnp)", "exclude_from_bom)")
    text = re.sub(r'(\(type "(?:Top|Bottom) Solder Mask"\)\s*\(color )"Black"', r'\1"' + MASK + '"', text)
    for n in names:
        if n.startswith("Assembly_"):
            text = re.sub(r'\t\(footprint "V1:' + n + r'".*?\n\t\)\n', "", text, flags=re.S)
        else:
            text = re.sub(r'\t\t\(model "[^"]*' + n + r'\.step".*?\n\t\t\)\n', "", text, flags=re.S)
    return text


def render(name):
    board, drop, (w, h), camera = VIEWS[name]
    src = V1 / board / f"{board}.kicad_pcb"
    pcb = src.with_name(f"_render_{name}.kicad_pcb")
    pcb.write_text(strip(src.read_text("utf8"), drop), "utf8", newline="\n")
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
    cmd = [str(CLI), "pcb", "export", "step", "--force", "--no-dnp", "--subst-models", "--user-origin", "100x80mm",
           "--include-tracks", "--include-pads", "--include-zones", "--include-silkscreen", "--include-soldermask",
           "-D", f"KICAD8_3DMODEL_DIR={MODELS}", "-o", str(STACK), str(V1 / "vibration" / "vibration.kicad_pcb")]
    if subprocess.run(cmd, capture_output=True).returncode:
        sys.exit("daughterboard STEP export failed")
    # kicad-cli writes the solder mask in its default olive colour, not the stackup colour:
    # repaint it to the black mask of the boards.
    step = STACK.read_text("latin-1")
    olive = "COLOUR_RGB('',0.685380707801,0.704833110346,0.578582128266)"
    if olive in step:
        STACK.write_text(step.replace(olive, "COLOUR_RGB('',0.06,0.06,0.06)"), "latin-1", newline="")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(render, names))
    STACK.unlink()
