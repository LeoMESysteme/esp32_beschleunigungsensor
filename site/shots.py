#!/usr/bin/env python3
"""Take the preview pictures of the interactive pages from a finished build.

    python site/build.py && python site/shots.py [name ...]

Draws the pages of site/dist in a headless Edge and stores site/pages/shots/<name>.webp and <name>.dark.webp. Run it again when one of the pages
looks different; the build makes the smaller sizes from them. The WebP encoder is the Pillow of KiCad, as in build.py.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDGE = Path(os.environ.get("EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))
KICAD = Path(os.environ.get("KICAD_PYTHON", r"C:\Program Files\KiCad\10.0\bin\python.exe"))
# name: page, window, crop (left, top, width) in CSS pixels, stored width. All pictures are 16:10.
SHOTS = {
    "board": ("board.html#P2", (1440, 1200), (75, 216, 900), 2400),          # at the battery connector, everything sharp
    "energy": ("energy.html", (1440, 1200), (26, 194, 1000), 1600),
    "bearing": ("bearing.html", (1440, 1200), (26, 219, 1000), 1600),
    "demo": ("tools/diagnosis-demo.html?embed=1&lang=en", (1280, 800), (0, 0, 1280), 3200),
    "energy-full": ("tools/energy-calculator.html", (1440, 1200), (26, 194, 1000), 1600),
    "tour": ("tools/firmware-tour.html", (1440, 960), (26, 194, 1000), 1600),
    "live": ("tools/xyz-live.html", (1440, 1200), (26, 212, 1000), 1600),
    "layers": ("hardware/v1/layout.html", (1440, 1000), (26, 194, 996), 1600),
    "learned": ("tools/hybrid-lernset.html", (1440, 1000), (26, 194, 996), 1600),
}
PRESS = "for (const [i, name] of %s.entries()) setTimeout(() => [...document.querySelectorAll('button')].find((b) => b.textContent.trim().startsWith(name)).click(), 300 + 400 * i)"
STEPS = {"live": PRESS % "['Simulate', 'Start']", "board": "document.head.insertAdjacentHTML('beforeend', '<style>.lights { display: none }</style>')"}
CONVERT = """
import sys
from PIL import Image
source, target, x, y, w, width = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7])
s = float(sys.argv[7])
im = Image.open(source).convert("RGB").crop((int(x * s), int(y * s), int((x + w) * s), int((y + w * 5 / 8) * s)))
im.resize((width, width * 5 // 8), Image.LANCZOS).save(target, quality=90, method=6)
"""


def shoot(job):
    name, dark = job
    page, (w, h), (x, y, width), stored = SHOTS[name]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        picture = Path(tmp, "page.png")
        address = re.split(r"[?#]", page)[0]
        file = Path(os.environ.get("SITE_DIST", HERE / "dist")).resolve() / address
        # A copy of the page with a fixed theme; some also click something. It may not change its address, which belongs to the original.
        copy = Path(tmp, "page.html")
        text = file.read_text(encoding="utf-8").replace("<head>", f'<head><base href="{file.parent.as_uri()}/"><script>history.replaceState = () => {{}}</script>', 1)
        text = text.replace("<html", f'<html data-theme="{"dark" if dark else "light"}"', 1)
        copy.write_text(text.replace("</body>", f"<script>{STEPS.get(name, '')}</script></body>"), encoding="utf-8")
        file = copy
        subprocess.run([str(EDGE), "--headless=new", "--no-first-run", "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
                        f"--user-data-dir={tmp}/profile", f"--force-device-scale-factor={stored / width}", f"--window-size={w},{h}", f"--virtual-time-budget={30000 if name == 'live' else 12000}",
                        f"--screenshot={picture}", file.as_uri() + page[len(address):]],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        size, end = -1, time.monotonic() + 45               # Edge hands over to another process and returns before it is done
        while time.monotonic() < end and not (picture.exists() and picture.stat().st_size == size > 0):
            size = picture.stat().st_size if picture.exists() else -1
            time.sleep(.5)
        if not picture.exists():
            return f"{name}: no picture"
        target = HERE / "pages" / "shots" / f"{name}{'.dark' if dark else ''}.webp"
        target.parent.mkdir(exist_ok=True)
        subprocess.run([str(KICAD), "-c", CONVERT, str(picture), str(target), *map(str, (x, y, width, stored, stored / width))], check=True, stdin=subprocess.DEVNULL)
    return f"{name}: {target.stat().st_size / 1000:.0f} kB"


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(shoot, [(name, dark) for name in sys.argv[1:] or SHOTS for dark in (False, True)]):
            print(line)
