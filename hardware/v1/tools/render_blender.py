"""Photorealistic renders of the V1 boards with Blender Cycles (CPU).

KiCad 10 exports the boards as GLB files with copper, pads, solder mask and silkscreen;
blender_scene.py imports them, replaces KiCad's colours with physical materials (black
solder mask, ENIG gold, tin, silkscreen), lights the scene with one of Blender's bundled
studio HDRIs and area lights, and renders each view with depth of field and denoising.

The carrier, the daughterboard and the accessories (spacers, enclosure) are exported as
separate GLB files, so every view can show or hide them. Temporary board copies are
written next to carrier.kicad_pcb so that ${KIPRJMOD} paths still resolve.

Usage: python hardware/v1/tools/render_blender.py [view ...]   (writes hardware/v1/renders/photo-*.jpg)
Environment: BLENDER (path to blender.exe), KICAD10_CLI, RENDER_SAMPLES (default 128).
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

V1 = Path(__file__).resolve().parents[1]
OUT = V1 / "renders"
CLI = Path(os.environ.get("KICAD10_CLI", r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"))
BLENDER = Path(os.environ.get("BLENDER", r"C:\Users\PaulBrand\Tools\blender-5.3.1-windows-x64\blender.exe"))
MODELS = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KiCad 8.0.9" / "share" / "kicad" / "3dmodels"
LAYERS = ["--include-tracks", "--include-pads", "--include-zones", "--include-silkscreen", "--include-soldermask"]
GLB = Path(tempfile.gettempdir()) / "pcb-v1-glb"


def footprint_re(name):
    return re.compile(r'\t\(footprint "V1:' + name + r'".*?\n\t\)\n', re.S)


def export(src, out, extra, edit=None):
    """Export one GLB, optionally from an edited temporary copy of the board."""
    pcb = src
    if edit:
        pcb = src.with_name("_glb_" + out.stem + ".kicad_pcb")
        pcb.write_text(edit(src.read_text("utf8")), "utf8", newline="\n")
    try:
        cmd = [str(CLI), "pcb", "export", "glb", "--force", "--subst-models", "--user-origin", "100x80mm",
               "-D", f"KICAD8_3DMODEL_DIR={MODELS}", *extra, "-o", str(out), str(pcb)]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode or not out.exists():
            sys.exit(f"{out.name}: {r.stderr or r.stdout}")
        print("exported", out.name)
    finally:
        if pcb != src:
            pcb.unlink()
            pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)


def accessories(text):
    # Keep the spacers of A1 and the enclosure of A2; the daughterboard comes from its own GLB.
    text = re.sub(r'\t\t\(model "[^"]*vibration/vibration\.step".*?\n\t\t\)\n', "", text, flags=re.S)
    return text.replace("exclude_from_bom dnp)", "exclude_from_bom)")


def main():
    GLB.mkdir(exist_ok=True)
    carrier = V1 / "carrier" / "carrier.kicad_pcb"
    export(carrier, GLB / "carrier.glb", ["--no-dnp", *LAYERS],
           lambda t: footprint_re("Assembly_Enclosure").sub("", footprint_re("Assembly_Sensor").sub("", t)))
    export(V1 / "vibration" / "vibration.kicad_pcb", GLB / "vibration.glb", ["--no-dnp", *LAYERS])
    export(carrier, GLB / "accessories.glb", ["--no-board-body", "--component-filter", "A1,A2"], accessories)
    OUT.mkdir(exist_ok=True)
    samples = os.environ.get("RENDER_SAMPLES", "128")
    cmd = [str(BLENDER), "-b", "--factory-startup", "-P", str(Path(__file__).with_name("blender_scene.py")), "--",
           str(GLB), str(OUT), samples, *sys.argv[1:]]
    r = subprocess.run(cmd)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
