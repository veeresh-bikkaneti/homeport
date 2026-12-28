"""2.4: typing stop on the page must end the Homeport process. Each stopping step is timed into the start log,
the whole stop has a time limit, and the process ends at once when the steps are done, so a worker thread that
never finishes can't keep a stopped Homeport alive. Fakes only: no sockets, no processes, no real exit."""

import io
import threading
import unittest
from unittest import mock

import homeport
from agl.app import homeport_life as app_life
from agl.platform import homeport_exit
from test_homeport_launcher import isolate_state
from test_homeport_launcher import FakeServer, _fake_ports


class EndProcess(unittest.TestCase):
    def test_flushes_and_ends_with_the_code(self):
        codes = []
        homeport_exit.end_process(3, exit_fn=codes.append)
        homeport_exit.end_process(None, exit_fn=codes.append)
        self.assertEqual(codes, [3, 0])

    def test_the_shell_ends_through_it(self):
        with open(homeport.__file__, encoding="utf-8") as fh:
            tail = fh.read().split('if __name__ == "__main__":', 1)[1]
        self.assertIn("homeport_exit.end_process(crash.guard(main, ", tail)


class Deadline(unittest.TestCase):
    def test_past_the_limit_it_deletes_the_state_then_ends(self):
        done, order = threading.Event(), []
        homeport_exit.exit_later(0.01, before=lambda: order.append("state"),
                                 exit_fn=lambda code: (order.append(code), done.set()))
        self.assertTrue(done.wait(5))
        self.assertEqual(order, ["state", 0])

    def test_a_cancelled_limit_never_fires(self):
        fired = threading.Event()
        timer = homeport_exit.exit_later(0.05, exit_fn=lambda code: fired.set())
        timer.cancel()
        self.assertFalse(fired.wait(0.2))

    def test_a_failing_cleanup_still_ends_the_process(self):
        done = threading.Event()
        homeport_exit.exit_later(0.01, before=mock.Mock(side_effect=OSError("locked")), exit_fn=lambda c: done.set())
        self.assertTrue(done.wait(5))


class StepTimes(unittest.TestCase):
    def test_a_trace_line_names_the_step_and_its_seconds(self):
        out = io.StringIO()
        homeport_exit.trace("save_index", 1.5, stream=out)
        self.assertRegex(out.getvalue(), r"stop step save_index: 1\.5s\n$")

    def test_every_step_is_timed_in_order_even_when_one_fails(self):
        heard = []
        steps = mock.Mock(loaded_by_us=mock.Mock(return_value="demo:7b"))
        steps.save_index.side_effect = OSError("disk")
        app_life.stop(steps, {"owns_ollama": True, "ollama_pid": 31}, trace=lambda name, secs: heard.append(name))
        self.assertEqual(heard, ["refuse_new", "wait_idle", "close_passthrough", "unload", "stop_ollama",
                                 "save_index", "delete_state", "free_ports"])
        steps.free_ports.assert_called_once()


class ServeStop(unittest.TestCase):
    def setUp(self):
        isolate_state(self)

    def _serve(self, argv):
        timer, heard = mock.Mock(), []
        with mock.patch.object(homeport, "_ports", return_value=_fake_ports(up=True, rows=[])), \
                mock.patch.object(homeport.homeport_server, "serve", return_value=(FakeServer(), 11436)), \
                mock.patch.object(homeport.homeport_log, "load", return_value=[]), \
                mock.patch.object(homeport.relay_server, "serve", return_value=(FakeServer(), 11435)), \
                mock.patch.object(homeport.homeport_exit, "exit_later", return_value=timer) as later, \
                mock.patch.object(homeport.homeport_exit, "trace", lambda name, secs: heard.append(name)):
            code = homeport.main(argv, out=lambda *_: None, wait=lambda: None)
        return code, later, timer, heard

    def test_the_stop_runs_under_a_limit_that_is_lifted_when_it_finishes(self):
        code, later, timer, _heard = self._serve([])
        self.assertEqual(code, 0)
        later.assert_called_once()
        timer.cancel.assert_called_once()

    def test_a_background_homeport_logs_its_step_times_and_a_foreground_one_does_not(self):
        self.assertIn("free_ports", self._serve(["--background"])[3])
        self.assertEqual(self._serve([])[3], [])


if __name__ == "__main__":
    unittest.main()
