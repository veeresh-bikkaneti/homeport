"""The Homeport page server survives a stalled client and a crashing route (audit S7)."""

import email.message
import contextlib
import io
import unittest
from unittest import mock

from agl.platform import homeport_server as hs


def _handler():
    cls = hs.make_handler(handlers={}, assets={}, token="t", loopback_host=lambda host: True)
    h = cls.__new__(cls)
    h.command = "GET"
    h.path = "/"
    h.request_version = "HTTP/1.1"
    h.requestline = "GET / HTTP/1.1"
    h.client_address = ("127.0.0.1", 1)
    h.headers = email.message.Message()
    h.headers["Host"] = "127.0.0.1"
    h.rfile = io.BytesIO(b"")
    h.wfile = io.BytesIO()
    return cls, h


class TestStalledClient(unittest.TestCase):
    def test_handler_gives_up_on_a_silent_connection(self):
        cls, _ = _handler()
        self.assertEqual(cls.timeout, 30)


class TestRouteCrash(unittest.TestCase):
    def test_a_crashing_route_answers_500_with_no_detail(self):
        _, h = _handler()
        console = io.StringIO()
        with mock.patch.object(hs, "route", side_effect=RuntimeError("secret detail in C:/stack")):
            with contextlib.redirect_stderr(console):
                h._dispatch()
        raw = h.wfile.getvalue()
        self.assertIn("secret detail", console.getvalue())  # the operator sees the cause; the client does not
        self.assertIn(b" 500 ", raw.split(b"\r\n")[0])
        self.assertNotIn(b"secret detail", raw)
        self.assertNotIn(b"Traceback", raw)

    def test_a_healthy_route_still_answers_normally(self):
        _, h = _handler()
        with mock.patch.object(hs, "route", return_value=(200, {"Content-Length": "2"}, b"ok")):
            h._dispatch()
        self.assertIn(b" 200 ", h.wfile.getvalue().split(b"\r\n")[0])


if __name__ == "__main__":
    unittest.main()
