"""The terminal deck reports the pass-through of the Homeport that is running (#332)."""
import types
import unittest
from unittest import mock

from agl.app import homeport_cli


class DeckPassThrough(unittest.TestCase):
    def snapshot_drawn(self, state, alive=True):
        host = types.SimpleNamespace(state=lambda: state,
                                     life=types.SimpleNamespace(pid_alive=lambda pid: alive))
        seen = {}

        def extras(ports, host, snap, project, port):
            seen.update(snap=snap, port=port)
            return snap

        with mock.patch.object(homeport_cli.serve_app, "snapshot", return_value={}), \
                mock.patch.object(homeport_cli.homeport_facts, "extras", extras), \
                mock.patch.object(homeport_cli.homeport_view, "build", lambda snap: snap):
            homeport_cli._frame(None, host, types.SimpleNamespace(project=None, drawer=None),
                                lambda *a, **k: [], True, "")
        return seen

    def test_shows_the_running_homeports_pass_through(self):
        seen = self.snapshot_drawn({"pid": 7, "pass_port": 11437})
        self.assertEqual((seen["snap"].get("pass_port"), seen["port"]), (11437, 11437))

    def test_says_nothing_when_no_homeport_is_running(self):
        for state, alive in (({}, True), ({"pid": 7, "pass_port": 11437}, False)):
            with self.subTest(state=state):
                seen = self.snapshot_drawn(state, alive)
                self.assertNotIn("pass_port", seen["snap"])


if __name__ == "__main__":
    unittest.main()
