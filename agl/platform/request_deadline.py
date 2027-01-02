"""A deadline for reading one whole request, shared by the local servers. Standard library only.

A socket timeout restarts with every byte, so a client that trickles one now and then holds its thread for ever.
"""

import socket
import threading

REQUEST_DEADLINE = 30  # seconds for the whole request to arrive


def _hang_up(connection):
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already gone


class RequestDeadline:
    """Mix in before BaseHTTPRequestHandler, and call body_received() once the body is read."""

    request_deadline = REQUEST_DEADLINE
    _late = None  # the deadline timer of the request being read

    def handle_one_request(self):
        self._late = threading.Timer(self.request_deadline, _hang_up, (self.connection,))
        self._late.daemon = True
        self._late.start()
        try:
            super().handle_one_request()
        finally:
            self._late.cancel()

    def body_received(self):
        if self._late:  # the request is in: a long reply must not be cut
            self._late.cancel()
