"""Checks scripts/build_xyz_setup.py and that tools/xyz-setup.html is current."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_xyz_setup import build, read_tool  # noqa: E402

FILES = {"a.js": "const a = 1;\n", "live.html": "x\n/* @shared s */\nb {}\n/* @end s */\ny\n"}


class BuildXyzSetup(unittest.TestCase):
    def test_page_is_current(self):
        page = (ROOT / "tools/xyz-setup.html").read_text(encoding="utf-8")
        self.assertEqual(page, build(read_tool("xyz-setup.template.html"), read_tool),
                         "run python scripts/build_xyz_setup.py")

    def test_files_and_sections_are_inserted(self):
        page = build("<!doctype html>\n/* @include a.js */\n/* @include live.html#s */\nend\n", FILES.get)
        self.assertTrue(page.startswith("<!doctype html>\n<!-- Built by"))
        self.assertTrue(page.endswith("-->\nconst a = 1;\nb {}\nend\n"))

    def test_missing_markers_stop_the_build(self):
        template = "<!doctype html>\n/* @include live.html#s */\n"
        for text in ("no markers\n", "/* @shared s */\n", "/* @end s */\n/* @shared s */\n",
                     FILES["live.html"] * 2):
            with self.subTest(text), self.assertRaises(SystemExit):
                build(template, {"live.html": text}.get)

    def test_bad_includes_stop_the_build(self):
        for line in ("/* @include a.js", "/* @include a.js */ rest"):
            with self.subTest(line), self.assertRaises(SystemExit):
                build(f"<!doctype html>\n{line}\n", FILES.get)
        with self.assertRaises(SystemExit):
            build("<!doctype html>\n/* @include a.js */\n", {"a.js": "'</script>'"}.get)
        with self.assertRaises(OSError):
            build("<!doctype html>\n/* @include missing.js */\n", read_tool)


if __name__ == "__main__":
    unittest.main()
