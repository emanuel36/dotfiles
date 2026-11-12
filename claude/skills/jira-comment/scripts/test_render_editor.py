import html
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import render_editor

MARKDOWN = "**Outcome:** all <b>passed</b> & more\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"


def variants(count=3):
    return [
        {"name": f"Name {i}", "detail": "Short", "why": "Because", "markdown": f"{MARKDOWN}{i}"}
        for i in range(count)
    ]


class RenderEditorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(render_editor, "ROOT", os.path.join(self.tmp.name, "pv"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def render(self, count=3, key="VP-1", args=()):
        data = {"key": key, "title": "T", "url": "https://x/browse/VP-1", "purpose": "P",
                "variants": variants(count)}
        path = os.path.join(self.tmp.name, "in.json")
        with open(path, "w") as f:
            json.dump(data, f)
        out = io.StringIO()
        with redirect_stdout(out):
            render_editor.main([path, *args])
        printed = out.getvalue().strip()
        with open(printed) as f:
            return printed, f.read()

    def test_page_has_one_section_per_variant(self):
        _, page = self.render()
        found = re.findall(r'<section data-variant="(\w)" data-title="([^"]*)"', page)
        self.assertEqual(found, [("A", "Name 0"), ("B", "Name 1"), ("C", "Name 2")])

    def test_markdown_field_holds_source(self):
        _, page = self.render()
        areas = re.findall(r'<textarea name="markdown"[^>]*>(.*?)</textarea>', page, re.S)
        self.assertEqual([html.unescape(a) for a in areas],
                         [f"{MARKDOWN}{i}" for i in range(3)])
        self.assertNotIn("<b>", areas[0])

    def test_no_own_switcher_or_save(self):
        _, page = self.render()
        for word in ("Save", "download", "fetch(", "Downloads"):
            self.assertNotIn(word, page)

    def test_default_topic_is_unique_per_comment(self):
        path, _ = self.render()
        self.assertEqual(os.path.dirname(path), render_editor.ROOT)
        self.assertRegex(os.path.basename(path), r"^jira-VP-1-\d{14}\.html$")

    def test_later_round_reuses_topic(self):
        path, _ = self.render(args=("--topic", "jira-VP-1-20261112093000"))
        self.assertEqual(path, os.path.join(render_editor.ROOT, "jira-VP-1-20261112093000.html"))

    def test_bad_topic_rejected(self):
        for topic in ("../x", "a b", ""):
            with self.assertRaises(SystemExit, msg=topic):
                self.render(args=("--topic", topic))

    def test_bad_key_rejected(self):
        with self.assertRaises(SystemExit):
            self.render(key="../x")


if __name__ == "__main__":
    unittest.main()
