"""Tests for render_plan."""

import unittest
from unittest import mock

import render_plan

PLAN = {
    "branch": "feature/VP-589-psvi-reports",
    "base": "develop",
    "strategy": "hybrid",
    "old": [
        {"sha": "2253223", "subject": "Add PSVI message modèle"},
        {"sha": "b943290", "subject": "Shared unit conversion 漢字 helper"},
        {"sha": "7cea060", "subject": "Save last CAN odometer"},
        {"sha": "e41d9a2", "subject": "Fix speed rounding"},
        {"sha": "c0f3b18", "subject": "Review: rename cache " + "very long subject " * 5},
        {"sha": "f19c7d4", "subject": "Debug log"},
    ],
    "new": [
        {"id": "N1", "subject": "Add PSVI message model", "detail": "fixup · 2 commits",
         "from": ["2253223", "b943290"]},
        {"id": "N2", "subject": "Consolidate speed and odometer " + "and more " * 8,
         "detail": "fixup · 3 commits · +co-author", "from": ["7cea060", "e41d9a2", "c0f3b18"]},
    ],
    "dropped": ["f19c7d4"],
    "warnings": ["published: force-push needed (you push)"],
    "options": ["Compact (2) recommended: small commits merge"],
    "question": "Which do I apply?",
}


def connector_columns(text):
    """Returns the display column of each old-side connector."""
    cols = []
    for line in text.splitlines():
        if line.startswith("●"):
            cols.append(render_plan.width_of(line[: line.index("──")]))
    return cols


class RenderPlanTest(unittest.TestCase):
    def test_connectors_share_one_column(self):
        cols = connector_columns(render_plan.render(PLAN, 100))
        self.assertEqual(len(cols), 6)
        self.assertEqual(len(set(cols)), 1)

    def test_lines_fit_width(self):
        out = render_plan.render(PLAN, 60)
        for line in out.splitlines():
            self.assertLessEqual(render_plan.width_of(line), 60, line)
        self.assertIn("…", out)
        self.assertEqual(len(set(connector_columns(out))), 1)

    def test_dropped_commit_marked(self):
        out = render_plan.render(PLAN, 100)
        self.assertTrue(any("f19c7d4" in x and x.endswith("──✕ dropped")
                            for x in out.splitlines()))

    def test_group_connectors_and_details(self):
        out = render_plan.render(PLAN, 100)
        self.assertIn("──┐", out)
        self.assertIn("──┴──▶ ◆ N1 Add PSVI message model", out)
        self.assertIn("──┼──▶ ◆ N2", out)
        self.assertIn("──┘", out)
        self.assertIn("fixup · 3 commits · +co-author", out)
        self.assertIn("Which do I apply?", out)

    def test_diamond_column_identical_for_every_group_size(self):
        plan = {
            "branch": "b", "base": "m", "strategy": "hybrid",
            "old": [{"sha": f"s{i}", "subject": f"subject {i}"} for i in range(6)],
            "new": [
                {"id": "N1", "subject": "one", "detail": "keep", "from": ["s0"]},
                {"id": "N2", "subject": "two", "detail": "fixup · 2", "from": ["s1", "s2"]},
                {"id": "N3", "subject": "three", "detail": "fixup · 3",
                 "from": ["s3", "s4", "s5"]},
            ],
        }
        lines = render_plan.render(plan, 100).splitlines()
        cols = {render_plan.width_of(x[: x.index("◆")]) for x in lines if "◆" in x}
        self.assertEqual(len(cols), 1)
        col = cols.pop()
        for key in ("keep", "fixup · 2", "fixup · 3"):
            line = next(x for x in lines if key in x)
            self.assertTrue(
                render_plan.width_of(line[: line.index(key)]) == col
                or "◆" in line and line.index(key) > line.index("◆"))
        for line in lines:
            if line.strip() in ("keep", "fixup · 3"):
                self.assertEqual(render_plan.width_of(line) - render_plan.width_of(line.strip()),
                                 col)

    def test_unknown_or_unused_sha_rejected(self):
        bad = dict(PLAN, dropped=[])
        with self.assertRaisesRegex(ValueError, "f19c7d4"):
            render_plan.render(bad, 100)
        bad = dict(PLAN, dropped=["f19c7d4", "zzz9999"])
        with self.assertRaisesRegex(ValueError, "zzz9999"):
            render_plan.render(bad, 100)

    def test_sha_listed_twice_rejected(self):
        new = [dict(PLAN["new"][0], **{"from": ["2253223", "b943290", "7cea060"]}),
               PLAN["new"][1]]
        with self.assertRaisesRegex(ValueError, "7cea060.*more than once"):
            render_plan.render(dict(PLAN, new=new), 100)
        with self.assertRaisesRegex(ValueError, "2253223.*more than once"):
            render_plan.render(dict(PLAN, dropped=["f19c7d4", "2253223"]), 100)

    def test_width_below_minimum_is_error(self):
        with mock.patch.object(render_plan.sys, "argv", ["render_plan.py", "-", "--width", "30"]):
            with self.assertRaises(SystemExit):
                render_plan.main()

    def test_width_of_wide_chars(self):
        self.assertEqual(render_plan.width_of("漢字"), 4)
        self.assertEqual(render_plan.width_of("é"), 1)
        self.assertEqual(render_plan.width_of("●──┐▶◆✕"), 7)

    def test_terminal_width_fallback(self):
        with mock.patch.object(render_plan, "_ps", return_value=("1", "?")):
            self.assertEqual(render_plan.terminal_width(), 100)

    def test_terminal_width_from_tty(self):
        replies = {"50": ("40", "?"), "40": ("1", "pts/3")}
        with mock.patch.object(render_plan, "_ps", side_effect=lambda p: replies[p]), \
                mock.patch.object(render_plan, "_stty_columns", return_value=155), \
                mock.patch.object(render_plan.os, "getppid", return_value=50):
            self.assertEqual(render_plan.terminal_width(), 151)


if __name__ == "__main__":
    unittest.main()
