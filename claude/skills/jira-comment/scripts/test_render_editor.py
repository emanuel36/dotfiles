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

TOKENS_CSS = """@import url('x.css?a=1;b=2');
/* :root { --gone: 1; } */
:root { --tint: blue; }
:root.light, :root[data-theme="light"] { color-scheme: light; }
:root:not(.light) { --x: 1; }
:root .card, :root { --no: 1; }
html, :root { --no: 2; }
@media (prefers-contrast: more) { :root { --tint: navy; } }
@media (prefers-color-scheme: dark) { :root.dark { --y: 2; } }
@media (max-width: 600px) { .wrap { padding: 0; } }
@media (min-width: 1px) { :root { --z: 3; } .wrap { padding: 0; } }
.card { background: var(--card); }
:root { --sym: url("a"); }
"""
# The same sample and result are in previews' test_previews.py: both skills keep the same
# rules of glass.css.
TOKENS_KEPT = [
    ":root { --tint: blue; }",
    ':root.light, :root[data-theme="light"] { color-scheme: light; }',
    ":root:not(.light) { --x: 1; }",
    "@media (prefers-contrast: more) {:root { --tint: navy; }}",
    "@media (prefers-color-scheme: dark) {:root.dark { --y: 2; }}",
    ':root { --sym: url("a"); }',
]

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

    def test_tokens_come_from_glass_css(self):
        _, page = self.render()
        glass = render_editor.GLASS.read_text()
        self.assertNotIn("<!--__TOKENS__-->", page)
        for name in ("--tint", "--label2", "--bg-grouped", "--r-card"):
            value = re.search(rf"{name}:\s*([^;]+);", glass).group(1)
            self.assertIn(f"{name}: {value};", page, name)
        style = page.split("<style>")[1].split("</style>")[0]
        defined = set(re.findall(r"(--[\w-]+):", style))
        used = set(re.findall(r"var\((--[\w-]+)", style))
        self.assertEqual(used - defined, set())

    def test_tokens_keep_only_root_rules(self):
        self.assertEqual(render_editor.tokens(TOKENS_CSS).splitlines(), TOKENS_KEPT)

    def test_page_is_always_dark(self):
        _, page = self.render()
        self.assertIn('<html lang="en" class="dark">', page)
        self.assertIn(":root.dark, :root[data-theme=\"dark\"] { color-scheme: dark; }", page)
        self.assertNotIn("prefers-color-scheme", page)

    def test_comment_is_one_surface(self):
        _, page = self.render()
        self.assertNotIn('class="card"', page)
        self.assertNotIn("60vh", page)
        self.assertEqual(page.count('class="jira"'), 3)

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
