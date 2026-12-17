"""Part 2 run 2026-12-14, check 7.1: with `python -m http.server 11436` running, Homeport still started on
11436. On Windows a 127.0.0.1 bind succeeds over a port another program holds on all interfaces, so the
scan now asks the port first. These tests hold a real loopback listener in this process; nothing else runs."""
import socket
import unittest
from unittest import mock

from agl.platform import homeport_server, port_probe, relay_server


def _listener():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    return sock, sock.getsockname()[1]


def _free_port():
    sock, port = _listener()
    sock.close()
    return port


class PortProbeTests(unittest.TestCase):
    def test_a_listening_port_answers_and_a_closed_one_does_not(self):
        sock, port = _listener()
        try:
            self.assertTrue(port_probe.answers("127.0.0.1", port))
        finally:
            sock.close()
        self.assertFalse(port_probe.answers("127.0.0.1", _free_port()))

    def test_the_homeport_scan_skips_a_port_that_answers(self):
        sock, port = _listener()
        try:
            with self.assertRaises(OSError):
                homeport_server._LoopbackServer(("127.0.0.1", port), homeport_server.BaseHTTPRequestHandler)
        finally:
            sock.close()

    def test_the_relay_skips_a_port_that_answers(self):
        sock, port = _listener()
        try:
            with self.assertRaises(OSError):
                relay_server._Server(("127.0.0.1", port), relay_server.BaseHTTPRequestHandler)
        finally:
            sock.close()

    def test_a_port_that_answers_is_refused_even_when_the_bind_would_work(self):
        # What Windows does: the bind itself succeeds, so only the probe can say the port is busy.
        port = _free_port()
        with mock.patch.object(port_probe, "answers", return_value=True):
            with self.assertRaises(OSError):
                homeport_server._LoopbackServer(("127.0.0.1", port), homeport_server.BaseHTTPRequestHandler)
            with self.assertRaises(OSError):
                relay_server._Server(("127.0.0.1", port), relay_server.BaseHTTPRequestHandler)

    def test_a_free_port_still_binds(self):
        server = homeport_server._LoopbackServer(("127.0.0.1", 0), homeport_server.BaseHTTPRequestHandler)
        server.server_close()


if __name__ == "__main__":
    unittest.main()
