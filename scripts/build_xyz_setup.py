"""Build tools/xyz-setup.html from its template.

The page is one file, because browsers load no script modules from file:// and the tools must
work offline. Two kinds of lines in tools/xyz-setup.template.html are replaced:

    /* @include xyz-setup-model.js */     the whole file, relative to tools/
    /* @include xyz-live.html#base */     the section between "/* @shared base */" and
                                          "/* @end base */" in that file

A missing file, marker or section stops the build.

    python scripts/build_xyz_setup.py          # write tools/xyz-setup.html
    python scripts/build_xyz_setup.py --check  # exit 1 if the page is stale
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
INCLUDE = re.compile(r"^[ \t]*/\* @include ([^\s#]+)(?:#([\w-]+))? \*/[ \t]*$", re.M)
NOTICE = "<!-- Built by scripts/build_xyz_setup.py from xyz-setup.template.html. Do not edit. -->\n"


def section(text: str, name: str, source: str) -> str:
    """The text between the two markers, which must occur once and in this order."""
    start, end = f"/* @shared {name} */\n", f"/* @end {name} */\n"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise SystemExit(f'{source}: section "{name}" needs one start and one end marker')
    return text[text.index(start) + len(start):text.index(end)]


def build(template: str, read) -> str:
    """read(name) returns the text of a file relative to tools/."""
    def include(match: re.Match) -> str:
        name, part = match.groups()
        text = read(name)
        if part:
            text = section(text, part, name)
        if "</script" in text or "</style" in text:
            raise SystemExit(f"{name}: the included text would end the script or style element")
        return text.rstrip("\n")

    page = INCLUDE.sub(include, template)
    if "@include" in page:
        raise SystemExit("xyz-setup.template.html: an @include line is malformed")
    doctype, rest = page.split("\n", 1)
    return f"{doctype}\n{NOTICE}{rest}"


def read_tool(name: str) -> str:
    return (TOOLS / name).read_text(encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build tools/xyz-setup.html.")
    parser.add_argument("--check", action="store_true", help="only check that the page is current")
    arguments = parser.parse_args()
    output = TOOLS / "xyz-setup.html"
    page = build(read_tool("xyz-setup.template.html"), read_tool)
    if arguments.check:
        if not output.exists() or output.read_text(encoding="utf-8") != page:
            sys.exit("tools/xyz-setup.html is stale. Run python scripts/build_xyz_setup.py")
        return
    output.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {output.relative_to(ROOT)}, {len(page) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
