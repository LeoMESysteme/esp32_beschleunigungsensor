"""Make theme/fonts/inter-latin.woff2: Inter 4 (SIL Open Font License 1.1), weights 400 to 700, only the characters the docs use.

    <FreeCAD>/bin/python.exe site/font.py [Inter.woff2]      (needs fontTools and brotli, both in FreeCAD)

The source file is the one that comes with Blender (datafiles/fonts/Inter.woff2). Run it again when a page
uses characters the font lacks; the browser shows those in another font.
"""
import subprocess
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).resolve().parent
SOURCE = sys.argv[1] if len(sys.argv) > 1 else max(Path.home().glob("Tools/blender-*/*/datafiles/fonts/Inter.woff2"))
DIGITS = "zero one two three four five six seven eight nine".split()
OUT = HERE / "theme/fonts/inter-latin.woff2"

files = subprocess.run(["git", "ls-files", "*.md", "hardware/v1/carrier/bom.csv", "site/*"], cwd=HERE.parent, capture_output=True, encoding="utf8").stdout.splitlines()
used = set(range(32, 127)) | set(range(0xA0, 0x180)) | {ord(c) for c in "‘’“”„–—…·•←→↑↓×÷±≤≥≈≠−∞µμΩω°′″"}
for name in files:
    try:
        used |= {ord(c) for c in (HERE.parent / name).read_text("utf8")}
    except (UnicodeDecodeError, OSError):
        pass
font = TTFont(SOURCE)
glyphs = set(font.getGlyphOrder())
for table in font["cmap"].tables:       # Blender maps digits, space and hyphen to the table widths; text needs the normal ones
    for code, name in table.cmap.items():
        if name.endswith(".tf") and name[:-3] in glyphs:
            table.cmap[code] = name[:-3]
font = instantiateVariableFont(font, {"opsz": 14, "wght": (400, 700)})
for name in font.getGlyphOrder():       # glyphs without an outline lose their entry, but the subsetter asks for it
    font["gvar"].variations.setdefault(name, [])
gsub = font["GSUB"].table               # table figures: only the digits get equal widths, "Wi-Fi" in a table keeps its hyphen
for record in gsub.FeatureList.FeatureRecord:
    if record.FeatureTag == "tnum":
        for index in record.Feature.LookupListIndex:
            for part in gsub.LookupList.Lookup[index].SubTable:
                part = getattr(part, "ExtSubTable", part)
                for name in [n for n in part.mapping if n.split(".")[0] not in DIGITS]:
                    del part.mapping[name]
options = subset.Options(flavor="woff2", notdef_outline=True, name_IDs=["*"],
                         layout_features=["kern", "calt", "ccmp", "locl", "mark", "mkmk", "tnum"])
job = subset.Subsetter(options)
job.populate(unicodes=used)
job.subset(font)
subset.save_font(font, OUT, options)
have = set(font.getBestCmap())
print(len(have), "characters,", OUT.stat().st_size // 1024, "KiB")
