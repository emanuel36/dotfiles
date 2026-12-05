import http.client
import io
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

import block_open
import choices
import own
import store
import wait
from fake_server import FakeServer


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
        store.set_owner("a", "s1")
        store.write_choice("a", {"variant": "B"})
        self.assertEqual(self.run_hook("s2"), "")
        out = self.run_hook("s1")
        self.assertIn("Choice confirmed in preview `a`:", out)
        self.assertIn('"variant": "B"', out)
        self.assertEqual(self.run_hook("s1"), "")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, ".history")))

    def test_choice_text_has_no_version(self):
        store.write_choice("a", {"variant": "b", "title": "B"})
        text = choices.deliver("a")
        self.assertTrue(text.startswith("Choice confirmed in preview `a`:\n"))
        self.assertNotIn("version", text)

    def test_dismissed_choice_text(self):
        store.write_choice("a", {"dismissed": True})
        self.assertEqual(choices.deliver("a"),
                         "Preview `a` was closed without a choice; ask in the chat what to do "
                         "with it.")

    def test_unowned_choice_falls_back_to_transcript(self):
        self.write("a.html", "v1")
        self.write("a.choice.json", "{}")
        transcript = os.path.join(self.tmp.name, "t.jsonl")
        self.write("t.jsonl", f"wrote {self.tmp.name}/a.html")
        self.assertIn("Choice confirmed in preview `a`", self.run_hook("s1", transcript))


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


class WaitTest(PreviewTest):
    def setUp(self):
        super().setUp()
        self.server = FakeServer(self.tmp.name)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.port = self.server.port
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
        self.server.window = True
        self.later("/choice/a", {"variant": "B"})
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertIn("B", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))

    def test_wait_reports_dismissal(self):
        self.write("a.html", "a")
        self.server.window = True
        self.later("/dismiss/a")
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertIn("without a choice", out)

    def test_wait_fails_without_window(self):
        self.write("a.html", "a")
        self.server.window = False
        code, out = self.run_wait("a")
        self.assertEqual(code, 1)
        self.assertIn("Preview a is not on screen: the window did not open in time", out)

    def test_wait_fails_when_server_dies(self):
        self.write("a.html", "a")
        self.server.window = True

        def stop():
            time.sleep(0.3)
            self.server.stop()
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
        self.server.window = True
        code, out = self.run_wait("a")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("A choice from an earlier round was pending; showing it "
                                       "instead of a new round.\nChoice confirmed in preview "
                                       "`a`:\n"), out)
        self.assertIn("OLD", out)
        self.assertEqual(self.server.tabs, [])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))

    def test_wait_choice_already_delivered_by_hook(self):
        self.write("a.html", "a")
        self.server.window = True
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
        self.server.window = True
        self.later("/close/a")
        code, out = self.run_wait("a")
        self.assertEqual((code, out), (0, "Preview `a` closed without a choice reaching this "
                                          "waiter (answered in the chat or delivered with the "
                                          "user's message).\n"))


if __name__ == "__main__":
    unittest.main()
