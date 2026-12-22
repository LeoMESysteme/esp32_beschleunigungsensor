"""Pictures of the website from the Blender scene of the hardware docs: transparent background with a shadow for the light and
the dark theme, large enough for close views, and the exact outline of every part.

    python site/render.py [view ...]         all views: about two hours without a graphics card, `--shapes` alone one minute

Writes site/renders/<view>.avif and site/renders/shapes.json. Needs what hardware/v1/tools/render_blender.py needs, and its GLB
export in %TEMP%/pcb-v1-glb (run that script first after a change of the board). The export is copied, not changed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLENDER = Path(os.environ.get("BLENDER", Path.home() / "Tools/blender-5.3.1-windows-x64/blender.exe"))
KICAD = Path(os.environ.get("KICAD_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe"))
BOARDS = ("overview", "carrier-top", "carrier-dms-top", "carrier-bottom", "layout-top", "layout-bottom")       # with outlines
WIDTHS = {"overview": 4400, **{name: 5600 for name in BOARDS[1:]},
          **{name: 3000 for name in ("m8-socket", "p4-detail", "enclosure-usb", "enclosure-floor", "enclosure-top", "enclosure-closed")},
          **{name: 2400 for name in ("enclosure-open", "assembly-front", "assembly-rear", "assembly-top", "carrier-front", "enclosure-usb-cap", "logo")}}
PACK = """
import sys
import numpy as np
from PIL import Image
im = Image.open(sys.argv[1])
if im.width == 5600:                    # the shadow runs out before the edge of the rendered part (BORDER in render_scene.py)
    a = np.asarray(im).copy()
    x, y = (np.arange(n) / n for n in (im.width, im.height))
    ramp = lambda v, out, full: np.clip((v - out) / (full - out), 0, 1) ** 2 * (3 - 2 * np.clip((v - out) / (full - out), 0, 1))
    a[..., 3] = a[..., 3] * np.minimum(ramp(x, .102, .165), ramp(x, .918, .85)) * np.minimum(ramp(y, .082, .175), ramp(y, .918, .83))[:, None]
    im = Image.fromarray(a, "RGBA")
else:                                   # the same for the shadow of the other views; parts that leave the picture stay whole
    a = np.asarray(im).copy()
    x, y = (np.minimum(np.arange(n), np.arange(n)[::-1]) / n for n in (im.width, im.height))
    ease = lambda v: np.clip(v / .13, 0, 1) ** 2 * (3 - 2 * np.clip(v / .13, 0, 1))
    shadow = (a[..., 3] < 252) & (a[..., :3].max(-1) < 14)
    a[..., 3] = np.where(shadow, a[..., 3] * (ease(x) * ease(y)[:, None]), a[..., 3])
    im = Image.fromarray(a, "RGBA")
im.save(sys.argv[2], quality=74, speed=4)
"""


def blender(glb, out, samples, views, **env):
    subprocess.run([str(BLENDER), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(HERE / "render_scene.py"), "--", str(glb), str(out), str(samples), *views],
                   env={**os.environ, "SITE_WIDTHS": json.dumps(WIDTHS), **env}, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def main():
    only_shapes = "--shapes" in sys.argv
    views = [v for v in sys.argv[1:] if not v.startswith("--")] or list(BOARDS if only_shapes else WIDTHS)
    export = Path(tempfile.gettempdir()) / "pcb-v1-glb"
    if not (export / "carrier.glb").exists():
        sys.exit("No GLB export. Run hardware/v1/tools/render_blender.py first.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for kind in ("*.glb", "*.obj"):
            for file in export.glob(kind):
                shutil.copy(file, tmp)
        blender(tmp, tmp, 32, views, **({"SITE_SHAPES": "1"} if only_shapes else {}))
        for view in () if only_shapes else views:
            subprocess.run([str(KICAD), "-c", PACK, str(tmp / f"{view}.png"), str(HERE / f"renders/{view}.avif")], check=True)
        traced = [v for v in views if v in BOARDS]
        if traced:
            stored = HERE / "renders/shapes.json"
            shapes = json.loads(stored.read_text("utf8")) if stored.exists() else {}
            shapes.update(json.loads(subprocess.run([str(KICAD), str(HERE / "trace.py"), str(tmp), *traced], check=True, capture_output=True, encoding="utf8").stdout))
            stored.write_text(json.dumps(shapes, separators=(",", ":")), "utf8")


if __name__ == "__main__":
    main()
