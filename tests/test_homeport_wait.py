"""The wait for a new Homeport: a generous upper bound, cut short when the started process has died (#318)."""
import unittest

from agl.app import homeport_life as app_life


class Life:
    """Just enough of the ports for ensure(): the state file shows up after `ready_after` seconds, or never."""

    def __init__(self, ready_after=None, alive=True):
        self.ready_after, self.alive, self.clock = ready_after, alive, 0.0

    def sleep(self, seconds):
        self.clock += seconds

    def read_state(self):
        if self.ready_after is not None and self.clock >= self.ready_after:
            return {"page_port": 1, "pid": 7}
        return None

    def cannot_start(self):
        return None

    def start_log_path(self):
        return None

    def spawn(self, args):
        return 7

    def pid_alive(self, pid):
        return self.alive

    def merge_state(self, patch):
        return None

    def healthy(self, port):
        return True

    def page_url(self, port):
        return f"http://127.0.0.1:{port}/"


def start(life):
    lines = []
    url = app_life.ensure(life, open_browser=lambda u: None, sleep=life.sleep, out=lines.append)
    return url, lines


class Wait(unittest.TestCase):
    def test_a_slow_start_well_past_ten_seconds_is_still_picked_up(self):
        url, _ = start(Life(ready_after=45))
        self.assertIsNotNone(url)

    def test_a_dead_child_ends_the_wait_at_once(self):
        life = Life(alive=False)
        url, lines = start(life)
        self.assertIsNone(url)
        self.assertLess(life.clock, 1)
        self.assertEqual(lines, [app_life.LATE_LINE])

    def test_a_live_child_that_never_answers_is_given_up_on(self):
        life = Life()
        self.assertIsNone(start(life)[0])
        self.assertAlmostEqual(life.clock, 60, delta=1)


if __name__ == "__main__":
    unittest.main()
