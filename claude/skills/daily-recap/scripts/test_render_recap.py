"""Tests for render_recap.py: building the diary page."""

import json
import pathlib
import tempfile
import unittest

import render_recap


class BuildPageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.diary = pathlib.Path(tmp.name)
        recap = {"date": "2026-11-03", "summary": "Ends with </script> here"}
        (self.diary / "2026-11-03.recap.json").write_text(json.dumps(recap))

    def test_page_inlines_glass_and_forces_dark(self):
        html = render_recap.build_page(self.diary).read_text()
        self.assertIn('<html lang="en" class="dark">', html)
        self.assertIn(":root.dark", html)
        self.assertNotIn("/*__GLASS__*/", html)

    def test_page_embeds_recaps_without_closing_the_script(self):
        html = render_recap.build_page(self.diary).read_text()
        self.assertIn('"2026-11-03"', html)
        self.assertIn("Ends with <\\/script> here", html)
        self.assertNotIn("/*__DIARY__*/null", html)


if __name__ == "__main__":
    unittest.main()
