"""Photorealistic renders of the V1 boards with Blender Cycles (CPU).

KiCad 10 exports the boards as GLB files with copper, pads, solder mask and silkscreen;
blender_scene.py imports them, replaces KiCad's colours with physical materials (black
solder mask, ENIG gold, tin, silkscreen), lights the scene with one of Blender's bundled
studio HDRIs and area lights, and renders each view with depth of field and denoising.

The carrier, the daughterboard and the accessories (wiring, enclosure) are exported as
separate GLB files, so every view can show or hide them. Temporary board copies are
written next to carrier.kicad_pcb so that ${KIPRJMOD} paths still resolve.

Usage: python hardware/v1/tools/render_blender.py [view ...]   (writes hardware/v1/renders/photo-*.jpg)
Environment: RENDER_OUT (other target folder), RENDER_PERCENT (size), RENDER_EXPORT=0 reuses the last GLB files, FREECADCMD, BLENDER (path to blender.exe), KICAD10_CLI, RENDER_SAMPLES (default 128).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

V1 = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(V1 / "3d"), str(V1 / "tools")]
from assign_models import ACCESSORIES, OUTSIDE, assembly_footprint
from render import dms_population

OUT = Path(os.environ.get("RENDER_OUT", V1 / "renders"))
CLI = Path(os.environ.get("KICAD10_CLI", r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"))
BLENDER = Path(os.environ.get("BLENDER", r"C:\Users\PaulBrand\Tools\blender-5.3.1-windows-x64\blender.exe"))
MODELS = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "KiCad 8.0.9" / "share" / "kicad" / "3dmodels"
LAYERS = ["--include-tracks", "--include-pads", "--include-zones", "--include-silkscreen", "--include-soldermask"]
FREECAD = Path(os.environ.get("FREECADCMD", Path(os.environ["LOCALAPPDATA"]) / "Programs" / "FreeCAD 26.3" / "bin" / "freecadcmd.exe"))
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
        # kicad-cli writes fixed temporary names beside its output: one directory per parallel export.
        with tempfile.TemporaryDirectory() as folder:
            glb = Path(folder) / out.name
            cmd = [str(CLI), "pcb", "export", "glb", "--force", "--subst-models", "--user-origin", "100x80mm",
                   "-D", f"KICAD8_3DMODEL_DIR={MODELS}", *extra, "-o", str(glb), str(pcb)]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode or not glb.exists():
                raise RuntimeError(f"{out.name}: {r.stderr or r.stdout}")
            shutil.move(glb, out)
        print("exported", out.name)
    finally:
        if pcb != src:
            pcb.unlink()
            pcb.with_suffix(".kicad_prl").unlink(missing_ok=True)


def meshes():
    """Finely meshed turned parts straight from FreeCAD: KiCad's GLB shows facets on round metal parts."""
    for old in GLB.glob("*.obj"):
        old.unlink()
    env = {**os.environ, "PCB_V1_MESH": str(GLB)}
    r = subprocess.run([str(FREECAD), str(V1 / "3d" / "make_accessories.py")], capture_output=True, text=True, env=env)
    if "meshes complete" not in r.stdout:
        raise RuntimeError(r.stdout[-2000:] + r.stderr[-2000:])
    print("exported fine accessory meshes")


def bare(text):
    return footprint_re("Assembly_Enclosure").sub("", footprint_re("Assembly_Harness").sub("", text))


def accessories(text):
    """Fit the assembly footprints and add the parts outside the enclosure: mated M8 plug (A3), USB cap (A4)."""
    text = text.replace("exclude_from_bom dnp)", "exclude_from_bom)").rstrip()
    extra = [assembly_footprint(f"Assembly_{name}", ref, name, "board_only exclude_from_pos_files exclude_from_bom",
                                [(ACCESSORIES + name + ".step", None, (0, 0, -1.6), (1, 1, 1))], "100 80")
             for ref, name in zip(("A3", "A4"), OUTSIDE)]
    return text[:-1] + "\n".join(extra) + "\n)\n"


def main():
    GLB.mkdir(exist_ok=True)
    carrier = V1 / "carrier" / "carrier.kicad_pcb"
    jobs = [(carrier, GLB / "carrier.glb", ["--no-dnp", *LAYERS], bare),
            (carrier, GLB / "dms.glb", ["--no-dnp", *LAYERS], lambda t: dms_population(bare(t))),
            (V1 / "vibration" / "vibration.kicad_pcb", GLB / "vibration.glb", ["--no-dnp", *LAYERS]),
            (carrier, GLB / "accessories.glb", ["--no-board-body", "--component-filter", "A1,A2,A3,A4"], accessories)]
    if os.environ.get("RENDER_EXPORT", "1") != "0":
        with ThreadPoolExecutor(4) as pool:
            fine = pool.submit(meshes)
            list(pool.map(lambda job: export(*job), jobs))
            fine.result()
    OUT.mkdir(exist_ok=True)
    samples = os.environ.get("RENDER_SAMPLES", "128")
    cmd = [str(BLENDER), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(Path(__file__).with_name("blender_scene.py")), "--",
           str(GLB), str(OUT), samples, *sys.argv[1:]]
    r = subprocess.run(cmd)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
