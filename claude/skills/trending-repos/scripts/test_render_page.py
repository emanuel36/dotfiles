"""Tests for render_page.py: merging, validation, rendering, opening and marking seen."""

import contextlib
import datetime
import io
import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

import render_page
import trending

TODAY = "2026-11-03"
SUMMARY = {"what": "Faz algo. Muito bem.", "who": "Devs.", "alternatives": None,
           "maturity": "beta", "translated_from": None}


def repo(name, stars=100, description="A tool"):
    return {"name": name, "url": f"https://github.com/{name}", "source": "github", "rank": 1,
            "gained": stars, "description": description, "homepage": None,
            "stars": stars, "forks": 1, "issues": 0, "language": "Go", "license": "MIT",
            "created": "2026-11-01", "pushed": "2026-11-03", "image": None, "readme": "# R"}


def public(name):
    entry = repo(name)
    del entry["readme"]
    return {**entry, "summary": None}


class MergeTest(unittest.TestCase):
    def test_merge_sorts_by_stars_and_drops_readme(self):
        page = render_page.merge([repo("a/a", stars=10), repo("b/b", stars=900),
                                  repo("c/c", stars=None)], {}, TODAY, None)
        self.assertEqual([r["name"] for r in page["repos"]], ["b/b", "a/a", "c/c"])
        self.assertNotIn("readme", page["repos"][0])

    def test_merge_keeps_repo_without_summary(self):
        page = render_page.merge([repo("a/a")], {}, TODAY, None)
        self.assertIsNone(page["repos"][0]["summary"])

    def test_merge_attaches_summary(self):
        page = render_page.merge([repo("a/a")], {"a/a": SUMMARY}, TODAY, None)
        self.assertEqual(page["repos"][0]["summary"], SUMMARY)

    def test_merge_adds_to_todays_page_and_drops_yesterdays(self):
        today = {"date": TODAY, "repos": [public("old/one")]}
        yesterday = {"date": "2026-11-02", "repos": [public("old/one")]}

        def names(page):
            return {r["name"] for r in page["repos"]}

        self.assertEqual(names(render_page.merge([repo("n/n")], {}, TODAY, today)),
                         {"old/one", "n/n"})
        self.assertEqual(names(render_page.merge([repo("n/n")], {}, TODAY, yesterday)), {"n/n"})

    def test_merge_records_failures_and_rebuilt(self):
        page = render_page.merge([repo("a/a")], {}, TODAY, None, rebuilt=True,
                                 failed=["trendshift: timeout"], left_for_later=2)
        self.assertEqual((page["rebuilt"], page["failed"], page["left_for_later"]),
                         (True, ["trendshift: timeout"], 2))

    def test_merge_same_day_keeps_latest_failures(self):
        first = render_page.merge([repo("a/a")], {}, TODAY, None, failed=["x"])
        page = render_page.merge([repo("b/b")], {}, TODAY, first, failed=["y"])
        self.assertEqual(page["failed"], ["y"])
        self.assertFalse(page["rebuilt"])

    def test_rejects_unknown_repo_and_bad_maturity(self):
        for summaries in ({"x/x": SUMMARY}, {"a/a": {**SUMMARY, "maturity": "alpha"}},
                          {"a/a": {**SUMMARY, "what": ""}}, {"a/a": "texto"}, ["a/a"]):
            with self.subTest(summaries=summaries), self.assertRaises(SystemExit):
                render_page.merge([repo("a/a")], summaries, TODAY, None)


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = pathlib.Path(self.tmp.name)
        state = root / "state"
        self.seen = state / "seen.json"
        # trending.py resolves its state paths at import, so they are patched on the module.
        self.history = root / "history"
        for patcher in (mock.patch.dict(os.environ, {"TRENDING_HISTORY": str(self.history)}),
                        mock.patch.object(trending, "STATE", state),
                        mock.patch.object(trending, "SEEN", self.seen)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.page = self.history / "index.html"
        self.repos_file = root / "repos.json"
        self.summaries_file = root / "summaries.json"
        self.write([repo("a/a"), repo("b/b")], {"a/a": SUMMARY})

    def write(self, repos, summaries):
        self.repos_file.write_text(json.dumps({"repos": repos}))
        self.summaries_file.write_text(json.dumps(summaries))

    def run_main(self, opened=True):
        with (mock.patch("render_page.open_page", return_value=opened),
              contextlib.redirect_stdout(io.StringIO())):
            render_page.main([str(self.repos_file), str(self.summaries_file)])

    def test_hostile_text_cannot_close_the_script(self):
        self.write([repo("a/a", description="</script><img src=x onerror=alert(1)>")], {})
        self.run_main()
        html = self.page.read_text()
        self.assertEqual(html.count("</script>"), 1)
        self.assertIn('"\\u003c/script>\\u003cimg', html)

    def test_comment_opener_cannot_swallow_the_script_end(self):
        self.write([repo("a/a", description="<!--<script> parser")], {})
        self.run_main()
        html = self.page.read_text()
        self.assertNotIn("<!--", html)
        self.assertNotIn("<script> parser", html)

    def test_page_inlines_glass_and_forces_dark(self):
        self.run_main()
        html = self.page.read_text()
        self.assertIn('<html lang="pt-BR" class="dark">', html)
        self.assertIn(":root.dark", html)
        self.assertIn("--surface:", html)
        self.assertNotIn("/*__GLASS__*/", html)

    def test_chrome_failure_writes_page_but_marks_nothing(self):
        with self.assertRaises(SystemExit):
            self.run_main(opened=False)
        self.assertTrue(self.page.exists())
        self.assertFalse(self.seen.exists())

    def test_success_marks_every_repo_on_the_page(self):
        self.run_main()
        self.assertEqual(set(json.loads(self.seen.read_text())), {"a/a", "b/b"})

    def test_today_run_writes_day_file_and_index(self):
        self.run_main()
        day = json.loads((self.history / f"{datetime.date.today()}.json").read_text())
        self.assertEqual({r["name"] for r in day["repos"]}, {"a/a", "b/b"})
        self.assertFalse(day["rebuilt"])
        self.assertTrue(self.page.exists())

    def test_today_run_records_fetch_failures(self):
        self.repos_file.write_text(json.dumps({"repos": [repo("a/a")], "left_for_later": 3,
                                               "failed": ["trendshift: timeout"]}))
        self.run_main()
        day = json.loads((self.history / f"{datetime.date.today()}.json").read_text())
        self.assertEqual((day["failed"], day["left_for_later"]), (["trendshift: timeout"], 3))

    def test_day_run_is_rebuilt_and_marks_nothing(self):
        with (mock.patch("render_page.open_page") as opened,
              contextlib.redirect_stdout(io.StringIO())):
            render_page.main(["--day", "2026-11-02", str(self.repos_file),
                              str(self.summaries_file)])
        opened.assert_not_called()
        self.assertTrue(json.loads((self.history / "2026-11-02.json").read_text())["rebuilt"])
        self.assertTrue(self.page.exists())
        self.assertFalse(self.seen.exists())

    def test_day_run_rejects_bad_date(self):
        with self.assertRaises(SystemExit):
            render_page.main(["--day", "ontem", str(self.repos_file), str(self.summaries_file)])

    def test_index_holds_every_day_newest_first(self):
        for day in ("2026-11-02", "2026-11-04", "2026-11-03"):
            render_page.save_day(render_page.merge([repo("a/a")], {}, day, None))
        html = render_page.build_index().read_text()
        self.assertLess(html.index('"2026-11-04"'), html.index('"2026-11-03"'))
        self.assertLess(html.index('"2026-11-03"'), html.index('"2026-11-02"'))

    def test_index_tolerates_minimal_day(self):
        self.history.mkdir(parents=True)
        (self.history / "2026-11-02.json").write_text('{"date": "2026-11-02", "repos": []}')
        self.assertTrue(render_page.build_index().exists())

    def test_index_skips_malformed_days(self):
        self.history.mkdir(parents=True)
        (self.history / "2026-11-02.json").write_text("[]")
        (self.history / "2026-10-30.json").write_text('{"date": "2026-10-30"}')
        render_page.save_day(render_page.merge([repo("a/a")], {}, "2026-11-04", None))
        html = render_page.build_index().read_text()
        self.assertIn('"2026-11-04"', html)
        self.assertNotIn('"2026-10-30"', html)

    def test_writes_replace_files_atomically(self):
        with mock.patch("render_page.os.replace", wraps=os.replace) as replace:
            day = render_page.save_day(render_page.merge([repo("a/a")], {}, TODAY, None))
            index = render_page.build_index()
        self.assertEqual([call.args[1] for call in replace.call_args_list], [day, index])
        self.assertEqual(sorted(p.name for p in self.history.iterdir()),
                         [f"{TODAY}.json", "index.html"])

    def test_rebuild_writes_index(self):
        render_page.save_day(render_page.merge([repo("a/a")], {}, TODAY, None))
        with contextlib.redirect_stdout(io.StringIO()):
            render_page.main(["--rebuild"])
        self.assertTrue(self.page.exists())

    def test_open_without_any_day_fails(self):
        with self.assertRaises(SystemExit):
            render_page.main(["--open"])


if __name__ == "__main__":
    unittest.main()
