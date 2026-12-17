"""Is something already serving on a loopback port?

Windows lets a socket bind 127.0.0.1:N while another program holds the same port on all interfaces
(0.0.0.0 or ::), when both run as the same user, even with SO_EXCLUSIVEADDRUSE. The bind succeeds, so
a port scan that only tries to bind would take a busy port. Asking the port first closes that gap.
"""
import errno
import socket

PROBE_SECONDS = 0.3


def answers(host, port, timeout=PROBE_SECONDS):
    """True when a TCP connect to (host, port) succeeds, so some program is already listening there."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def refuse_if_taken(address):
    """Raise the same OSError a failed bind raises when address, a (host, port) pair, already answers.
    Port 0 (let the OS pick) and a missing address never answer."""
    if not address or not address[1]:
        return
    host, port = address[:2]
    if answers(host, port):
        raise OSError(errno.EADDRINUSE, f"port {port} is already in use")
