# SPDX-License-Identifier: GPL-3.0-or-later
"""The radio on a web page. One thread talks to the radio; the page asks this small server how things are.

There is no sign-in, so it listens on this computer only unless told otherwise, and changes channels only with --control.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import queue
import threading
import time

from .protocol import RadioError
from .radio import STEPS

PAGE = Path(__file__).with_name("page.html")
REFRESH, RETRY = 10, 5


class Worker(threading.Thread):
    """Keeps the radio connected, and does what the page asks for, one thing at a time."""

    def __init__(self, open_radio):
        super().__init__(daemon=True)
        self.open_radio, self.jobs, self.ending = open_radio, queue.Queue(maxsize=1), threading.Event()
        self.view = {"connected": False, "message": "Connecting to the radio"}

    def show(self, connected, message="", radio=None):
        self.view = {"connected": connected, "message": message, **({"radio": radio.state.as_dict()} if radio else {})}

    def run(self):
        while not self.ending.is_set():
            try:
                with self.open_radio() as radio:
                    self.follow(radio)
            except (RadioError, OSError) as exc:
                self.show(False, str(exc))
            self.fail_waiting()
            self.ending.wait(RETRY)

    def follow(self, radio):
        asked = 0.0
        while not self.ending.is_set():
            if time.monotonic() - asked >= REFRESH:
                radio.refresh()
                asked = time.monotonic()
            self.show(True, radio=radio)
            try:
                work, answer = self.jobs.get_nowait()
            except queue.Empty:
                radio.listen(0.3)
                continue
            try:
                answer.put((True, "Zone %d, channel %d" % work(radio)))
            except (RadioError, ValueError) as exc:
                answer.put((False, str(exc)))
                if not isinstance(exc, ValueError):
                    radio.where()                    # still there? If not, this ends the connection and starts over

    def fail_waiting(self):
        try:
            self.jobs.get_nowait()[1].put((False, "The radio is not connected."))
        except queue.Empty:
            pass

    def ask(self, work, seconds=60):
        if not self.view["connected"]:
            return False, "The radio is not connected."
        answer = queue.Queue(maxsize=1)
        try:
            self.jobs.put_nowait((work, answer))
        except queue.Full:
            return False, "The change before is not done yet."
        try:
            return answer.get(timeout=seconds)
        except queue.Empty:
            return False, "The radio took too long. Look at its screen."


def change(data):
    """What the page asked for, as something to do with the radio."""
    move = data.get("move")
    if move == "go":
        return lambda radio: radio.go_to(data.get("zone"), data.get("channel"))
    if move in STEPS:
        return lambda radio: radio.step(move)
    raise ValueError("Unknown change.")


def handler(worker, control, hosts):
    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "xpr-remote", ""

        def reply(self, status, body, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                                ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                                ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def known_host(self):
            """Refuse other names for this computer, so another website cannot reach the page through your browser."""
            if hosts is None or (self.headers.get("Host") or "").lower() in hosts:
                return True
            self.reply(403, {"ok": False, "message": "Open this page by the address that xpr-remote printed."})
            return False

        def do_GET(self):
            if not self.known_host():
                return
            if self.path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/api/state":
                self.reply(200, dict(worker.view, control=control))
            else:
                self.reply(404, {"ok": False, "message": "Not found"})

        def do_POST(self):
            if not self.known_host():
                return
            size = int(self.headers.get("Content-Length") or 0) if (self.headers.get("Content-Length") or "0").isdigit() else 0
            if self.path != "/api/change" or not control:
                return self.reply(403, {"ok": False, "message": "Changing the channel is off. Start with --control to allow it."})
            # A page on another site cannot send this header without asking first, and that is never allowed.
            if self.headers.get("X-Requested-With") != "xpr-remote" or size > 1000:
                return self.reply(400, {"ok": False, "message": "Bad request"})
            try:
                data = json.loads(self.rfile.read(size))
                ok, message = worker.ask(change(data))
            except (ValueError, AttributeError):
                ok, message = False, "Unknown change."
            self.reply(200, {"ok": ok, "message": message})

        def log_message(self, *args):
            pass
    return Handler


def serve(open_radio, host="127.0.0.1", port=8755, control=False):
    worker = Worker(open_radio)
    names = {host, "localhost", "127.0.0.1"} if host != "0.0.0.0" else None
    server = ThreadingHTTPServer((host, port), handler(worker, control, names and {f"{n}:{port}" for n in names}))
    server.daemon_threads = True
    print(f"The radio is at http://{'this-computer' if names is None else host}:{port}  (Ctrl+C ends it)", flush=True)
    if host not in ("127.0.0.1", "localhost"):
        print("There is no sign-in: everyone on this network can " + ("see the radio and change its channel." if control else "see the radio."), flush=True)
    worker.start()
    try:
        server.serve_forever()
    finally:
        server.server_close()
        worker.ending.set()
        worker.join(timeout=20)              # so that the Bluetooth connection is closed properly
