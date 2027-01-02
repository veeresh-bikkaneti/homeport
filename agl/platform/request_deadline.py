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
    """Mix in before BaseHTTPRequestHandler. Read the body, then go on only if body_received() is true.

    A cut request still looks like a short one to the reader, so it is dropped here: not dispatched, not answered.
    """

    request_deadline = REQUEST_DEADLINE
    _late = _lock = None  # the deadline timer of the request being read, and the lock around the two flags
    _cut = _arrived = False

    def handle_one_request(self):
        self._cut = self._arrived = False
        self._lock = threading.Lock()
        self._late = threading.Timer(self.request_deadline, self._expire)
        self._late.daemon = True
        self._late.start()
        try:
            super().handle_one_request()
        except OSError:
            if not self._cut:
                raise
            self.close_connection = True
        finally:
            self._late.cancel()

    def _expire(self):
        with self._lock:
            if self._arrived:  # it got in first: a long reply must not be cut
                return
            self._cut = True
        _hang_up(self.connection)

    def parse_request(self):
        parsed = super().parse_request()
        if self._cut:
            self.close_connection = True
            return False
        return parsed

    def send_error(self, *args, **kwargs):
        if not self._cut:  # nothing can be sent once the connection is shut
            super().send_error(*args, **kwargs)

    def body_received(self):
        """True if the whole request arrived in time. The deadline no longer applies after this."""
        if self._late:
            with self._lock:
                self._arrived = not self._cut
            self._late.cancel()
        if self._cut:
            self.close_connection = True
        return not self._cut
