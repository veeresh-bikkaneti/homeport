"""The no-internet guard: it refuses outside hosts, lets this PC through, and fails a test whose
code swallowed the refusal. The tests call the audit hook with stand-in sockets, so no real socket
is ever opened (the guard is the thing under test, and a test of it must not need the network)."""

import io
import os
import socket
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_internet  # noqa: E402
from no_internet import NetworkBlocked  # noqa: E402

PUBLIC_IP = "203.0.113.5"  # TEST-NET-3: documentation range, never routed
INET = types.SimpleNamespace(family=socket.AF_INET)


def connect(address, sock=INET):
    no_internet._audit("socket.connect", (sock, address))


class GuardRefusesOutsideHosts(unittest.TestCase):
    def test_connect_to_a_public_address_is_refused(self):
        with no_internet.expected_block():
            with self.assertRaises(NetworkBlocked) as caught:
                connect((PUBLIC_IP, 80))
        self.assertIn(PUBLIC_IP, str(caught.exception))

    def test_a_dns_lookup_of_a_public_name_is_refused(self):
        with no_internet.expected_block():
            with self.assertRaises(NetworkBlocked):
                no_internet._audit("socket.getaddrinfo", ("huggingface.co", 443, 0, 0, 0, 0))

    def test_a_refusal_that_the_code_swallows_is_still_recorded(self):
        seen = len(no_internet.offences)
        with no_internet.expected_block():
            try:
                connect((PUBLIC_IP, 443))
            except Exception:  # what a sloppy caller does
                pass
            message = no_internet.check_since(seen)
        self.assertIsNotNone(message)
        self.assertIn(PUBLIC_IP, message)


class GuardLetsThisPcThrough(unittest.TestCase):
    def assertQuiet(self, action):
        seen = len(no_internet.offences)
        action()
        self.assertIsNone(no_internet.check_since(seen))

    def test_loopback_addresses_pass(self):
        for address in ("127.0.0.1", "::1", "localhost", "::ffff:127.0.0.1"):
            with self.subTest(address=address):
                self.assertQuiet(lambda: connect((address, 8000)))

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "this Python has no Unix sockets")
    def test_a_unix_socket_passes(self):
        unix = types.SimpleNamespace(family=socket.AF_UNIX)
        self.assertQuiet(lambda: connect("/tmp/some.sock", sock=unix))

    def test_looking_up_localhost_or_an_ip_literal_passes(self):
        for name in ("localhost", "127.0.0.1", PUBLIC_IP):
            with self.subTest(name=name):
                self.assertQuiet(lambda: no_internet._audit("socket.getaddrinfo", (name, 80, 0, 0, 0, 0)))


class SwallowedRefusalFailsTheTest(unittest.TestCase):
    """The unittest hooks the guard installs: a test whose code caught the refusal still fails."""

    def run_inner(self, body):
        class Inner(unittest.TestCase):
            def test_it(self):
                body()

        result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Inner))
        no_internet.offences.clear()  # the offence was on purpose; the outer test must not inherit it
        return result

    def test_a_swallowed_refusal_fails_the_test(self):
        def sloppy():
            try:
                connect((PUBLIC_IP, 443))
            except Exception:
                pass

        result = self.run_inner(sloppy)
        self.assertFalse(result.wasSuccessful())
        self.assertIn("unmarked network use", result.failures[0][1])

    def test_a_loopback_only_test_passes(self):
        self.assertTrue(self.run_inner(lambda: connect(("127.0.0.1", 8000))).wasSuccessful())


if __name__ == "__main__":
    unittest.main()
