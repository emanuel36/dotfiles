#!/usr/bin/env python3
"""UserPromptSubmit hook: hand the session the choices confirmed in its previews.

A choice belongs to the session that last wrote the preview or ran its waiter (see own.py);
previews with no owner recorded fall back to the session whose transcript names the file. A
delivered choice is deleted, so it is delivered once and never mistaken for a later round's
choice. stdout becomes context for the prompt.
"""

import json
import os
import sys

import store


def mentioned(transcript, topic):
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            return f"{store.ROOT}/{topic}.html" in f.read()
    except (OSError, TypeError):
        return False


def deliver(topic):
    """Deletes the pending choice of `topic` and returns the text to hand over."""
    path = os.path.join(store.ROOT, f"{topic}.choice.json")
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    os.remove(path)
    try:
        dismissed = json.loads(text).get("dismissed") is True
    except (ValueError, AttributeError):
        dismissed = False
    if dismissed:
        return f"Preview `{topic}` was closed without a choice; ask in the chat what to do with it."
    return f"Choice confirmed in preview `{topic}`:\n{text}"


def main():
    hook = json.load(sys.stdin)
    session, transcript = hook.get("session_id"), hook.get("transcript_path")
    if not session or not os.path.isdir(store.ROOT):
        return
    delivered = []
    for name in sorted(os.listdir(store.ROOT)):
        topic = name.removesuffix(".choice.json")
        if not name.endswith(".choice.json") or not store.TOPIC.fullmatch(topic):
            continue
        owner = store.owner(topic)
        if owner != session and (owner or not mentioned(transcript, topic)):
            continue
        try:
            delivered.append(deliver(topic))
        except OSError:
            continue
    if delivered:
        print("\n\n".join(delivered))


if __name__ == "__main__":
    main()
