"""A trickled request is closed on the pass-through and the memory server; a long reply is not cut."""

import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agl.core import relay_trim
from agl.platform import memory_server, relay_server

HEAD = b"GET /api/ps HTTP/1.1\r\nHost: 127.0.0.1\r\n"


class SlowReply(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"first ")
        self.wfile.flush()
        time.sleep(1.5)  # three deadlines long
        self.wfile.write(b"last")


def started(case, server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    return server.server_address[1]


def relay(case, upstream_port):
    server, port = relay_server.serve(0, f"http://127.0.0.1:{upstream_port}", 4096, trim=None, patch_show=None,
                                      chat_paths=(), loopback_host=relay_trim.loopback_host, log=lambda *a: None)
    server.RequestHandlerClass.request_deadline = 0.5
    case.addCleanup(server.server_close)
    case.addCleanup(server.shutdown)
    return port


def answer(port, sent):
    with socket.create_connection(("127.0.0.1", port), timeout=10) as client:
        client.sendall(sent)
        client.settimeout(5)
        got = b""
        try:
            while chunk := client.recv(4096):
                got += chunk
        except ConnectionError:
            pass  # reset: also closed
        return got


class TestRequestDeadline(unittest.TestCase):
    def test_the_relay_cuts_off_trickled_headers_and_bodies(self):
        port = relay(self, 9)
        self.assertEqual(answer(port, HEAD), b"")
        body = b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n{"
        begun = time.monotonic()
        answer(port, body)
        self.assertLess(time.monotonic() - begun, 4)

    def test_the_relay_does_not_cut_a_long_streamed_reply(self):
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), SlowReply)
        got = answer(relay(self, started(self, upstream)), HEAD + b"\r\n")
        self.assertIn(b"first last", got)

    def test_the_memory_server_cuts_off_trickled_headers(self):
        server = memory_server.bind("127.0.0.1", 0, None)
        server.RequestHandlerClass.request_deadline = 0.5
        self.assertEqual(answer(started(self, server), HEAD), b"")
