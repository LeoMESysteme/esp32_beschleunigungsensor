"""Build tools/firmware-tour.html from its template and the firmware sources.

The template holds the tour steps as JSON. Each step points at source lines through an
anchor string instead of a line number, so the tour follows the code when lines move:

    {"file": "iis3dwb.cpp", "anchor": "spi_bus_config_t bus{};", "until": "spi_bus_initialize("}

The anchor must occur exactly once in the file. The range ends at the first line after it
that contains "until", or at the anchor line. A file name with a slash is relative to the
repository, any other name to main/. The script embeds the referenced files and the resolved
line ranges, checks the documentation links and the pin table against the firmware and the
wiring diagrams, and writes one self-contained HTML file.

    python scripts/generate_firmware_tour.py          # write tools/firmware-tour.html
    python scripts/generate_firmware_tour.py --check  # exit 1 if the page is stale
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "main"
TEMPLATE = ROOT / "tools" / "firmware-tour.template.html"
OUTPUT = ROOT / "tools" / "firmware-tour.html"
STEPS_PATTERN = re.compile(
    r'<script type="application/json" id="tour-steps">\s*(.*?)\s*</script>\n?', re.S
)
DATA_MARKER = "/*@@TOUR_DATA@@*/"
MAX_LINES = 12  # a callout shows at most this many highlighted lines

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_wiring_diagrams import CONNECTIONS, XIAO_GPIOS  # noqa: E402


class TourError(Exception):
    pass


def firmware_pins() -> dict[str, int]:
    text = (MAIN / "iis3dwb.cpp").read_text(encoding="utf-8")
    pins = {
        name: int(number)
        for name, number in re.findall(r"PIN_(\w+) = GPIO_NUM_(\d+);", text)
    }
    if not pins:
        raise TourError("no PIN_* constants found in main/iis3dwb.cpp")
    return pins


def pin_table() -> list[dict]:
    """Join the wiring diagram table with the GPIO numbers the firmware uses."""
    pins = firmware_pins()
    table = []
    for item in CONNECTIONS:
        gpio = XIAO_GPIOS.get(item.xiao)
        if item.signal in pins and pins[item.signal] != gpio:
            raise TourError(
                f"{item.signal}: wiring diagrams put it on {item.xiao} (GPIO{gpio}), "
                f"main/iis3dwb.cpp uses GPIO{pins[item.signal]}"
            )
        table.append(
            {
                "signal": item.signal,
                "pad": item.xiao,
                "gpio": gpio,
                "adapter": item.adapter_label,
                "optional": item.optional,
            }
        )
    missing = set(pins) - {item.signal for item in CONNECTIONS}
    if missing:
        raise TourError(f"pins in firmware but not in the wiring table: {sorted(missing)}")
    return table


def source_path(name: str) -> Path:
    """Plain names live in main/, names with a slash are relative to the repository."""
    return ROOT / name if "/" in name else MAIN / name


def resolve(ref: dict, sources: dict[str, list[str]], where: str) -> dict:
    name = ref["file"]
    path = source_path(name)
    shown = path.relative_to(ROOT).as_posix()
    if name not in sources:
        if not path.is_file():
            raise TourError(f"{where}: {shown} does not exist")
        sources[name] = path.read_text(encoding="utf-8").splitlines()
    lines = sources[name]
    text = "\n".join(lines)
    anchor = ref["anchor"]
    hits = [match.start() for match in re.finditer(re.escape(anchor), text)]
    if not hits:
        raise TourError(f"{where}: anchor {anchor!r} not found in {shown}")
    if len(hits) > 1:
        numbers = ", ".join(str(text.count("\n", 0, hit) + 1) for hit in hits)
        raise TourError(f"{where}: anchor {anchor!r} is ambiguous in {shown} (lines {numbers})")
    start = text.count("\n", 0, hits[0]) + 1
    end = start
    if "until" in ref:
        # The first line from the anchor on that contains the text, so the range follows edits.
        found = text.find(ref["until"], hits[0])
        if found < 0:
            raise TourError(f"{where}: end {ref['until']!r} not found after line {start} of {shown}")
        end = text.count("\n", 0, found + len(ref["until"])) + 1
    if end - start + 1 > MAX_LINES:
        raise TourError(
            f"{where}: {end - start + 1} lines in {shown} ({start}-{end}); the limit is {MAX_LINES}"
        )
    return {"file": name, "start": start, "end": end}


def check_links(step: dict, where: str) -> None:
    """The link of a step must lead to an existing file and, for Markdown, an existing heading."""
    if "doc" not in step:
        return
    target, _, fragment = step["doc"][0].partition("#")
    path = (TEMPLATE.parent / target).resolve()
    if not path.is_file():
        raise TourError(f"{where}: link target {target} does not exist")
    if not fragment:
        return
    text = path.read_text(encoding="utf-8")
    slugs = {
        re.sub(r"[^\w\- ]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title).lower()).replace(" ", "-")
        for title in re.findall(r"^#+ (.+?)\s*$", text, re.M)
    }
    if fragment not in slugs and f'id="{fragment}"' not in text:
        raise TourError(f"{where}: {target} has no heading #{fragment}")


def build() -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    match = STEPS_PATTERN.search(template)
    if not match:
        raise TourError("template has no <script id=\"tour-steps\"> block")
    try:
        chapters = json.loads(match.group(1))
    except json.JSONDecodeError as error:
        raise TourError(f"tour steps are not valid JSON: {error}") from error

    sources: dict[str, list[str]] = {}
    for chapter in chapters:
        for number, step in enumerate(chapter["steps"], 1):
            where = f"{chapter['title']} step {number} ({step.get('id', '?')})"
            check_links(step, where)
            step["code"] = [resolve(ref, sources, where) for ref in step.get("code", [])]

    digest = hashlib.sha256()
    for name in sorted(sources):
        digest.update(name.encode() + b"\x00" + "\n".join(sources[name]).encode() + b"\x00")
    data = {
        "source_id": digest.hexdigest()[:12],
        "chapters": chapters,
        "sources": {name: lines for name, lines in sorted(sources.items())},
        "pins": pin_table(),
    }
    # Escape "</" so source text cannot close the script element.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = STEPS_PATTERN.sub("", template, count=1)
    if DATA_MARKER not in page:
        raise TourError(f"template has no {DATA_MARKER} marker")
    header = "<!-- Generated by scripts/generate_firmware_tour.py from tools/firmware-tour.template.html. Do not edit. -->\n"
    return header + page.replace(DATA_MARKER, f"const TOUR = {payload};", 1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the page is out of date")
    args = parser.parse_args()
    try:
        page = build()
    except TourError as error:
        print(f"firmware tour: {error}", file=sys.stderr)
        return 1
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.is_file() else ""
        if current != page:
            print(
                "firmware tour: tools/firmware-tour.html is stale; "
                "run python scripts/generate_firmware_tour.py",
                file=sys.stderr,
            )
            return 1
        print("firmware tour: up to date")
        return 0
    OUTPUT.write_bytes(page.encode("utf-8"))
    print(f"firmware tour: wrote {OUTPUT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
