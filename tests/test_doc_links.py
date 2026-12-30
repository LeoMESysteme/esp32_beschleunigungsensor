"""Every relative link between the tracked Markdown pages points to an existing file.

The website shows a link without a target as plain text, so its own check does not notice it.
"""

import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]


def dead_links(page, text):
    text = re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.S)
    targets = [unquote(target) for target in re.findall(r"\]\(<?([^)\s#>]+)", text)]
    return [target for target in targets
            if not re.match(r"[a-z][a-z0-9+.-]*:", target, re.I) and not (page.parent / target).exists()]


class LinkTest(unittest.TestCase):
    def test_finds_a_dead_link(self):
        page = ROOT / "docs" / "setup.md"
        text = "[a](config.md#x) [b](no-such-page.md#x) `[c](code.md)` [d](https://example.com/x) [e](#x)"
        self.assertEqual(dead_links(page, text), ["no-such-page.md"])

    def test_pages(self):
        listed = subprocess.run(["git", "ls-files", "-z", "*.md"], cwd=ROOT, capture_output=True, check=True)
        pages = [ROOT / name for name in listed.stdout.decode("utf-8").split("\0") if name]
        pages = [page for page in pages if page.exists()]
        self.assertGreater(len(pages), 50)
        dead = [f"{page.relative_to(ROOT)}: {target}" for page in pages
                for target in dead_links(page, page.read_text("utf-8"))]
        self.assertEqual(dead, [])


if __name__ == "__main__":
    unittest.main()
