import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from unittest import mock

import choices
import block_open
import own
import serve
import store
import tabs
import wait


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.object(store, "ROOT", self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, text):
        with open(os.path.join(self.tmp.name, name), "w") as f:
            f.write(text)


class SnapshotTest(PreviewTest):
    def test_new_content_gets_new_version(self):
        self.write("a.html", "one")
        self.assertEqual(store.snapshot("a"), 1)
        self.assertEqual(store.snapshot("a"), 1)
        self.write("a.html", "two")
        self.assertEqual(store.snapshot("a"), 2)
        self.assertEqual(store.versions("a"), [1, 2])

    def test_missing_preview(self):
        self.assertIsNone(store.snapshot("nope"))

    def test_preview_being_written_is_not_saved(self):
        self.write("a.html", "half")
        self.assertIsNone(store.snapshot("a", settle=60))
        self.assertEqual(store.versions("a"), [])


class OwnTest(PreviewTest):
    def test_named_and_recent_preview_is_owned(self):
        self.write("mask.html", "x")
        self.write("mcms-mask.html", "x")
        call = {"command": f"cat > {store.ROOT}/mcms-mask.html"}
        topics = own.written(call, time.time())
        self.assertEqual(topics, ["mcms-mask"])

    def test_bare_name_needs_the_folder(self):
        self.write("plan.html", "x")
        self.assertEqual(own.written({"file_path": "/home/u/proj/plan.html"}, time.time()), [])
        call = {"command": f"cd {store.ROOT} && cat > plan.html"}
        self.assertEqual(own.written(call, time.time()), ["plan"])

    def test_old_preview_is_not_owned(self):
        self.write("a.html", "x")
        call = {"file_path": f"{store.ROOT}/a.html"}
        self.assertEqual(own.written(call, time.time() + 120), [])

    def test_waiter_command_names_its_topic(self):
        for command in ("python3 ~/.claude/skills/previews/scripts/wait.py jira-VP-1-2026",
                        "cd /x && python3 /h/.claude/skills/previews/scripts/wait.py 'plan_2'"):
            self.assertEqual(own.waited({"command": command}), [command.split()[-1].strip("'")])
        for call in ({"command": "python3 ~/.claude/skills/previews/scripts/wait.py"},
                     {"command": "rg wait.py claude/skills/previews"},
                     {"file_path": "/x/previews/scripts/wait.py a"}):
            self.assertEqual(own.waited(call), [], call)

    def test_hook_records_the_waiting_session(self):
        hook = {"session_id": "s1", "tool_name": "Bash",
                "tool_input": {"command": "python3 ~/.claude/skills/previews/scripts/wait.py a"}}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(hook))):
            own.main()
        self.assertEqual(store.owner("a"), "s1")


class ChoicesTest(PreviewTest):
    def run_hook(self, session, transcript=None):
        hook = {"session_id": session, "transcript_path": transcript}
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(hook))), redirect_stdout(out):
            choices.main()
        return out.getvalue()

    def test_owner_receives_choice_once(self):
        self.write("a.html", "v1")
        store.snapshot("a")
        store.set_owner("a", "s1")
        self.write("a.choice.json", json.dumps({"version": 1, "variant": "B"}))
        self.assertEqual(self.run_hook("s2"), "")
        out = self.run_hook("s1")
        self.assertIn("preview `a` (for version 1)", out)
        self.assertIn('"variant": "B"', out)
        self.assertEqual(self.run_hook("s1"), "")
        archived = os.listdir(store.history("a"))
        self.assertTrue(any(n.startswith("1-") and n.endswith(".choice.json") for n in archived))

    def test_dismissed_choice_text(self):
        self.write("a.html", "v1")
        store.snapshot("a")
        store.set_owner("a", "s1")
        self.write("a.choice.json", json.dumps({"dismissed": True}))
        self.assertIn("closed without a choice", self.run_hook("s1"))

    def test_forged_version_stays_in_history(self):
        self.write("a.html", "v1")
        store.snapshot("a")
        store.set_owner("a", "s1")
        self.write("a.choice.json", json.dumps({"version": "../../../escape"}))
        self.assertIn("unversioned", self.run_hook("s1"))
        self.assertTrue(any(n.startswith("unversioned-") for n in os.listdir(store.history("a"))))

    def test_outdated_choice_names_current_version(self):
        self.write("a.html", "v1")
        store.snapshot("a")
        self.write("a.html", "v2")
        store.snapshot("a")
        store.set_owner("a", "s1")
        self.write("a.choice.json", json.dumps({"version": 1}))
        self.assertIn("now at version 2", self.run_hook("s1"))

    def test_unowned_choice_falls_back_to_transcript(self):
        self.write("a.html", "v1")
        self.write("a.choice.json", "{}")
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        self.write("t.jsonl", f"wrote {self.tmp.name}/a.html")
        self.assertIn("unversioned", self.run_hook("s1", transcript))


class BarTest(PreviewTest):
    def test_preview_gets_bar_before_body_end(self):
        self.write("a.html", "x")
        with mock.patch.object(serve, "SETTLE", 0):
            page = serve.with_bar(b"<body><p>x</p></body>", "a.html").decode()
        self.assertIn('"topic": "a", "version": 1, "versions": [1], "current": true', page)
        self.assertTrue(page.endswith("</body>"))

    def test_preview_being_written_waits_for_version(self):
        self.write("a.html", "x")
        with mock.patch.object(serve, "SETTLE", 0.3):
            page = serve.with_bar(b"x", "a.html").decode()
        self.assertIn('"version": 1, "versions": [1], "current": true', page)

    def test_old_version_is_not_current(self):
        self.write("a.html", "one")
        store.snapshot("a")
        self.write("a.html", "two")
        store.snapshot("a")
        page = serve.with_bar(b"x", ".history/a/1.html").decode()
        self.assertIn('"version": 1, "versions": [1, 2], "current": false', page)

    def test_other_pages_are_untouched(self):
        self.assertEqual(serve.with_bar(b"x", "dir/page.html"), b"x")


class TabsTest(PreviewTest):
    def test_show_adds_once_and_moves_last(self):
        for topic in ("a", "b", "a"):
            tabs.show(topic, "proj")
        self.assertEqual([t["topic"] for t in tabs.load()], ["b", "a"])
        self.assertEqual(tabs.load()[0]["project"], "proj")

    def test_close_reports_whether_open(self):
        tabs.show("a", "p")
        self.assertTrue(tabs.close("a"))
        self.assertFalse(tabs.close("a"))
        self.assertEqual(tabs.load(), [])

    def test_load_survives_garbage(self):
        self.write(".tabs.json", "{")
        self.assertEqual(tabs.load(), [])

    def test_dismiss_writes_dismissed_choice(self):
        tabs.show("a", "p")
        tabs.dismiss("a")
        with open(os.path.join(self.tmp.name, "a.choice.json")) as f:
            self.assertEqual(json.load(f), {"dismissed": True})
        self.assertEqual(tabs.load(), [])

    def test_dismiss_records_choice_before_closing_tab(self):
        tabs.show("a", "p")
        seen = []
        close = tabs.close

        def check(topic):
            seen.append(os.path.exists(os.path.join(self.tmp.name, f"{topic}.choice.json")))
            return close(topic)
        with mock.patch.object(tabs, "close", side_effect=check):
            tabs.dismiss("a")
        self.assertEqual(seen, [True])
        self.assertEqual(tabs.load(), [])

    def test_dismiss_keeps_pending_choice(self):
        text = json.dumps({"version": 1, "variant": "B"})
        self.write("a.choice.json", text)
        tabs.show("a", "p")
        tabs.dismiss("a")
        with open(os.path.join(self.tmp.name, "a.choice.json")) as f:
            self.assertEqual(f.read(), text)
        self.assertEqual(tabs.load(), [])


class ServerTest(PreviewTest):
    def setUp(self):
        super().setUp()
        patches = (("open_window", mock.Mock()), ("shells", 0), ("window_opened", 0),
                   ("restored_until", 0), ("WINDOW_GRACE", 0), ("SETTLE", 0))
        for name, value in patches:
            patcher = mock.patch.object(serve, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ, {"DISPLAY": ":99"})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.start()

    def start(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        # Runs after the test's connections close and before the patches are undone, so no
        # stream or shell_gone() thread outlives the test and touches the real preview folder.
        self.addCleanup(lambda: self.assertTrue(serve.wait_idle(5), "server work still running"))
        self.server = server
        self.port = server.server_address[1]

    def raw_post(self, path, body, length):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest("POST", path)
        conn.putheader("Origin", f"http://localhost:{self.port}")
        conn.putheader("Content-Length", length)
        conn.endheaders(body)
        response = conn.getresponse()
        return response.status

    def request(self, method, path, body=None, origin="own", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        sent = dict(headers or {})
        if origin:
            sent["Origin"] = f"http://localhost:{self.port}" if origin == "own" else origin
        conn.request(method, path, json.dumps(body) if body is not None else None, sent)
        response = conn.getresponse()
        return response.status, response.read()

    def show(self, topic, project="proj"):
        return self.request("POST", f"/show/{topic}", {"project": project}, origin=None,
                            headers={"X-Preview": "1"})[0]

    def state(self):
        return json.loads(self.request("GET", "/state")[1])

    def choice(self, topic):
        with open(os.path.join(self.tmp.name, f"{topic}.choice.json")) as f:
            return json.load(f)

    def test_shell_served_at_root(self):
        status, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"/events?shell=1", body)

    def test_show_opens_one_window_for_two_topics(self):
        self.write("a.html", "a")
        self.write("b.html", "b")
        self.assertEqual(self.show("a"), 200)
        serve.shells = 1
        self.assertEqual(self.show("b"), 200)
        serve.open_window.assert_called_once_with()
        state = self.state()
        self.assertEqual([t["topic"] for t in state["tabs"]], ["a", "b"])
        self.assertEqual(state["tabs"][0]["project"], "proj")
        self.assertTrue(state["window"])

    def test_show_missing_preview_404(self):
        self.assertEqual(self.show("nope"), 404)
        self.assertEqual(tabs.load(), [])
        serve.open_window.assert_not_called()

    def test_choice_closes_tab(self):
        self.write("a.html", "a")
        self.show("a")
        status, _ = self.request("POST", "/choice/a", {"variant": "B"})
        self.assertEqual(status, 200)
        self.assertEqual(self.choice("a")["variant"], "B")
        self.assertEqual(tabs.load(), [])

    def test_close_writes_no_choice(self):
        self.write("a.html", "a")
        self.show("a")
        self.assertEqual(self.request("POST", "/close/a", origin=None,
                                      headers={"X-Preview": "1"})[0], 200)
        self.assertEqual(tabs.load(), [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))

    def test_dismiss_writes_dismissed(self):
        self.write("a.html", "a")
        self.show("a")
        self.assertEqual(self.request("POST", "/dismiss/a")[0], 200)
        self.assertEqual(self.choice("a"), {"dismissed": True})
        self.assertEqual(tabs.load(), [])

    def test_loopback_origin_accepted(self):
        self.write("a.html", "a")
        self.show("a")
        status, _ = self.request("POST", "/choice/a", {"variant": "B"},
                                 origin=f"http://127.0.0.1:{self.port}")
        self.assertEqual(status, 200)
        self.assertEqual(self.choice("a")["variant"], "B")

    def test_foreign_origin_rejected(self):
        self.write("x.html", "x")
        for origin, headers in (("http://evil.example", {"X-Preview": "1"}),
                                ("http://127.0.0.1:1", {}), (None, {})):
            for path in ("/choice/x", "/show/x", "/dismiss/x"):
                status, _ = self.request("POST", path, {"variant": "A", "project": "p"},
                                         origin=origin, headers=headers)
                self.assertEqual(status, 403, (origin, path))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "x.choice.json")))
        self.assertEqual(tabs.load(), [])

    def test_window_closed_dismisses_all(self):
        for topic in ("a", "b"):
            self.write(f"{topic}.html", topic)
            self.show(topic)
        with mock.patch.object(serve, "WINDOW_GRACE", 0):
            serve.shell_gone()
        self.assertEqual(self.choice("a"), {"dismissed": True})
        self.assertEqual(self.choice("b"), {"dismissed": True})
        self.assertEqual(tabs.load(), [])

    def test_state_lists_tabs_after_restart(self):
        self.write(".tabs.json", json.dumps([{"topic": "a", "project": "p", "since": 1.0}]))
        self.start()
        state = self.state()
        self.assertEqual(state["tabs"], [{"topic": "a", "project": "p", "since": 1.0}])
        self.assertFalse(state["window"])
        self.assertLessEqual(state["started"], time.time())

    def test_shell_stream_sends_tabs_then_close(self):
        self.write("a.html", "a")
        self.show("a")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", "/events?shell=1")
        stream = conn.getresponse()
        self.assertEqual(stream.readline(), b"data: tabs\n")
        self.assertTrue(self.state()["window"])
        self.request("POST", "/choice/a", {"variant": "A"})
        lines = []
        while b"data: close\n" not in lines:
            lines.append(stream.readline())
        # The stream stays open until the window really closes, so the next show reuses it.
        self.assertTrue(self.state()["window"])
        self.assertEqual(serve.shells, 1)
        self.write("b.html", "b")
        self.show("b")
        while stream.readline() != b"data: tabs\n":
            pass
        serve.open_window.assert_called_once_with()

    def test_topic_page_reloads_but_never_closes_window(self):
        self.write("a.html", "<body>a</body>")
        status, body = self.request("GET", "/a.html")
        self.assertEqual(status, 200)
        self.assertIn(b"/events?page=a.html", body)
        self.assertNotIn(b"window.close", body)
        # Inside the window the shell's stream reloads the page, so it opens none of its own.
        self.assertIn(b"if(window.top===window)new EventSource(", body)

    def test_shell_stream_reloads_changed_topic(self):
        self.write("a.html", "a")
        self.write("b.html", "b")
        self.show("a")
        self.show("b")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET", "/events?shell=1")
        stream = conn.getresponse()
        self.assertEqual(stream.readline(), b"data: tabs\n")
        self.write("b.html", "b2")
        later = time.time() + 10
        os.utime(os.path.join(self.tmp.name, "b.html"), (later, later))
        lines = []
        while not lines or not lines[-1].startswith(b"data: "):
            line = stream.readline()
            if line.strip():
                lines.append(line)
        self.assertEqual(lines[-1], b"data: reload b\n")

    def test_restart_assumes_window_for_grace(self):
        self.write(".tabs.json", json.dumps([{"topic": "a", "project": "p", "since": 1.0}]))
        self.write("b.html", "b")
        with mock.patch.object(serve, "WINDOW_GRACE", 0.3):
            serve.restore()
            self.show("b")
            serve.open_window.assert_not_called()
            self.assertTrue(self.state()["window"])
            # No window reconnected: the server opens one itself for the restored tabs.
            self.assertTrue(serve.wait_idle(5))
        serve.open_window.assert_called_once_with()

    def test_restart_with_window_reconnected_opens_none(self):
        self.write(".tabs.json", json.dumps([{"topic": "a", "project": "p", "since": 1.0}]))
        with mock.patch.object(serve, "WINDOW_GRACE", 0.1):
            serve.restore()
            serve.shells = 1
            self.assertTrue(serve.wait_idle(5))
        serve.open_window.assert_not_called()

    def test_stream_end_dismisses_tabs_and_finishes(self):
        self.write("a.html", "a")
        self.show("a")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/events?shell=1")
        self.assertEqual(conn.getresponse().readline(), b"data: tabs\n")
        conn.close()
        self.assertTrue(serve.wait_idle(5))
        self.assertEqual(serve.shells, 0)
        self.assertEqual(self.choice("a"), {"dismissed": True})

    def test_show_without_display_records_tab_only(self):
        self.write("a.html", "a")
        with mock.patch.dict(os.environ):
            os.environ.pop("DISPLAY")
            self.assertEqual(self.show("a"), 200)
        serve.open_window.assert_not_called()
        self.assertEqual([t["topic"] for t in tabs.load()], ["a"])

    def test_show_keeps_owner(self):
        self.write("a.html", "a")
        store.set_owner("a", "s1")
        self.assertEqual(self.show("a"), 200)
        self.assertEqual(store.owner("a"), "s1")

    def test_page_waits_for_settle_without_holding_lock(self):
        self.write("a.html", "a")
        held = []
        sleep = time.sleep

        def check(seconds):
            held.append(serve.lock.locked())
            sleep(seconds)
        with mock.patch.object(serve, "SETTLE", 0.3), \
                mock.patch.object(serve.time, "sleep", side_effect=check):
            serve.settled_version("a")
        self.assertTrue(held)
        self.assertNotIn(True, held)

    def test_foreign_host_rejected(self):
        self.write("a.html", "a")
        evil = {"Host": f"evil.example:{self.port}"}
        self.assertEqual(self.request("GET", "/", headers=evil)[0], 403)
        self.assertEqual(self.request("GET", "/state", headers=evil)[0], 403)
        self.assertEqual(self.request("POST", "/show/a", {}, origin=None,
                                      headers={**evil, "X-Preview": "1"})[0], 403)
        self.assertEqual(tabs.load(), [])
        for host in (f"localhost:{self.port}", f"127.0.0.1:{self.port}"):
            self.assertEqual(self.request("GET", "/state", headers={"Host": host})[0], 200)
        self.assertEqual(self.request("GET", "/state", headers={"Host": "localhost:1"})[0], 403)

    def test_bad_body_is_400(self):
        self.write("a.html", "a")
        for path in ("/show/a", "/choice/a"):
            self.assertEqual(self.raw_post(path, b"{", "1"), 400, path)
            self.assertEqual(self.raw_post(path, b"", "abc"), 400, path)
            self.assertEqual(self.raw_post(path, b"", "-1"), 400, path)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))
        self.assertEqual(tabs.load(), [])

    def test_start_without_tabs_assumes_no_window(self):
        self.write("b.html", "b")
        with mock.patch.object(serve, "WINDOW_GRACE", 5):
            serve.restore()
            self.show("b")
        serve.open_window.assert_called_once_with()


class CleanupTest(PreviewTest):
    def test_cleanup_archives_old_choices_and_drops_dirs(self):
        now = time.time()
        old = now - 25 * 3600
        for d in (".draft", ".seen"):
            os.makedirs(os.path.join(self.tmp.name, d))
            self.write(f"{d}/x", "x")
            os.utime(os.path.join(self.tmp.name, d), (old, old))
        self.write("a.html", "x")
        store.snapshot("a")
        self.write("a.choice.json", json.dumps({"version": 1}))
        self.write("c.choice.json", "{}")
        self.write("b.choice.json", "{}")
        self.write(".choice-old", "{")
        self.write(".choice-new", "{")
        for name in ("a.choice.json", "c.choice.json", "a.html"):
            os.utime(os.path.join(self.tmp.name, name), (old, old))
        hour_ago = now - 3601
        os.utime(os.path.join(self.tmp.name, ".choice-old"), (hour_ago, hour_ago))
        serve.cleanup(now)
        self.assertEqual(sorted(os.listdir(self.tmp.name)),
                         [".choice-new", ".history", "a.html", "b.choice.json"])
        stamp = int(old * 1000)
        self.assertIn(f"1-{stamp}.choice.json", os.listdir(store.history("a")))
        self.assertEqual(os.listdir(store.history("c")), [f"unversioned-{stamp}.choice.json"])


class BlockOpenTest(unittest.TestCase):
    def test_blocks_openers(self):
        for cmd in ("xdg-open /tmp/previews/a.html",
                    "firefox file:///tmp/previews/a.html",
                    "cd /x && google-chrome --app=http://localhost:8765/a.html"):
            self.assertTrue(block_open.blocks(cmd), cmd)

    def test_blocks_openers_behind_wrappers(self):
        for cmd in ("DISPLAY=:0 xdg-open /tmp/previews/a.html",
                    "env DISPLAY=:0 xdg-open /tmp/previews/a.html",
                    "env -u FOO -i DISPLAY=:0 firefox http://localhost:8765/a.html",
                    "nohup firefox http://localhost:8765/a.html &",
                    "setsid -f google-chrome --app=http://localhost:8765/",
                    "sudo -u me xdg-open /tmp/previews/a.html",
                    "exec xdg-open /tmp/previews/a.html",
                    "command xdg-open /tmp/previews/a.html",
                    "nohup env DISPLAY=:0 /usr/bin/xdg-open /tmp/previews/a.html",
                    "sh -c 'xdg-open /tmp/previews/a.html'",
                    'bash -c "DISPLAY=:0 google-chrome http://localhost:8765/a.html"',
                    "setsid sh -c 'cd /x && xdg-open /tmp/previews/a.html'"):
            self.assertTrue(block_open.blocks(cmd), cmd)

    def test_allows_the_rest(self):
        for cmd in ("rg 'xdg-open.*localhost:8765' ~/.claude",
                    "jq . /tmp/previews/a.choice.json",
                    "sh shot.sh a",
                    "google-chrome --headless=new --screenshot=/x.png "
                    "http://localhost:8765/a.html",
                    "env DISPLAY=:0 google-chrome --headless=new --screenshot=/x.png "
                    "http://localhost:8765/a.html",
                    "sh -c 'rg xdg-open /tmp/previews'",
                    "nohup python3 serve.py",
                    "command -v xdg-open",
                    "FOO=1 env"):
            self.assertFalse(block_open.blocks(cmd), cmd)


class WaitTest(ServerTest):
    def setUp(self):
        super().setUp()
        for name, value in (("POLL", 0.05), ("SHOW_TIMEOUT", 1), ("DEAD_AFTER", 0.3)):
            patcher = mock.patch.object(wait, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.url = f"http://127.0.0.1:{self.port}"

    def run_wait(self, topic):
        out = io.StringIO()
        with redirect_stdout(out):
            code = wait.wait(topic, self.url)
        return code, out.getvalue()

    def later(self, path, body=None):
        def post():
            time.sleep(0.3)
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("POST", path, json.dumps(body) if body else None,
                         {"Origin": f"http://localhost:{self.port}"})
            conn.getresponse().read()
            conn.close()
        thread = threading.Thread(target=post)
        thread.start()
        self.addCleanup(thread.join)

    def test_wait_returns_choice(self):
        self.write("a.html", "a")
        serve.shells = 1
        self.later("/choice/a", {"variant": "B"})
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertIn("B", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))

    def test_wait_reports_dismissal(self):
        self.write("a.html", "a")
        serve.shells = 1
        self.later("/dismiss/a")
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertIn("without a choice", out)

    def test_wait_fails_without_window(self):
        self.write("a.html", "a")
        serve.shells = 0
        code, out = self.run_wait("a")
        self.assertEqual(code, 1)
        self.assertIn("Preview a is not on screen: the window did not open in time", out)

    def test_wait_fails_when_server_dies(self):
        self.write("a.html", "a")
        serve.shells = 1

        def stop():
            time.sleep(0.3)
            self.server.shutdown()
            self.server.server_close()
        thread = threading.Thread(target=stop)
        thread.start()
        self.addCleanup(thread.join)
        code, out = self.run_wait("a")
        self.assertEqual(code, 1)
        self.assertIn("the server stopped answering", out)

    def test_wait_fails_for_missing_preview(self):
        code, out = self.run_wait("nope")
        self.assertEqual(code, 1)
        self.assertIn("not on screen", out)

    def test_wait_delivers_choice_from_earlier_round_instead_of_showing(self):
        self.write("a.html", "a")
        self.write("a.choice.json", json.dumps({"variant": "OLD"}))
        serve.shells = 1
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("A choice from an earlier round was pending; showing it "
                                       "instead of a new round.\nChoice confirmed in preview "
                                       "`a` (unversioned):\n"), out)
        self.assertIn("OLD", out)
        self.assertEqual(tabs.load(), [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))

    def test_wait_choice_already_delivered_by_hook(self):
        self.write("a.html", "a")
        serve.shells = 1
        self.later("/choice/a", {"variant": "B"})
        with mock.patch.object(choices, "deliver", side_effect=FileNotFoundError):
            code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertEqual(out, "Choice for preview `a` was already delivered with the user's "
                              "message.\n")

    def test_wait_rejects_bad_topic(self):
        self.write("x.choice.json", "{}")
        os.makedirs(os.path.join(self.tmp.name, "sub"))
        code, out = self.run_wait("sub/../x")
        self.assertEqual(code, 1)
        self.assertIn("not on screen", out)
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "x.choice.json")))

    def test_wait_reports_close_without_choice(self):
        self.write("a.html", "a")
        serve.shells = 1
        self.later("/close/a")
        code, out = self.run_wait("a")
        self.assertEqual((code, out), (0, "Preview `a` closed without a choice reaching this "
                                          "waiter (answered in the chat or delivered with the "
                                          "user's message).\n"))


if __name__ == "__main__":
    unittest.main()
