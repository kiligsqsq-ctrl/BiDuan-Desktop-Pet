"""Loopback-only ntfy-shaped fixture. Captures encrypted transport, never real data."""

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Condition, Thread
from urllib.parse import parse_qs, urlsplit


class Request(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_POST(self):
        topic = self.path[1:]
        n = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(n).decode("ascii")
        packet = {
            "id": secrets.token_hex(6),
            "topic": topic,
            "event": "message",
            "message": data,
        }
        obj = json.dumps(packet).encode()
        with self.server.state:
            self.server.sent.append(packet)
            self.server.state.notify_all()
        self.send_response(200)
        self.send_header("Content-Length", str(len(obj)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(obj)

    def do_GET(self):
        uri = urlsplit(self.path)
        topic = uri.path[1:].split("/")[0]
        query = parse_qs(uri.query)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Connection", "close")
        self.end_headers()
        cursor = query.get("since", ["all"])[0]
        with self.server.state:
            ix = next(
                (
                    i + 1
                    for i, item in enumerate(self.server.sent)
                    if item["id"] == cursor
                ),
                0,
            )

        def line(data):
            self.wfile.write(json.dumps(data).encode() + b"\n")
            self.wfile.flush()

        try:
            if "poll" not in query:
                line({"topic": topic, "event": "open"})
            while self.server.running:
                with self.server.state:
                    if ix == len(self.server.sent) and "poll" not in query:
                        self.server.state.wait(0.5)
                    packets = self.server.sent[ix:]
                    ix += len(packets)
                for packet in packets:
                    if packet["topic"] == topic:
                        line(packet)
                if "poll" in query:
                    break
        except (BrokenPipeError, ConnectionError, OSError):
            pass


class Relay(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Request)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.sent = []
        self.running = True
        self.state = Condition()
        Thread(target=self.serve_forever, daemon=True).start()

    def close(self):
        self.running = False
        with self.state:
            self.state.notify_all()
        self.shutdown()
        self.server_close()
