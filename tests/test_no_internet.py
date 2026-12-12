"""The no-internet guard: it refuses outside hosts before any packet, and lets this PC through."""

import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_internet  # noqa: E402
from no_internet import NetworkBlocked  # noqa: E402

DOCUMENTATION_IP = "203.0.113.5"  # TEST-NET-3: never routed, so a leak here would still go nowhere


class GuardRefusesOutsideHosts(unittest.TestCase):
    def test_connect_to_a_public_address_is_refused_before_any_packet(self):
        with no_internet.expected_block(), socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2)
            with self.assertRaises(NetworkBlocked) as caught:
                sock.connect((DOCUMENTATION_IP, 80))
        self.assertIn(DOCUMENTATION_IP, str(caught.exception))

    def test_a_dns_lookup_of_a_public_name_is_refused(self):
        with no_internet.expected_block():
            with self.assertRaises(NetworkBlocked):
                socket.getaddrinfo("huggingface.co", 443)

    def test_a_refusal_that_the_code_swallows_is_still_recorded(self):
        seen = len(no_internet.offences)
        with no_internet.expected_block(), socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.connect((DOCUMENTATION_IP, 443))
            except Exception:  # what a sloppy caller does
                pass
            message = no_internet.check_since(seen)
        self.assertIsNotNone(message)
        self.assertIn(DOCUMENTATION_IP, message)


class GuardLetsThisPcThrough(unittest.TestCase):
    def closed_port(self):
        """A loopback port that nothing listens on right now."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            return probe.getsockname()[1]

    # The OS answers a closed port with a refusal, or on some Windows setups a timeout. Either way it is
    # the OS talking, not the guard, which raises NetworkBlocked (a RuntimeError, so OSError misses it).
    def test_connect_to_loopback_reaches_the_os(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2)
            with self.assertRaises(OSError):
                sock.connect(("127.0.0.1", self.closed_port()))

    def test_connect_to_localhost_reaches_the_os(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(2)
            with self.assertRaises(OSError):
                sock.connect(("localhost", self.closed_port()))

    def test_loopback_names_resolve_without_a_refusal(self):
        self.assertTrue(socket.getaddrinfo("localhost", 80))
        self.assertEqual(no_internet.check_since(len(no_internet.offences)), None)


if __name__ == "__main__":
    unittest.main()
