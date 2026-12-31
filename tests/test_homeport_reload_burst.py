"""A page reload asks for dozens of files at once. None of those connections may be turned away."""

import socket
import unittest
from http.server import BaseHTTPRequestHandler

from agl.platform import homeport_server as hs


class TestReloadBurst(unittest.TestCase):
    def test_a_burst_of_connections_waits_in_line_before_any_is_accepted(self):
        # Never serve: this is the worst moment, when the accept loop has not got to them yet.
        server = hs._LoopbackServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        self.addCleanup(server.server_close)
        clients = []
        self.addCleanup(lambda: [client.close() for client in clients])
        for number in range(1, 41):
            try:
                clients.append(socket.create_connection(server.server_address, timeout=1))
            except OSError as exc:
                self.fail(f"connection {number} of 40 was turned away: {exc}")


if __name__ == "__main__":
    unittest.main()
