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


SMALL = {
    "branch": "b", "base": "main", "strategy": "hybrid",
    "old": [{"sha": f"s{i}", "subject": f"subject {i}"} for i in range(7)],
    "new": [
        {"id": "N1", "subject": "one", "detail": "keep", "from": ["s0"]},
        {"id": "N2", "subject": "second title", "detail": "fixup · 2", "from": ["s1", "s2"]},
        {"id": "N3", "subject": "three", "detail": "fixup · 3", "from": ["s3", "s4", "s5"]},
    ],
    "dropped": ["s6"],
    "warnings": ["published"],
    "options": ["Compact (3) recommended"],
    "question": "Apply?",
}

EXPECTED = """b on main   7 → 3   hybrid

◆ N1 one            keep
   └─ s0 subject 0

◆ N2 second title   fixup · 2
   ├─ s1 subject 1
   └─ s2 subject 2

◆ N3 three          fixup · 3
   ├─ s3 subject 3
   ├─ s4 subject 4
   └─ s5 subject 5

✕ dropped  s6 subject 6

⚠ published
Compact (3) recommended
Apply?
"""


class RenderPlanTest(unittest.TestCase):
    def test_exact_output(self):
        self.assertEqual(render_plan.render(SMALL, 100), EXPECTED)

    def test_details_aligned_across_groups(self):
        lines = [x for x in render_plan.render(SMALL, 100).splitlines() if x.startswith("◆")]
        cols = {render_plan.width_of(x[: x.index(d)]) for x, d in
                zip(lines, ("keep", "fixup · 2", "fixup · 3"))}
        self.assertEqual(len(cols), 1)

    def test_tree_branches_for_group_sizes(self):
        lines = render_plan.render(SMALL, 100).splitlines()
        marks = [x.strip()[:2] for x in lines if x.startswith("   ")]
        self.assertEqual(marks, ["└─", "├─", "└─", "├─", "├─", "└─"])

    def test_dropped_commit_marked(self):
        out = render_plan.render(PLAN, 100)
        self.assertIn("✕ dropped  f19c7d4 Debug log", out.splitlines())

    def test_lines_fit_width_with_wide_subjects(self):
        for width in (40, 60, 100):
            out = render_plan.render(PLAN, width)
            for line in out.splitlines():
                self.assertLessEqual(render_plan.width_of(line), width, line)
        self.assertIn("…", render_plan.render(PLAN, 60))

    def test_long_detail_moves_to_its_own_line(self):
        out = render_plan.render(PLAN, 60).splitlines()
        i = next(n for n, x in enumerate(out) if x.startswith("◆ N2"))
        self.assertNotIn("fixup", out[i])
        self.assertEqual(out[i + 1], "   fixup · 3 commits · +co-author")

    def test_long_detail_wraps_without_losing_text(self):
        detail = " ".join(["fixup"] + ["word"] * 20)
        plan = dict(SMALL, new=[dict(SMALL["new"][0], detail=detail)] + SMALL["new"][1:])
        out = render_plan.render(plan, 40).splitlines()
        i = next(n for n, x in enumerate(out) if x.startswith("◆ N1"))
        lines = []
        for line in out[i + 1:]:
            if not line.startswith("   ") or line.lstrip().startswith(("├─", "└─")):
                break
            lines.append(line)
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(x.strip() for x in lines), detail)
        self.assertTrue(all(render_plan.width_of(x) <= 40 for x in lines))

    def test_short_detail_stays_inline_when_it_fits(self):
        plan = dict(SMALL, new=[dict(SMALL["new"][0], detail="x" * 30), SMALL["new"][1]],
                    old=SMALL["old"][:3], dropped=[])
        out = render_plan.render(plan, 40).splitlines()
        self.assertEqual(out[2], "◆ N1 one")
        self.assertEqual(out[3], "   " + "x" * 30)
        self.assertIn("fixup · 2", next(x for x in out if x.startswith("◆ N2")))

    def test_header_and_question(self):
        out = render_plan.render(PLAN, 100)
        self.assertTrue(out.startswith("feature/VP-589-psvi-reports on develop   6 → 2   hybrid"))
        self.assertIn("Which do I apply?", out)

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
        self.assertEqual(render_plan.width_of("●├└─◆✕"), 6)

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
