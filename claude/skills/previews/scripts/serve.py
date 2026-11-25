"""Serves /tmp/previews at localhost:8765 and the preview window with a tab per topic.

`/` is the window (shell.html): a tab strip and one iframe per open tab. The server owns the
tabs (tabs.py), so it knows what is on screen and opens at most one window. `POST /show/<topic>`
opens or selects a tab and opens the window when none is connected; a choice, `/close` or
`/dismiss` closes the tab, and the window closes with its last tab. Closing the window dismisses
every tab still open.

Every written version of a preview is kept, and previews that mark variants with `data-variant`
get a choice bar (bar.html) that switches variants, lists versions and confirms the choice. A
preview page reloads when its own file changes.
At startup it records its pid in `.server.pid` (open.sh restarts a stale server), removes old
drafts, seen markers and temporary files, and moves undelivered choices into history.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import choices
import store
import tabs

URL = "http://localhost:8765/"
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
BAR = os.path.join(ASSETS, "bar.html")
SHELL = os.path.join(ASSETS, "shell.html")
OLD_VERSION = re.compile(r"\.history/([A-Za-z0-9_-]+)/(\d+)\.html")
POST_PATH = re.compile(r"/(show|close|dismiss|choice)/([A-Za-z0-9_-]+)")
# A page loaded inside the window is reloaded by the window's own stream, so only a page loaded
# on its own opens a stream; a browser allows few streams per host.
FOLLOW = ("<script>if(window.top===window)new EventSource('/events?page={page}&mtime={mtime}')"
          ".onmessage=()=>location.reload()</script>")
MONITOR = re.compile(r"(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)")
CONNECT_GRACE = 15  # Seconds a new window has to connect before a show may open another.
WINDOW_GRACE = 5  # Seconds a window may stay disconnected (a reload) before it counts as closed.
SETTLE = 1.0  # Seconds a preview must stay unchanged before it is saved as a version.
DAY = 24 * 3600  # Age at which drafts, seen markers and undelivered choices are cleaned up.
HOUR = 3600  # Age at which a temporary choice file is left over from a failed write.

lock = threading.Lock()
started = time.time()
shells = 0  # Shell pages holding their event stream, i.e. open windows.
window_opened = 0  # Time a window was last opened and has not connected yet.
restored_until = 0  # Until then a window open before a restart may still reconnect.
claimed = set()  # Windows already moved to the secondary monitor by a place() thread.
work = threading.Condition()  # Guards `running`.
running = 0  # Window streams and background tasks that may still change the tabs.


def begin():
    global running
    with work:
        running += 1


def end():
    global running
    with work:
        running -= 1
        work.notify_all()


def background(target):
    """Runs `target` in a daemon thread, counted in `running` from before it starts."""
    begin()

    def run():
        try:
            target()
        finally:
            end()

    threading.Thread(target=run, daemon=True).start()


def wait_idle(timeout):
    """Waits until no window stream or background task runs; returns False on timeout."""
    with work:
        return work.wait_for(lambda: running == 0, timeout)


def mtimes():
    """Returns {name: mtime} of every preview in the preview folder."""
    pages = {}
    for name in os.listdir(store.ROOT):
        if name.endswith(".html"):
            try:
                pages[name] = os.stat(os.path.join(store.ROOT, name)).st_mtime
            except FileNotFoundError:
                pass
    return pages


def mtime(name):
    """Returns the mtime of preview `name`, or None when it does not exist."""
    try:
        return os.stat(os.path.join(store.ROOT, name)).st_mtime
    except (FileNotFoundError, NotADirectoryError):
        return None


def windows():
    found = subprocess.run(["xdotool", "search", "--classname", "^localhost"],
                           capture_output=True, text=True)
    return set(found.stdout.split())


def place(before, x, y, w, h):
    """Moves the first window that was not in `before` and that no other place() claimed onto
    the monitor at x,y of size w,h once the window manager has placed it, retrying until it
    lands there."""
    win = None
    for _ in range(20):
        time.sleep(0.5)
        if win is None:
            with lock:
                new = sorted(windows() - before - claimed)
                if not new:
                    continue
                win = new[0]
                claimed.add(win)
        subprocess.run(["xdotool", "windowmove", win, str(x), str(y),
                        "windowsize", win, str(w), str(h)])
        time.sleep(0.3)
        geometry = subprocess.run(["xdotool", "getwindowgeometry", win],
                                  capture_output=True, text=True).stdout
        m = re.search(r"Position: (-?\d+),", geometry)
        if m and x <= int(m.group(1)) < x + w:
            return


def open_window():
    """Opens the preview window on the first non-primary monitor, or wherever Chrome likes."""
    monitors = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True)
    secondary = [line.split()[2] for line in monitors.stdout.splitlines()[1:]
                 if "*" not in line.split()[1]]
    m = MONITOR.fullmatch(secondary[0]) if secondary else None
    before = windows()
    subprocess.Popen(["google-chrome", f"--app={URL}"], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    if m:
        w, h, x, y = map(int, m.groups())
        # Chrome ignores --window-position when it is already running, so move the window.
        threading.Thread(target=place, args=(before, x, y, w, h), daemon=True).start()


def restore():
    """Counts the window as open for WINDOW_GRACE seconds when the server starts with open tabs,
    since a window left open reconnects to the new server by itself, and opens the window once
    that time passes with no window connected."""
    global restored_until
    if not tabs.load():
        restored_until = 0
        return
    restored_until = time.time() + WINDOW_GRACE

    def reopen():
        time.sleep(max(0, restored_until - time.time()))
        if tabs.load():
            ensure_window()

    background(reopen)


def window_open():
    """Whether a window shows the tabs or may still reconnect after a restart."""
    return shells > 0 or time.time() < restored_until


def ensure_window():
    """Opens the window unless one is connected, may reconnect or was just opened, or there is
    no display to open it on."""
    global window_opened
    if not os.environ.get("DISPLAY"):
        return
    with lock:
        if window_open() or time.time() - window_opened < CONNECT_GRACE:
            return
        window_opened = time.time()
    try:
        open_window()
    except OSError:
        # A missing tool must not break the server; the next show retries.
        with lock:
            window_opened = 0


def shell_gone():
    """Dismisses every tab opened before the window went away, unless a window connects within
    WINDOW_GRACE seconds (as after a reload)."""
    gone = time.time()
    time.sleep(WINDOW_GRACE)
    with lock:
        if shells:
            return
    for tab in tabs.load():
        if tab.get("since", 0) <= gone:
            tabs.dismiss(tab["topic"])


def watch():
    """Saves every written preview as a version once it settles."""
    saved = {}  # Preview name -> mtime last saved as a version.
    while True:
        time.sleep(0.5)
        for name, changed in mtimes().items():
            topic = name.removesuffix(".html")
            if saved.get(name) != changed and store.TOPIC.fullmatch(topic):
                with lock:
                    if store.snapshot(topic, SETTLE) is not None:
                        saved[name] = changed


def settled_version(topic):
    """Waits up to SETTLE seconds for preview `topic` to stop changing and returns its version,
    or None when it does not exist or is still being written."""
    deadline = time.time() + SETTLE
    while True:
        with lock:
            version = store.snapshot(topic, SETTLE)
        if version is not None or time.time() >= deadline or mtime(f"{topic}.html") is None:
            return version
        time.sleep(0.1)


def with_bar(body, name):
    """Returns page `body` with the choice bar when `name` is a preview or one of its saved
    versions; the bar shows itself only on pages that need it."""
    topic = name.removesuffix(".html")
    if name.endswith(".html") and store.TOPIC.fullmatch(topic):
        # A page served mid-write reloads once the file changes again: through its own stream
        # (FOLLOW) when opened on its own, through the window's stream when shown in a tab.
        version = settled_version(topic)
        current = True
    elif m := OLD_VERSION.fullmatch(name):
        topic, version = m.group(1), int(m.group(2))
        current = False
    else:
        return body
    saved = store.versions(topic)
    config = {"topic": topic, "version": version, "versions": saved,
              "current": current or bool(saved) and version == saved[-1]}
    with open(BAR, "rb") as f:
        bar = (f"<script>window.__preview={json.dumps(config)}</script>").encode() + f.read()
    end = body.lower().rfind(b"</body>")
    return body[:end] + bar + body[end:] if end >= 0 else body + bar


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=store.ROOT, **kwargs)

    def log_message(self, *args):
        pass

    def parse_request(self):
        """Rejects requests whose Host is not this server, so a site that rebinds its own name
        to 127.0.0.1 cannot read previews or post choices."""
        if not super().parse_request():
            return False
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"localhost:{port}", f"127.0.0.1:{port}"):
            self.send_error(403, "Unknown host")
            return False
        return True

    def send_body(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_page(self, body, name, served):
        body = with_bar(body, name) + FOLLOW.format(page=quote(name, safe=""),
                                                    mtime=served).encode()
        self.send_body(body, "text/html; charset=utf-8")

    def start_stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def events(self, name, served):
        """Streams `reload` once preview `name` differs from the version served at mtime
        `served`."""
        self.start_stream()
        try:
            while True:
                time.sleep(0.5)
                now = mtime(name)
                if now and str(now) != served:
                    self.wfile.write(b"data: reload\n\n")
                    self.wfile.flush()
                    return
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return

    def shell_events(self):
        """Streams `tabs` to the window whenever the open tabs change, `reload <topic>` when the
        preview of an open tab changes, and `close` whenever no tab is left. The window counts
        as open while it holds this stream, so the stream stays open after `close`: a window the
        browser refuses to close shows the next tab instead of a second window opening."""
        global shells, window_opened
        begin()
        with lock:
            shells += 1
            window_opened = 0
        try:
            self.start_stream()
            last = None
            seen = {}  # Topic of an open tab -> mtime of its preview when last loaded.
            while True:
                now = tabs.load()
                messages = [b"data: tabs\n\n"] if now != last else []
                if not now and now != last:
                    messages.append(b"data: close\n\n")
                current = {t["topic"]: mtime(f"{t['topic']}.html") for t in now}
                for topic, changed in current.items():
                    if topic in seen and changed and changed != seen[topic]:
                        messages.append(f"data: reload {topic}\n\n".encode())
                self.wfile.write(b"".join(messages) or b": ping\n\n")
                self.wfile.flush()
                last, seen = now, current
                time.sleep(0.5)
        except (BrokenPipeError, ConnectionResetError):
            return
        finally:
            with lock:
                shells -= 1
            background(shell_gone)
            end()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/events":
            query = parse_qs(url.query)
            if query.get("shell"):
                self.shell_events()
            else:
                self.events(query.get("page", [""])[0], query.get("mtime", [""])[0])
            return
        if url.path == "/":
            with open(SHELL, "rb") as f:
                self.send_body(f.read(), "text/html; charset=utf-8")
            return
        if url.path == "/state":
            state = {"tabs": tabs.load(), "window": window_open(), "started": started}
            self.send_body(json.dumps(state).encode(), "application/json")
            return
        path = self.translate_path(url.path)
        if path.endswith(".html") and os.path.isfile(path):
            with open(path, "rb") as f:
                self.send_page(f.read(), os.path.relpath(path, store.ROOT),
                               os.fstat(f.fileno()).st_mtime)
            return
        super().do_GET()

    def trusted(self):
        """Whether a POST comes from the server's own pages or from wait.py, so another web page
        cannot forge a choice or open tabs."""
        origin = self.headers.get("Origin")
        if origin is None:
            return self.headers.get("X-Preview") == "1"
        port = self.server.server_address[1]
        return origin in (f"http://localhost:{port}", f"http://127.0.0.1:{port}")

    def do_POST(self):
        m = POST_PATH.fullmatch(urlsplit(self.path).path)
        if not m:
            self.send_error(404)
            return
        if not self.trusted():
            self.send_error(403)
            return
        action, topic = m.groups()
        if action == "close":
            tabs.close(topic)
        elif action == "dismiss":
            if any(t["topic"] == topic for t in tabs.load()):
                tabs.dismiss(topic)
        elif not os.path.isfile(os.path.join(store.ROOT, f"{topic}.html")):
            self.send_error(404, f"No preview {topic}.html")
            return
        else:
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length < 0:
                    raise ValueError(length)
                data = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self.send_error(400, "Body must be JSON with a valid Content-Length")
                return
            if action == "show":
                self.show(topic, data)
            else:
                self.choose(topic, data)
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def show(self, topic, data):
        """Opens or selects the tab of `topic` and opens the window when none is connected."""
        project = data.get("project") if isinstance(data, dict) else None
        tabs.show(topic, project if isinstance(project, str) else "")
        ensure_window()

    def choose(self, topic, data):
        """Saves the choice of `topic` for its session and closes its tab."""
        if not isinstance(data, dict):
            data = {"data": data}
        if store.valid_version(topic, data.get("version")) is None:
            with lock:
                data["version"] = store.snapshot(topic)
        store.write_choice(topic, data)
        tabs.close(topic)


def cleanup(now):
    """Tidies the preview folder at startup.

    Removes `.draft/` and `.seen/` not touched for a day and `.choice-*` temporary files left
    for an hour, and moves pending `*.choice.json` not touched for a day into their topic's
    history, as if delivered, so no answer is lost.

    Args:
        now: The current time, in seconds since the epoch.
    """
    for name in os.listdir(store.ROOT):
        path = os.path.join(store.ROOT, name)
        topic = name.removesuffix(".choice.json")
        try:
            age = now - os.stat(path).st_mtime
            if name in (".draft", ".seen") and age > DAY:
                shutil.rmtree(path, ignore_errors=True)
            elif name.startswith(".choice-") and age > HOUR:
                os.remove(path)
            elif name.endswith(".choice.json") and age > DAY:
                if store.TOPIC.fullmatch(topic):
                    choices.deliver(topic)
                else:
                    os.remove(path)
        except OSError:
            pass


if __name__ == "__main__":
    os.makedirs(store.ROOT, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    # Written once the port is bound, so a server that failed to start leaves no pid behind.
    with open(os.path.join(store.ROOT, ".server.pid"), "w") as f:
        f.write(str(os.getpid()))
    cleanup(time.time())
    restore()
    threading.Thread(target=watch, daemon=True).start()
    server.serve_forever()
