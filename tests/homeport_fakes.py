"""Stand-ins for the two things a test must never do for real: start a process and start Homeport.

Any test that walks run.main() past step 2 calls fake_homeport() first. Without it, run.py really does start
`homeport.py --background` on the machine running the tests, browser tab and all. Surprise!
"""
import types
from unittest import mock


class FakeProcessPort:
    """The process port with nothing behind it: popen only takes notes. The flag values are Windows' real ones,
    so a test on Linux can still tell the three apart."""

    DEVNULL = -3
    DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP, CREATE_NO_WINDOW = 0x8, 0x200, 0x08000000

    def __init__(self, pid=777):
        self.pid, self.calls = pid, []

    def popen(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        return types.SimpleNamespace(pid=self.pid)


class FakeLife:
    """The platform side as the app layer sees it: a state dict, a list of calls, switchable health. spawn()
    goes through a FakeProcessPort, then writes the state file the real child would have written."""

    def __init__(self, state=None, alive=True, healthy=True, written_after_spawn=None):
        self.state, self.alive, self.up, self.calls, self.opened = state, alive, healthy, [], []
        self.process = FakeProcessPort(pid=4242)
        self.written = written_after_spawn if written_after_spawn is not None else {
            "pid": 4242, "page_port": 11436, "pass_port": 11435, "token": "t", "owns_ollama": False}

    def read_state(self):
        return dict(self.state) if self.state is not None else None

    def pid_alive(self, pid):
        return self.alive

    def healthy(self, port):
        return self.up

    def delete_state(self):
        self.calls.append(("delete_state",))
        self.state = None
        return True

    def cannot_start(self):
        return None

    def start_log_path(self):
        return None

    def last_reason(self, _log):
        return ""

    def spawn(self, args):
        self.calls.append(("spawn", tuple(args)))
        pid = self.process.popen(["homeport.py", *args]).pid
        self.state = dict(self.written)
        return pid

    def merge_state(self, updates):
        self.calls.append(("merge_state", dict(updates)))
        self.state = dict(self.state or {}, **updates)

    def page_url(self, saved):
        return f"http://127.0.0.1:{saved['page_port']}"

    def open_browser(self, url):
        self.opened.append(url)

    def open_file(self, path):  # the demo page opener; tests never open a real file
        pass


def fake_homeport(test):
    """For one test: run.build_ports() wires a FakeLife in place of the real Homeport port. Returns the fake."""
    import run

    life = FakeLife()
    test.enterContext(mock.patch.object(run, "homeport_life", life))
    return life
