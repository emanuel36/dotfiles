"""Layout of /tmp/previews shared by the preview server and hooks.

`<topic>.html` is the current preview and `<topic>.choice.json` a choice not yet delivered.
`.owners/<topic>` names the session that last wrote the preview or ran its waiter.
"""

import json
import os
import re
import tempfile

ROOT = os.environ.get("PREVIEWS_ROOT", "/tmp/previews")
TOPIC = re.compile(r"[A-Za-z0-9_-]+")


def write_choice(topic, data, replace=True):
    """Writes `data` as the pending choice of `topic` in one step, so a reader never sees it
    half written. With `replace` False a pending choice is kept; returns whether it was written.
    """
    path = os.path.join(ROOT, f"{topic}.choice.json")
    fd, tmp = tempfile.mkstemp(dir=ROOT, prefix=".choice-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        if replace:
            os.replace(tmp, path)
            return True
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False
        return True
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def owner(topic):
    """Returns the id of the session that last wrote or waited on preview `topic`, or None."""
    try:
        with open(os.path.join(ROOT, ".owners", topic)) as f:
            return f.read().strip() or None
    except OSError:
        return None


def set_owner(topic, session):
    os.makedirs(os.path.join(ROOT, ".owners"), exist_ok=True)
    with open(os.path.join(ROOT, ".owners", topic), "w") as f:
        f.write(session)
