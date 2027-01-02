"""A trickled request is closed on the pass-through and the memory server; a long reply is not cut."""

import contextlib
import io
import socket
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from agl.core import relay_trim
from agl.platform import homeport_server, memory_server, relay_server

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


POST = b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1\r\n"
CUT_REQUESTS = (POST, POST + b"Content-Length: 50\r\n\r\n{")  # cut in the headers, then in the body


class TestCutRequestIsDropped(unittest.TestCase):
    """The cut request is not handled, and nothing is printed."""

    def check(self, port, dispatched):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            for sent in CUT_REQUESTS:
                with self.subTest(sent=sent):
                    self.assertEqual(answer(port, sent), b"")
            time.sleep(0.5)  # let the handler threads finish
        self.assertEqual(dispatched, [])
        self.assertEqual(errors.getvalue(), "")

    def routed(self, module):
        seen = []
        patcher = mock.patch.object(module, "route", lambda *a, **k: seen.append(a) or (200, {}, b"ok"))
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen

    def serve(self, server):
        server.RequestHandlerClass.request_deadline = 0.5
        return started(self, server)

    def test_the_relay(self):
        seen = []

        class Upstream(SlowReply):
            def do_POST(self):
                seen.append(self.path)

        upstream = started(self, ThreadingHTTPServer(("127.0.0.1", 0), Upstream))
        self.check(relay(self, upstream), seen)

    def test_the_memory_server(self):
        seen = self.routed(memory_server)
        self.check(self.serve(memory_server.bind("127.0.0.1", 0, None)), seen)

    def test_the_homeport_server(self):
        seen = self.routed(homeport_server)
        handler = homeport_server.make_handler(handlers={}, assets={}, token="t", loopback_host=relay_trim.loopback_host)
        self.check(self.serve(ThreadingHTTPServer(("127.0.0.1", 0), handler)), seen)
