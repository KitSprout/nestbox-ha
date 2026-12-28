#!/usr/bin/env python3
"""A stand-in for Home Assistant behind the Supervisor's socket, for tools/test-ha-bridge.sh.

    fake-ha.py SOCKET STATEDIR

Serves on a unix socket what the app's link to Home Assistant uses: the REST API under /core/api/ (states, events,
config, the integrations it can set up, and nestbox/state as an integration would), the WebSocket, and the Supervisor's
/addons/self/info and /discovery. The test steers it through files in STATEDIR, each read at every request:

    code         the answer to POST nestbox/state (default 404)
    delay        seconds before that answer
    too_old      with any text, that answer says that the integration is too old for the app
    asked        a JSON list of requests that answer holds (default none)
    core         Home Assistant's state in its config (default RUNNING)
    self         the JSON of /addons/self/info; without it the answer is 403
    handlers     the integrations Home Assistant can set up, one per line (default nestbox)
    states       at the start: ids of states that already exist, one per line
    drop         closes the open WebSockets, and is removed
    send         events to fire, one {"event", "data"} on each line; removed when all have a subscriber and are sent

and reads what happened: `log` has one line "METHOD PATH" for each request, `requests` the same requests as JSON lines
with the answer's code and the body, `states.json` the states as they are now.

Python's standard library only.
"""

import base64
import hashlib
import json
import os
import pathlib
import socketserver
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler

SOCKET, DIR = sys.argv[1], pathlib.Path(sys.argv[2])
LOCK = threading.Lock()
STATES = {}
MESSAGES = {}


def setting(name, default):
    """What a file of the test says now."""
    try:
        return (DIR / name).read_text().strip() or default
    except FileNotFoundError:
        return default


def record(method, path, code, body):
    """Note one request; the caller holds the lock."""
    with (DIR / "requests").open("a") as f:
        f.write(json.dumps({"method": method, "path": path, "code": code, "body": body}) + "\n")
    with (DIR / "log").open("a") as f:
        f.write(f"{method} {path}\n")


def save_states():
    """Show the states as they are now; the caller holds the lock."""
    new = DIR / "states.json.new"
    new.write_text(json.dumps(STATES))
    new.replace(DIR / "states.json")


class Handler(BaseHTTPRequestHandler):
    """One connection."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        """Nothing on the terminal: a unix socket's peer has no address to show."""

    def answer(self, code, value, body=None):
        """Note the request before its answer, so that whoever got the answer finds it in the log."""
        with LOCK:
            record(self.command, self.path, code, body)
        self.send(code, value)

    def send(self, code, value):
        data = json.dumps(value).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def body(self):
        """The request's body as JSON; text that is none is given as it is."""
        text = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        try:
            return json.loads(text) if text else None
        except ValueError:
            return text

    def do_GET(self):
        if self.path == "/addons/self/info":
            info = setting("self", "")
            if info:
                self.answer(200, {"result": "ok", "data": json.loads(info)})
            else:
                self.answer(403, {"result": "error"})
        elif self.path == "/core/websocket":
            self.websocket()
        elif self.path == "/core/api/":
            self.answer(200, {"message": "API running."})
        elif self.path == "/core/api/config":
            self.answer(200, {"state": setting("core", "RUNNING")})
        elif self.path == "/core/api/config/config_entries/flow_handlers":
            self.answer(200, ["mqtt", *setting("handlers", "nestbox").split()])
        elif self.path == "/core/api/states":
            with LOCK:
                states = list(STATES.values())
            self.answer(200, states)
        else:
            self.answer(404, {"message": "Not found"})

    def do_POST(self):
        body = self.body()
        if self.path == "/core/api/nestbox/state":
            code = int(setting("code", "404"))
            time.sleep(float(setting("delay", "0")))
            ok = {"version": "0.4.1", "protocol": 1, "too_old": bool(setting("too_old", ""))}
            asked = setting("asked", "")
            if asked:
                ok["requests"] = json.loads(asked)
            self.answer(code, ok if code == 200 else {"message": "stand-in"}, body)
        elif self.path.startswith("/core/api/states/"):
            entity = self.path.rsplit("/", 1)[1]
            with LOCK:
                code = 200 if entity in STATES else 201
                STATES[entity] = {"entity_id": entity, **body}
                save_states()
            self.answer(code, STATES[entity], body)
        elif self.path == "/discovery":
            # The same message again keeps its uuid.
            with LOCK:
                uuid = MESSAGES.setdefault(json.dumps(body, sort_keys=True), hashlib.md5(os.urandom(8)).hexdigest())
            self.answer(200, {"result": "ok", "data": {"uuid": uuid}}, body)
        elif self.path.startswith("/core/api/events/"):
            self.answer(200, {"message": "fired"}, body)
        else:
            self.answer(404, {"message": "Not found"}, body)

    def do_DELETE(self):
        if self.path.startswith("/discovery/"):
            uuid = self.path.rsplit("/", 1)[1]
            with LOCK:
                held = [k for k, v in MESSAGES.items() if v == uuid]
                for k in held:
                    del MESSAGES[k]
            self.answer(200 if held else 404, {"result": "ok" if held else "error"})
            return
        entity = self.path.rsplit("/", 1)[1]
        with LOCK:
            known = self.path.startswith("/core/api/states/") and STATES.pop(entity, None) is not None
            save_states()
        self.answer(200 if known else 404, {"message": "removed" if known else "Not found"})

    # The WebSocket: enough of RFC 6455 for short texts, and of Home Assistant's API for a login and a subscription.

    def websocket(self):
        key = self.headers.get("Sec-WebSocket-Key", "") + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        with LOCK:
            record("GET", self.path, 101, None)
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
        self.end_headers()
        self.close_connection = True
        self.writing = threading.Lock()
        self.subscribed = {}
        with LOCK:
            OPEN.add(self)
        try:
            self.say({"type": "auth_required", "ha_version": "stand-in"})
            while True:
                kind, data = self.frame()
                if kind == 8:
                    break
                if kind == 9:
                    self.write_frame(10, data)
                elif kind == 1:
                    message = json.loads(data)
                    if message["type"] == "auth":
                        self.say({"type": "auth_ok", "ha_version": "stand-in"})
                    else:
                        self.say({"id": message["id"], "type": "result", "success": True, "result": None})
                        self.subscribed[message.get("event_type")] = message["id"]
        except (OSError, EOFError):
            pass
        finally:
            with LOCK:
                OPEN.discard(self)

    def exactly(self, n):
        data = self.rfile.read(n)
        if len(data) < n:
            raise EOFError
        return data

    def frame(self):
        first, second = self.exactly(2)
        size = second & 127
        if size == 126:
            size = struct.unpack("!H", self.exactly(2))[0]
        elif size == 127:
            size = struct.unpack("!Q", self.exactly(8))[0]
        mask = self.exactly(4) if second & 128 else bytes(4)
        return first & 15, bytes(b ^ mask[i % 4] for i, b in enumerate(self.exactly(size)))

    def write_frame(self, kind, data):
        head = bytes([128 | kind])
        if len(data) < 126:
            head += bytes([len(data)])
        elif len(data) < 65536:
            head += bytes([126]) + struct.pack("!H", len(data))
        else:
            head += bytes([127]) + struct.pack("!Q", len(data))
        with self.writing:
            self.wfile.write(head + data)
            self.wfile.flush()

    def say(self, message):
        # Without spaces, as Home Assistant writes it.
        self.write_frame(1, json.dumps(message, separators=(",", ":")).encode())


OPEN = set()


def fire():
    """Send the events the test asks for, all at once, when each has a subscriber."""
    try:
        events = [json.loads(line) for line in (DIR / "send").read_text().splitlines()]
    except FileNotFoundError:
        return
    with LOCK:
        handlers = list(OPEN)
    if not all(any(e["event"] in h.subscribed for h in handlers) for e in events):
        return
    # Removed first: an event is never sent twice, whatever happens to a connection.
    (DIR / "send").unlink()
    for n, e in enumerate(events):
        for h in handlers:
            if e["event"] in h.subscribed:
                h.say({"type": "event", "event": {
                    "event_type": e["event"], "data": e["data"], "origin": "LOCAL",
                    "time_fired": "2026-12-20T09:30:00+00:00",
                    "context": {"id": f"c{n}", "parent_id": None, "user_id": "u1"},
                }, "id": h.subscribed[e["event"]]})


def watch():
    """Fire events and close the open WebSockets when the test asks for it."""
    while True:
        time.sleep(0.1)
        try:
            fire()
        except OSError:
            pass
        if (DIR / "drop").exists():
            (DIR / "drop").unlink()
            with LOCK:
                handlers = list(OPEN)
            for handler in handlers:
                try:
                    handler.connection.shutdown(2)
                except OSError:
                    pass


class Server(socketserver.ThreadingUnixStreamServer):
    """The app sends many requests at once when it stops."""

    daemon_threads = True
    request_queue_size = 128


for line in setting("states", "").split():
    STATES[line] = {"entity_id": line, "state": "old", "attributes": {}}
save_states()
(DIR / "log").touch()
(DIR / "requests").touch()
threading.Thread(target=watch, daemon=True).start()
with Server(SOCKET, Handler) as server:
    # The app's container connects as another user.
    os.chmod(SOCKET, 0o777)
    server.serve_forever()
