#!/usr/bin/env python3
"""Shows a preview topic in the window and blocks until the user answers it.

Run in the background by a Claude session: when it exits, the session is woken with its
stdout, which is the choice text. A choice an earlier round left pending is printed at once,
without showing the preview again. Usage: wait.py <topic>
"""

import json
import os
import sys
import time
import urllib.request

import choices
import store

BASE_URL = f"http://localhost:{os.environ.get('PREVIEWS_PORT', '8765')}"
POLL = 0.5
SHOW_TIMEOUT = 10
DEAD_AFTER = 15
EARLIER = "A choice from an earlier round was pending; showing it instead of a new round."


def _call(base_url, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base_url + path, data=data, headers={"X-Preview": "1"},
                                     method="POST" if body is not None else "GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read() or b"null")


def _state(base_url):
    return _call(base_url, "/state")


def _fail(topic, reason):
    print(f"Preview {topic} is not on screen: {reason}")
    return 1


def wait(topic, base_url):
    """Shows `topic`, blocks until it is answered and prints the result. Returns the exit code."""
    if not store.TOPIC.fullmatch(topic):
        return _fail(topic, "a topic has only letters, digits, `-` and `_`")
    project = os.path.basename(os.getcwd())
    # A choice left pending by an earlier round is a real answer whose waiter is gone: hand it
    # over instead of showing a round the user has already answered.
    try:
        print(f"{EARLIER}\n{choices.deliver(topic)}")
        return 0
    except FileNotFoundError:
        pass
    try:
        _call(base_url, f"/show/{topic}", {"project": project})
    except Exception as error:
        return _fail(topic, f"the server refused it ({error})")
    deadline = time.time() + SHOW_TIMEOUT
    while True:
        try:
            state = _state(base_url)
        except Exception as error:
            return _fail(topic, f"the server did not answer ({error})")
        if state.get("window") and any(t["topic"] == topic for t in state.get("tabs", [])):
            break
        if time.time() >= deadline:
            return _fail(topic, "the window did not open in time")
        time.sleep(POLL)
    choice = os.path.join(store.ROOT, f"{topic}.choice.json")
    failing_since = None
    while True:
        if os.path.exists(choice):
            try:
                print(choices.deliver(topic))
            except FileNotFoundError:
                # The UserPromptSubmit hook moved it first and handed it to the session.
                print(f"Choice for preview `{topic}` was already delivered with the user's "
                      "message.")
            return 0
        try:
            state = _state(base_url)
            failing_since = None
        except Exception:
            failing_since = failing_since or time.time()
            if time.time() - failing_since >= DEAD_AFTER:
                return _fail(topic, "the server stopped answering")
            state = None
        if state is not None and not any(t["topic"] == topic for t in state.get("tabs", [])):
            if os.path.exists(choice):
                continue
            print(f"Preview `{topic}` closed without a choice reaching this waiter (answered in "
                  "the chat or delivered with the user's message).")
            return 0
        time.sleep(POLL)


def main():
    if len(sys.argv) != 2:
        print("usage: wait.py <topic>", file=sys.stderr)
        return 2
    return wait(sys.argv[1], BASE_URL)


if __name__ == "__main__":
    sys.exit(main())
