"""A small HTTP server that stands in for the preview window's server in tests.

It implements `GET /state` and `POST /show|choice|close|dismiss/<topic>` with the same file
effects as the real server: a choice or dismissal is written to `<root>/<topic>.choice.json`
and the topic's tab is removed.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import store


class FakeServer:
    """Serves the preview API for the previews in `root`.

    Attributes:
        port: TCP port on 127.0.0.1, valid after `start()`.
        tabs: Open tabs, each a dict with `topic` and `project`.
        window: Whether `/state` reports the window as open.
    """

    def __init__(self, root):
        self.root = root
        self.tabs = []
        self.window = False
        self.port = None
        self._server = None
        self._lock = threading.Lock()

    def _close_tab(self, topic):
        with self._lock:
            self.tabs[:] = [t for t in self.tabs if t["topic"] != topic]

    def _handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, status, body=None):
                data = json.dumps(body).encode() if body is not None else b""
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path != "/state":
                    return self._reply(404)
                with fake._lock:
                    state = {"window": fake.window, "tabs": list(fake.tabs)}
                self._reply(200, state)

            def do_POST(self):
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                    raw = self.rfile.read(length)
                    body = json.loads(raw) if raw else {}
                except ValueError:
                    return self._reply(400)
                action, _, topic = self.path.lstrip("/").partition("/")
                if action not in ("show", "choice", "close", "dismiss") \
                        or not store.TOPIC.fullmatch(topic):
                    return self._reply(404)
                if action == "show":
                    if not os.path.exists(os.path.join(fake.root, f"{topic}.html")):
                        return self._reply(404)
                    with fake._lock:
                        fake.tabs[:] = [t for t in fake.tabs if t["topic"] != topic]
                        fake.tabs.append({"topic": topic, "project": body.get("project", "")})
                elif action == "choice":
                    store.write_choice(topic, body)
                    fake._close_tab(topic)
                elif action == "dismiss":
                    store.write_choice(topic, {"dismissed": True}, replace=False)
                    fake._close_tab(topic)
                else:
                    fake._close_tab(topic)
                self._reply(200)

        return Handler

    def start(self):
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, args=(0.05,), daemon=True).start()

    def stop(self):
        """Stops the server; safe to call more than once."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
