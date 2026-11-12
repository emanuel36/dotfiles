"""Open tabs of the preview window, kept in `.tabs.json` under the preview folder."""

import json
import os
import tempfile
import threading
import time

import store

_lock = threading.Lock()


def _path():
    return os.path.join(store.ROOT, ".tabs.json")


def _read():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [t for t in data if isinstance(t, dict) and isinstance(t.get("topic"), str)]


def _write(items):
    os.makedirs(store.ROOT, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=store.ROOT, prefix=".tabs-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(items, f)
        os.replace(tmp, _path())
    except BaseException:
        os.unlink(tmp)
        raise


def load():
    """Returns the open tabs as `{"topic", "project", "since"}` dicts, in opening order."""
    with _lock:
        return _read()


def show(topic, project):
    """Opens the tab of `topic`, or moves it last, so it is the selected one."""
    with _lock:
        items = [t for t in _read() if t["topic"] != topic]
        items.append({"topic": topic, "project": project, "since": time.time()})
        _write(items)


def close(topic):
    """Closes the tab of `topic` and returns True when it was open."""
    with _lock:
        items = _read()
        kept = [t for t in items if t["topic"] != topic]
        if len(kept) == len(items):
            return False
        _write(kept)
        return True


def dismiss(topic):
    """Records that the tab of `topic` was closed without a choice, then closes it.

    The record comes first, so a waiter never sees the tab gone with no choice. A choice already
    pending for the topic is left as it is.
    """
    store.write_choice(topic, {"dismissed": True}, replace=False)
    close(topic)
