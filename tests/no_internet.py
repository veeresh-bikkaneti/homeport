"""No test reaches another machine. Importing this module installs the guard for the rest of the run.

A connect to any host except this PC (loopback, localhost, or a Unix socket) is refused before a packet
leaves, and a DNS lookup of a name that is not local is refused too. The code under test often swallows
such errors, so the test that tried is failed as well. Fake the call instead.
"""

import contextlib
import functools
import ipaddress
import os
import socket
import sys
import traceback
import unittest

import data_home  # noqa: F401  (a test's data folder is guarded wherever the network is)

offences = []
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class NetworkBlocked(RuntimeError):
    """An unmarked test tried to reach a host that is not this PC."""


def _host_text(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    return host if isinstance(host, str) else None


def _is_local(host):
    text = _host_text(host)
    if text is None:
        return False
    if text.lower() == "localhost":
        return True
    try:
        address = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_loopback


def _is_ip_literal(host):
    try:
        ipaddress.ip_address(_host_text(host) or "")
    except ValueError:
        return False
    return True


def _audit(event, args):
    if event == "socket.connect":
        sock, address = args[0], args[1]
        if getattr(sock, "family", None) == getattr(socket, "AF_UNIX", None):
            return
        host = address[0] if isinstance(address, tuple) and address else address
        if _is_local(host):
            return
        what = f"socket.connect to {host!r}"
    elif event == "socket.getaddrinfo":
        host = args[0]
        if host is None or _is_local(host) or _is_ip_literal(host):
            return
        what = f"DNS lookup of {host!r}"
    else:
        return
    ours = [f for f in traceback.extract_stack() if f.filename.startswith(_REPO)]
    what += " from " + " > ".join(f"{os.path.relpath(f.filename, _REPO)}:{f.lineno}" for f in ours[-4:])
    offences.append(what)
    raise NetworkBlocked(f"{what} (fake the call; a test must not reach the internet)")


@contextlib.contextmanager
def expected_block():
    """For a test of the guard itself: the offence it causes on purpose is not a leak."""
    seen = len(offences)
    try:
        yield
    finally:
        del offences[seen:]


def fake_catalog(case):
    """Stand-ins for the two catalog hosts the app reads, for the rest of one test. The Ollama registry gives
    no sizes, and the Hugging Face API answers "unknown" with no files, which is what an offline run always got.
    Tests that need a specific answer patch the model_wizard or pick function above these, so theirs still wins."""
    from unittest import mock
    case.enterContext(mock.patch("agl.platform.download_size._get_json", return_value=None))
    case.enterContext(mock.patch("agl.platform.hub._hf_api_model", return_value=("unknown", None)))
    case.enterContext(mock.patch("agl.platform.hub.hf_tree_files", return_value=[]))


def check_since(seen):
    """Return the offences recorded after index `seen`, as one message, or None."""
    new = offences[seen:]
    return "unmarked network use: " + "; ".join(new) if new else None


def _wrap(name):
    original = getattr(unittest.TestCase, name)

    @functools.wraps(original)
    def inner(case, *args, **kwargs):
        seen = len(offences)
        result = original(case, *args, **kwargs)
        message = check_since(seen)
        if message:
            case.fail(message)
        return result
    return inner


def _install():
    sys.addaudithook(_audit)
    for name in ("_callSetUp", "_callTestMethod", "_callTearDown"):
        setattr(unittest.TestCase, name, _wrap(name))


_install()
