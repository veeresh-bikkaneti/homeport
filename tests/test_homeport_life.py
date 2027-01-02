"""Homeport lifecycle (box 1): the state file, reuse or start, stop in order, owned Ollama, start at login.

Every effect goes through fakes: no sockets, no real process, no real Startup folder.
"""
import json
import os
import re
import stat
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import homeport  # noqa: E402
import run  # noqa: E402
from agl.app import homeport_life as app_life  # noqa: E402
from agl.app import server as agl_server  # noqa: E402
from agl.core import homeport_commands as hc  # noqa: E402
from agl.platform import homeport_life as plat  # noqa: E402
from agl.platform import process  # noqa: E402
from homeport_fakes import FakeLife, FakeProcessPort  # noqa: E402
from test_homeport_launcher import isolate_state  # noqa: E402


def _ensure(life, owned_pid=None, opened=None):
    lines, opened = [], [] if opened is None else opened
    url = app_life.ensure(life, owned_pid=owned_pid, open_browser=opened.append, sleep=lambda s: None,
                          out=lines.append)
    return url, lines, opened


class StateFile(unittest.TestCase):
    def test_round_trip_is_atomic_and_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "homeport-state.json"
            plat.write_state({"pid": 1, "page_port": 11436}, path)
            self.assertEqual(plat.read_state(path), {"pid": 1, "page_port": 11436})
            plat.merge_state({"opened": True}, path)
            self.assertEqual(plat.read_state(path)["opened"], True)
            self.assertEqual(os.listdir(tmp), ["homeport-state.json"])
            plat.delete_state(path)
            plat.delete_state(path)  # a second delete is not an error
            self.assertIsNone(plat.read_state(path))

    def test_a_read_only_state_file_is_still_written_over_and_deleted(self):
        # Only Windows refuses here, so Linux passes this even without the retry. The faked refusals below
        # are what check the retry on every system.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            plat.write_state({"pid": 1}, path)
            os.chmod(path, stat.S_IREAD)
            plat.write_state({"pid": 2}, path)
            self.assertEqual(plat.read_state(path), {"pid": 2})
            os.chmod(path, stat.S_IREAD)
            self.assertTrue(plat.delete_state(path))
            self.assertFalse(path.exists())
            self.assertTrue(plat.delete_state(path))

    def test_a_refused_delete_or_replace_clears_the_flag_and_tries_once_more(self):
        calls = {"remove": lambda p: plat.delete_state(p), "replace": lambda p: plat.write_state({}, p)}
        for name, call in calls.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "s.json"
                path.write_text("{}", encoding="utf-8")
                with mock.patch.object(plat.os, name, side_effect=[PermissionError, None]) as op, \
                        mock.patch.object(plat.os, "chmod") as chmod:
                    call(path)
                self.assertEqual(op.call_count, 2)
                self.assertTrue(chmod.call_args.args[1] & stat.S_IWRITE)

    def test_a_delete_refused_twice_returns_false_and_does_not_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(plat.os, "remove", side_effect=PermissionError) as remove:
                self.assertFalse(plat.delete_state(Path(tmp) / "s.json"))
            self.assertEqual(remove.call_count, 2)

    def test_a_replace_refused_twice_names_the_file_and_the_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            with mock.patch.object(plat.os, "replace", side_effect=PermissionError) as replace:
                with self.assertRaises(PermissionError) as caught:
                    plat.write_state({}, path)
            self.assertEqual(replace.call_count, 2)
            self.assertIn(str(path), str(caught.exception))
            self.assertIn("python homeport.py stop", str(caught.exception))

    def test_a_broken_or_foreign_file_reads_as_no_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertIsNone(plat.read_state(path))
            path.write_text("[1, 2]", encoding="utf-8")
            self.assertIsNone(plat.read_state(path))

    def test_the_state_file_sits_beside_the_settings_file(self):
        self.assertEqual(plat.state_path(env={"ANTIGRAVITY_LOCAL_HOME": "X"}), Path("X") / "homeport-state.json")

    def test_pid_alive_is_false_for_anything_that_is_not_a_real_pid(self):
        self.assertTrue(plat.pid_alive(os.getpid()))
        for bad in (None, 0, -5, True, "12"):
            self.assertFalse(plat.pid_alive(bad), bad)

    def test_healthy_needs_homeport_to_answer_ok_on_its_port(self):
        seen = []

        def good(url, timeout):
            seen.append(url)
            return {"status": "ok", "app": "homeport"}

        self.assertTrue(plat.healthy(11436, get_json=good))
        self.assertEqual(seen, ["http://127.0.0.1:11436/healthz"])
        self.assertFalse(plat.healthy(11436, get_json=lambda url, timeout: {"status": "ok", "app": "other"}))

        def down(url, timeout):
            raise OSError("refused")

        self.assertFalse(plat.healthy(11436, get_json=down))
        self.assertFalse(plat.healthy(None, get_json=good))


class Processes(unittest.TestCase):
    def test_spawn_starts_homeport_detached_and_returns_its_pid(self):
        got = {}

        def popen(cmd, **kw):
            got.update(cmd=cmd, kw=kw)
            return types.SimpleNamespace(pid=777)

        self.assertEqual(plat.spawn(["--background", "--ollama-pid", "5"], popen=popen, python="py.exe"), 777)
        self.assertEqual(got["cmd"][0], "py.exe")
        self.assertTrue(got["cmd"][1].endswith("homeport.py"))
        self.assertEqual(got["cmd"][2:], ["--background", "--ollama-pid", "5"])
        self.assertEqual(got["kw"]["stdout"], process.DEVNULL)
        if os.name == "nt":
            self.assertEqual(got["kw"]["creationflags"],
                             process.CREATE_NEW_PROCESS_GROUP | process.DETACHED_PROCESS | process.CREATE_NO_WINDOW)
        else:
            self.assertTrue(got["kw"]["start_new_session"])

    def _windows_start(self, files):
        """spawn() as Windows would run it, with `files` in the Python folder. Returns (folder, cmd, kwargs, port)."""
        with tempfile.TemporaryDirectory() as tmp:
            for name in files:
                (Path(tmp) / name).touch()
            port = FakeProcessPort()
            with mock.patch.object(plat, "process", port),                     mock.patch.object(plat.sys, "executable", str(Path(tmp) / "python.exe")):
                self.assertEqual(plat.spawn(["--background"], is_windows=True), 777)
        (cmd, kw), = port.calls
        return Path(tmp), cmd, kw, port

    def test_on_windows_the_start_uses_pythonw_and_all_three_no_window_flags(self):
        folder, cmd, kw, port = self._windows_start(["python.exe", "pythonw.exe"])
        self.assertEqual(cmd[0], str(folder / "pythonw.exe"))
        self.assertEqual(kw["creationflags"],
                         port.DETACHED_PROCESS | port.CREATE_NEW_PROCESS_GROUP | port.CREATE_NO_WINDOW)
        self.assertNotIn("start_new_session", kw)

    def test_on_windows_without_pythonw_the_start_keeps_python(self):
        folder, cmd, _, _ = self._windows_start(["python.exe"])
        self.assertEqual(cmd[0], str(folder / "python.exe"))

    def test_taskkill_opens_no_window_either(self):
        seen = {}
        plat.stop_pid(321, run=lambda cmd, **kw: seen.update(kw), is_windows=True)
        self.assertEqual(seen.get("creationflags"), process.CREATE_NO_WINDOW)

    def test_start_ollama_puts_the_context_in_the_childs_environment_only(self):
        got, mine = {}, {"KEEP": "1"}

        def popen(cmd, **kw):
            got.update(cmd=cmd, env=kw["env"])
            return types.SimpleNamespace(pid=909)

        self.assertEqual(plat.start_ollama(16384, popen=popen, environ=mine), 909)
        self.assertEqual(got["cmd"], ["ollama", "serve"])
        self.assertEqual(got["env"]["OLLAMA_CONTEXT_LENGTH"], "16384")
        self.assertEqual(got["env"]["OLLAMA_HOST"], plat.config.LOOPBACK_OLLAMA_HOST)
        self.assertEqual(got["env"]["KEEP"], "1")
        self.assertEqual(mine, {"KEEP": "1"})  # our own environment is untouched
        plat.start_ollama(None, popen=popen, environ=mine)
        self.assertNotIn("OLLAMA_CONTEXT_LENGTH", got["env"])

    def test_stop_pid_kills_that_pid_and_its_children_and_nothing_else(self):
        calls = []
        plat.stop_pid(321, run=lambda cmd, **kw: calls.append(("run", cmd)),
                      killpg=lambda pid, sig: calls.append(("killpg", pid)), is_windows=True)
        self.assertEqual(calls, [("run", ["taskkill", "/PID", "321", "/T", "/F"])])
        calls.clear()
        plat.stop_pid(321, run=lambda cmd, **kw: calls.append(("run", cmd)),
                      killpg=lambda pid, sig: calls.append(("killpg", pid)), is_windows=False)
        self.assertEqual(calls, [("killpg", 321)])
        plat.stop_pid(None, run=lambda *a, **k: calls.append("no"), killpg=lambda *a: calls.append("no"))
        self.assertEqual(calls, [("killpg", 321)])


class LoginItem(unittest.TestCase):
    def _env(self, tmp):
        return {"APPDATA": tmp}

    def test_on_writes_one_small_cmd_in_the_user_startup_folder_and_off_removes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = self._env(tmp)
            self.assertFalse(plat.login_state(env=env, is_windows=True)["on"])
            result = plat.login_set(True, env=env, is_windows=True, python="py.exe")
            self.assertTrue(result["on"])
            folder = Path(tmp) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
            files = list(folder.iterdir())
            self.assertEqual([f.name for f in files], ["homeport.cmd"])
            text = files[0].read_text(encoding="utf-8")
            self.assertIn("--background", text)
            self.assertIn("homeport.py", text)
            self.assertLess(len(text.splitlines()), 6)
            self.assertTrue(plat.login_state(env=env, is_windows=True)["on"])
            self.assertFalse(plat.login_set(False, env=env, is_windows=True)["on"])
            self.assertEqual(list(folder.iterdir()), [])

    def test_off_a_windows_pc_it_says_not_available_and_why(self):
        state = plat.login_state(env={}, is_windows=False)
        self.assertEqual((state["available"], state["on"]), (False, False))
        self.assertTrue(state["reason"])
        self.assertFalse(plat.login_set(True, env={}, is_windows=False)["on"])
        self.assertFalse(plat.login_state(env={}, is_windows=True)["available"])  # no APPDATA


class Ensure(unittest.TestCase):
    def test_no_state_starts_homeport_prints_one_line_and_opens_the_browser(self):
        life = FakeLife(state=None)
        url, lines, opened = _ensure(life)
        self.assertEqual(url, "http://127.0.0.1:11436")
        self.assertEqual(life.calls[0], ("spawn", ("--background",)))
        self.assertEqual(len(lines), 1)
        self.assertIn("http://127.0.0.1:11436", lines[0])
        self.assertEqual(opened, ["http://127.0.0.1:11436"])

    def test_a_second_run_reuses_a_healthy_homeport_and_opens_it_again(self):
        life, opened = FakeLife(state=None), []
        _ensure(life, opened=opened)
        spawns = [c for c in life.calls if c[0] == "spawn"]
        url, lines, _ = _ensure(life, opened=opened)
        self.assertEqual([c for c in life.calls if c[0] == "spawn"], spawns)  # no second copy
        self.assertEqual(len(opened), 2)  # the sign-in lives in one tab, so each launch opens a fresh link
        self.assertEqual(len(lines), 1)
        self.assertIn(url, lines[0])

    def test_a_dead_pid_deletes_the_file_and_starts_fresh(self):
        life = FakeLife(state={"pid": 1, "page_port": 11436}, alive=False)
        _ensure(life)
        self.assertEqual([c[0] for c in life.calls[:2]], ["delete_state", "spawn"])

    def test_a_homeport_that_does_not_answer_healthz_is_replaced(self):
        life = FakeLife(state={"pid": 1, "page_port": 11436}, healthy=False)
        _ensure(life)
        self.assertEqual([c[0] for c in life.calls[:2]], ["delete_state", "spawn"])

    def test_a_locked_stale_file_gets_one_plain_line_and_the_new_homeports_url(self):
        life = FakeLife(state={"pid": 1, "page_port": 11440}, alive=False)
        life.delete_state = lambda: False
        life.spawn = lambda args: life.calls.append(("spawn",))  # the old file is still there
        lines = []

        def child_writes(_seconds):
            life.state = dict(life.written)

        url = app_life.ensure(life, open_browser=life.opened.append, sleep=child_writes, out=lines.append)
        self.assertEqual(url, "http://127.0.0.1:11436")
        self.assertEqual(life.opened, [url])
        self.assertEqual(lines[0], "Homeport's old state file is locked; starting a new one over it.")
        self.assertEqual(life.calls[0], ("spawn",))

    def test_a_locked_stale_file_nobody_writes_over_is_never_reported_as_running(self):
        life = FakeLife(state={"pid": 1, "page_port": 11440}, alive=False)
        life.delete_state = lambda: False
        life.spawn = lambda args: None
        url, lines, opened = _ensure(life)
        self.assertIsNone(url)
        self.assertEqual(opened, [])
        self.assertEqual(lines[-1], app_life.LATE_LINE)

    def test_every_launch_opens_the_page_even_when_homeport_started_at_login(self):
        life = FakeLife(state={"pid": 1, "page_port": 11440, "token": "t"})
        _, _, opened = _ensure(life)
        self.assertEqual(opened, ["http://127.0.0.1:11440"])
        self.assertEqual(life.calls, [])
        _, _, again = _ensure(life, opened=[])
        self.assertEqual(again, opened)

    def test_an_ollama_run_py_started_is_handed_to_a_new_homeport_or_recorded_in_the_old_one(self):
        life = FakeLife(state=None)
        _ensure(life, owned_pid=555)
        self.assertEqual(life.calls[0], ("spawn", ("--background", "--ollama-pid", "555")))
        life = FakeLife(state={"pid": 1, "page_port": 11436, "opened": True})
        _ensure(life, owned_pid=555)
        self.assertEqual(life.calls, [("merge_state", {"owns_ollama": True, "ollama_pid": 555})])

    def test_a_homeport_that_never_writes_its_state_ends_in_a_plain_line_not_a_hang(self):
        life = FakeLife(state=None, written_after_spawn=None)
        life.spawn = lambda args: None
        url, lines, opened = _ensure(life)
        self.assertIsNone(url)
        self.assertEqual(opened, [])
        self.assertIn("python homeport.py", lines[0])


class SecondStart(unittest.TestCase):
    def test_a_second_start_reuses_the_healthy_homeport_from_the_state_file_and_spawns_nothing(self):
        isolate_state(self)  # the real state file code, pointed at a temp folder
        port = FakeProcessPort()

        def popen(cmd, **kw):
            plat.write_state({"pid": os.getpid(), "page_port": 11436})  # what the real child writes
            return FakeProcessPort.popen(port, cmd, **kw)

        port.popen = popen
        healthz = {"status": "ok", "app": "homeport"}
        with mock.patch.object(plat, "process", port), mock.patch.object(plat.http, "get_json", return_value=healthz):
            first, _, _ = _ensure(plat)
            second, _, _ = _ensure(plat)
        self.assertEqual((first, second), ("http://127.0.0.1:11436", "http://127.0.0.1:11436"))
        self.assertEqual(len(port.calls), 1)


class AfterStepTwo(unittest.TestCase):
    def _go(self, **over):
        args = types.SimpleNamespace(**{"monitor": False, "no_monitor": False, **over})
        calls = []
        life = FakeLife(state=None)
        ports = types.SimpleNamespace(homeport=life, owned_ollama_pid=None, time=types.SimpleNamespace(sleep=lambda s: None),
                                      open_browser=calls.append)
        app_life.after_step_2(args, "ollama", ports=ports, out=lambda line: None)
        return life, calls

    def test_it_starts_homeport_by_default(self):
        life, opened = self._go()
        self.assertTrue(any(c[0] == "spawn" for c in life.calls))
        self.assertEqual(len(opened), 1)

    def test_no_monitor_and_monitor_start_no_background_copy(self):
        for flag in ("no_monitor", "monitor"):
            life, opened = self._go(**{flag: True})
            self.assertEqual((life.calls, opened), ([], []), flag)

    def test_a_server_that_is_not_ollama_and_a_missing_port_start_nothing(self):
        args = types.SimpleNamespace(monitor=False, no_monitor=False)
        life = FakeLife(state=None)
        ports = types.SimpleNamespace(homeport=life, owned_ollama_pid=None, time=types.SimpleNamespace(sleep=lambda s: None),
                                      open_browser=lambda url: None)
        app_life.after_step_2(args, "openai", ports=ports, out=lambda line: None)
        self.assertEqual(life.calls, [])
        app_life.after_step_2(args, "ollama", ports=types.SimpleNamespace(homeport=None), out=lambda line: None)


class StepTwo(unittest.TestCase):
    def test_an_ollama_that_step_two_starts_is_remembered_by_pid_and_one_that_already_answered_is_not(self):
        from test_server import FakePorts
        started = FakePorts(responds=False)
        started.process = mock.MagicMock()  # the flags are or-ed together, which a plain Mock cannot do
        started.process.popen.return_value = types.SimpleNamespace(pid=4321)
        agl_server.check_ollama_service("http://127.0.0.1:11434", ports=started, out=lambda line: None)
        self.assertEqual(started.owned_ollama_pid, 4321)
        answering = FakePorts(responds=True)
        agl_server.check_ollama_service("http://127.0.0.1:11434", ports=answering, out=lambda line: None)
        self.assertIsNone(getattr(answering, "owned_ollama_pid", None))

    def test_setup_backend_makes_the_one_call_after_step_two(self):
        ports = types.SimpleNamespace(
            config=types.SimpleNamespace(llm_base_url=lambda: "http://127.0.0.1:11434/v1"),
            sys=types.SimpleNamespace(stdin=None, stdout=None), _SETUP_ONLY=False,
            os=types.SimpleNamespace(environ={}), stage=lambda *a: None)
        args = types.SimpleNamespace(yes=True)
        with mock.patch.object(agl_server, "detect_backend", return_value="ollama"), \
                mock.patch.object(agl_server, "check_ollama_service", return_value=True), \
                mock.patch.object(agl_server.homeport_life, "after_step_2") as after:
            agl_server.setup_backend(args, ports=ports, out=lambda line: None)
        after.assert_called_once()
        self.assertEqual(after.call_args.args, (args, "ollama"))


class StopSteps(unittest.TestCase):
    def _steps(self, loaded_by_us="m:1b"):
        log = []
        names = ("refuse_new", "wait_idle", "close_passthrough", "save_index", "delete_state", "free_ports")
        steps = types.SimpleNamespace(**{n: (lambda n=n: log.append(n)) for n in names})
        steps.wait_idle = lambda seconds: log.append(("wait_idle", seconds))
        steps.unload = lambda name: log.append(("unload", name))
        steps.stop_ollama = lambda pid: log.append(("stop_ollama", pid))
        steps.loaded_by_us = lambda: loaded_by_us
        return steps, log

    def test_the_steps_run_in_the_statechart_order(self):
        steps, log = self._steps()
        app_life.stop(steps, {"owns_ollama": True, "ollama_pid": 31})
        self.assertEqual(log, ["refuse_new", ("wait_idle", 30), "close_passthrough", ("unload", "m:1b"),
                               ("stop_ollama", 31), "save_index", "delete_state", "free_ports"])

    def test_an_ollama_homeport_did_not_start_is_never_stopped_and_a_model_it_did_not_load_stays(self):
        steps, log = self._steps(loaded_by_us=None)
        app_life.stop(steps, {"owns_ollama": False, "ollama_pid": 31})
        self.assertFalse([e for e in log if isinstance(e, tuple) and e[0] in ("stop_ollama", "unload")])
        steps, log = self._steps()
        app_life.stop(steps, {"owns_ollama": True, "ollama_pid": None})
        self.assertFalse([e for e in log if isinstance(e, tuple) and e[0] == "stop_ollama"])

    def test_a_step_that_fails_does_not_leave_the_state_file_or_the_ports_behind(self):
        steps, log = self._steps()
        steps.unload = lambda name: (_ for _ in ()).throw(OSError("down"))
        app_life.stop(steps, {"owns_ollama": False})
        self.assertEqual(log[-3:], ["save_index", "delete_state", "free_ports"])


class RestartOllama(unittest.TestCase):
    def _ports(self, state):
        calls = []
        ports = types.SimpleNamespace(
            read_state=lambda: dict(state), pid_alive=lambda pid: True,
            stop_pid=lambda pid: calls.append(("stop_pid", pid)),
            start_ollama=lambda ctx: calls.append(("start_ollama", ctx)) or 8080,
            merge_state=lambda u: calls.append(("merge_state", u)),
            wait_service=lambda: True,
            preload=lambda name, keep: calls.append(("preload", name, keep)))
        return ports, calls

    def test_context_restarts_only_the_recorded_pid_with_the_new_size_and_loads_the_model_again(self):
        ports, calls = self._ports({"owns_ollama": True, "ollama_pid": 31})
        app_life.restart_ollama(ports, 32768, model="m:1b", keep="5m")
        self.assertEqual(calls, [("stop_pid", 31), ("start_ollama", 32768), ("merge_state", {"ollama_pid": 8080}),
                                 ("preload", "m:1b", "5m")])

    def test_a_plain_restart_sets_no_context_and_loads_nothing_when_nothing_was_loaded(self):
        ports, calls = self._ports({"owns_ollama": True, "ollama_pid": 31})
        app_life.restart_ollama(ports, None, model=None, keep="5m")
        self.assertEqual([c[0] for c in calls], ["stop_pid", "start_ollama", "merge_state"])
        self.assertIsNone(calls[1][1])

    def test_without_ownership_nothing_is_touched(self):
        for state in ({}, {"owns_ollama": False, "ollama_pid": 31}, {"owns_ollama": True}):
            ports, calls = self._ports(state)
            with self.assertRaises(OSError):
                app_life.restart_ollama(ports, 16384, model="m:1b", keep="5m")
            self.assertEqual(calls, [], state)

    def test_an_ollama_that_does_not_come_back_is_an_error_not_a_silent_success(self):
        ports, _ = self._ports({"owns_ollama": True, "ollama_pid": 31})
        ports.wait_service = lambda: False
        with self.assertRaises(OSError):
            app_life.restart_ollama(ports, 16384, model="m:1b", keep="5m")


FACTS = {"state": "IDLE", "in_flight": 0, "loaded": "m:1b", "owns_ollama": True,
         "installed": [{"name": "m:1b", "fit": "gpu"}]}


class Commands(unittest.TestCase):
    def test_stop_always_asks_and_says_what_it_does(self):
        for busy in (0, 1):
            out = hc.decide("stop", "", dict(FACTS, in_flight=busy))
            self.assertIn("ask", out)
            self.assertEqual((out["run"], out["arg"]), ("stop", ""))
            self.assertIsNone(re.search(r"\d", out["ask"]), out["ask"])
        self.assertIn("answer", hc.decide("stop", "", dict(FACTS, in_flight=1))["ask"])

    def test_start_says_already_running_unless_everything_is_stopped(self):
        self.assertEqual(hc.decide("start", "", FACTS), {"msg": "Already running."})
        self.assertEqual(hc.decide("start", "", dict(FACTS, state="STOPPED")), {"run": "start", "arg": ""})

    def test_the_context_question_carries_a_vram_after_line(self):
        out = hc.decide("context", "32k", dict(FACTS, vram_after=lambda tokens: f"VRAM after: {tokens} tokens"))
        self.assertEqual(out["raw"], "VRAM after: 32768 tokens")
        self.assertEqual((out["run"], out["arg"]), ("context", "32k"))
        self.assertEqual(hc.decide("context", "32k", FACTS)["raw"], "VRAM after: not reported")

    def test_vram_line_uses_the_cache_per_token_and_says_not_reported_without_a_reading(self):
        gib = 1024 ** 3
        self.assertEqual(hc.vram_line(8 * gib, gib // 8192, 32768, 16 * 1024),
                         "VRAM after: about 12.0 GiB of 16.0 GiB")
        for missing in ((None, 1, 1, 1), (1, None, 1, 1), (1, 1, 1, None)):
            self.assertEqual(hc.vram_line(*missing), "VRAM after: not reported")

    def test_login_toggle_runs_on_or_off_and_nothing_else(self):
        self.assertEqual(hc.decide("login", "on", FACTS), {"run": "login", "arg": "on"})
        self.assertEqual(hc.decide("login", "off", FACTS), {"run": "login", "arg": "off"})
        self.assertIn("msg", hc.decide("login", "maybe", FACTS))

    def test_a_manual_context_message_still_shows_when_homeport_does_not_own_ollama(self):
        out = hc.decide("context", "16k", dict(FACTS, owns_ollama=False))
        self.assertEqual(out, {"msg": hc.MANUAL_CONTEXT})


class Actions(unittest.TestCase):
    def _ports(self, state="IDLE", **over):
        calls = []
        ports = types.SimpleNamespace(
            facts=lambda: dict(FACTS, state=state, **over), calls=calls,
            start=lambda: calls.append("start"),
            login=lambda on: calls.append(("login", on)) or {"available": True, "on": on, "reason": None},
            preload=lambda name, keep: calls.append(("preload", name)), unload=lambda name: None,
            keep=lambda: "5m", mark_loaded=lambda name: calls.append(("mark_loaded", name)))
        return ports, calls

    def _run(self, line, ports, confirm=True):
        from agl.app import homeport_actions
        return homeport_actions.run(line, confirm, ports=ports)

    def test_start_brings_ollama_back_only_when_everything_is_stopped(self):
        ports, calls = self._ports(state="STOPPED")
        self.assertIn("Starting", self._run("start", ports)["msg"])
        self.assertEqual(calls, ["start"])
        ports, calls = self._ports()
        self.assertEqual(self._run("start", ports), {"msg": "Already running."})
        self.assertEqual(calls, [])

    def test_the_login_toggle_works_in_both_directions_and_says_when_it_cannot(self):
        ports, calls = self._ports()
        self.assertIn("log in", self._run("login on", ports)["msg"])
        self.assertIn("won't start", self._run("login off", ports)["msg"])
        self.assertEqual(calls, [("login", True), ("login", False)])
        ports.login = lambda on: {"available": False, "on": False, "reason": "Windows only."}
        self.assertEqual(self._run("login on", ports)["msg"], "Start at login isn't available yet. Windows only.")

    def test_a_model_homeport_loads_is_remembered_so_a_clean_stop_may_unload_it(self):
        ports, calls = self._ports(installed=[{"name": "m:1b", "fit": "gpu"}, {"name": "n:2b", "fit": "gpu"}])
        self._run("switch n:2b", ports)
        self.assertIn(("mark_loaded", "n:2b"), calls)

    def test_the_context_question_reaches_the_page_with_its_raw_line_and_no_digits_in_the_sentence(self):
        ports, _ = self._ports(vram_after=lambda tokens: "VRAM after: about 12.0 GiB of 16.0 GiB")
        reply = self._run("context 32k", ports, confirm=False)
        self.assertEqual(reply["raw"], "VRAM after: about 12.0 GiB of 16.0 GiB")
        self.assertIsNone(re.search(r"\d", reply["ask"]))


class RunFlags(unittest.TestCase):
    def test_the_two_flags_parse_and_help_lists_them(self):
        args = run.parse_args(["--monitor"])
        self.assertEqual((args.monitor, args.no_monitor), (True, False))
        args = run.parse_args(["--no-monitor"])
        self.assertEqual((args.monitor, args.no_monitor), (False, True))
        import contextlib
        import io
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            run.parse_args(["--monitor", "--no-monitor"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            run.parse_args(["--help"])
        self.assertIn("--monitor", buf.getvalue())
        self.assertIn("--no-monitor", buf.getvalue())

    def test_monitor_runs_the_terminal_deck_in_the_foreground(self):
        from unittest import mock
        with mock.patch.object(run, "_deck_in_foreground", return_value=0) as deck:
            self.assertEqual(run._monitor(run.parse_args(["--monitor", "--plain"])), True)
        deck.assert_called_once_with(True)
        with mock.patch.object(run, "_deck_in_foreground") as deck:
            self.assertFalse(run._monitor(run.parse_args([])))
        deck.assert_not_called()

    def test_the_parser_table_keeps_every_old_flag(self):
        args = run.parse_args(["-y", "--plain", "--agent", "claude", "--probe", "m:1b"])
        self.assertEqual((args.yes, args.plain, args.agent, args.probe, args.model), (True, True, "claude", True, "m:1b"))


def _fake_module(state=None, alive=True):
    """A stand-in for agl.platform.homeport_life inside homeport.py: records calls, keeps one state dict."""
    box = {"state": dict(state) if state else None}
    calls = []

    def write_state(values, path=None):
        calls.append(("write_state", dict(values)))
        box["state"] = dict(values)

    def delete_state(path=None):
        calls.append(("delete_state",))
        box["state"] = None

    fake = types.SimpleNamespace(
        read_state=lambda path=None: dict(box["state"]) if box["state"] is not None else None,
        write_state=write_state, delete_state=delete_state, pid_alive=lambda pid: alive,
        healthy=lambda port, get_json=None: alive, merge_state=lambda u, path=None: box["state"].update(u),
        stop_pid=lambda pid: calls.append(("stop_pid", pid)),
        start_ollama=lambda context=None: calls.append(("start_ollama", context)) or 1,
        request_stop=lambda saved: calls.append(("request_stop",)) or True,
        signal_stop=lambda pid: calls.append(("signal_stop", pid)),
        login_state=lambda: {"available": True, "on": False, "reason": None},
        login_set=lambda on: {"available": True, "on": on, "reason": None})
    return fake, calls, box


def _ports():
    return types.SimpleNamespace(
        ollama=types.SimpleNamespace(check_service=lambda *a, **k: True, loaded_models=lambda *a, **k: [],
                                     installed_details=lambda *a, **k: {}),
        gpu=types.SimpleNamespace(read_gpu=lambda *a, **k: {"vram_total_mb": None}),
        store=types.SimpleNamespace(load=lambda *a, **k: {}, save=lambda *a, **k: None), begin=lambda: None)


class FakeServer:
    def __init__(self, name, log):
        self.name, self.log = name, log

    def shutdown(self):
        self.log.append((self.name, "shutdown"))

    def server_close(self):
        self.log.append((self.name, "close"))


class ServeAndStop(unittest.TestCase):
    def _serve(self, argv=(), state=None, alive=True):
        fake, calls, box = _fake_module(state, alive)
        log, lines = [], []
        with mock.patch.object(homeport, "life", fake), mock.patch.object(homeport, "_ports", return_value=_ports()), \
                mock.patch.object(homeport, "_history", return_value=[]), \
                mock.patch.object(homeport.homeport_server, "serve", return_value=(FakeServer("page", log), 11436)) as serve, \
                mock.patch.object(homeport, "_start_relay", return_value=(FakeServer("relay", log), 11435)):
            code = homeport.main(list(argv), out=lines.append, wait=lambda: None)
        return code, calls, log, lines, serve

    def test_homeport_records_its_state_and_stops_in_order_freeing_every_port(self):
        code, calls, log, lines, _ = self._serve()
        self.assertEqual(code, 0)
        wrote = [c[1] for c in calls if c[0] == "write_state"][0]
        self.assertEqual((wrote["pid"], wrote["page_port"], wrote["pass_port"], wrote["owns_ollama"]),
                         (os.getpid(), 11436, 11435, False))
        self.assertTrue(isinstance(wrote["token"], str) and len(wrote["token"]) > 20)
        self.assertEqual(log, [("relay", "shutdown"), ("relay", "close"), ("page", "shutdown"), ("page", "close")])
        self.assertEqual(calls[-1], ("delete_state",))
        self.assertNotIn("stop_pid", [c[0] for c in calls])  # no Ollama of ours, so none is stopped
        self.assertEqual(lines[-1], "Homeport stopped.")

    def test_an_ollama_run_py_started_is_recorded_and_is_the_only_one_stopped(self):
        _, calls, _, _, _ = self._serve(["--ollama-pid", "77"])
        wrote = [c[1] for c in calls if c[0] == "write_state"][0]
        self.assertEqual((wrote["owns_ollama"], wrote["ollama_pid"]), (True, 77))
        self.assertEqual([c for c in calls if c[0] == "stop_pid"], [("stop_pid", 77)])

    def test_a_second_copy_says_where_the_first_one_is_and_starts_nothing(self):
        code, calls, log, lines, serve = self._serve(state={"pid": 9, "page_port": 11440})
        self.assertEqual(code, 0)
        serve.assert_not_called()
        self.assertIn("already running at http://127.0.0.1:11440", lines[0])
        self.assertEqual([c for c in calls if c[0] == "write_state"], [])

    def test_background_prints_nothing(self):
        _, _, _, lines, _ = self._serve(["--background"])
        self.assertEqual(lines, [])

    def test_the_stop_command_asks_first_and_only_then_sets_the_stop_flag(self):
        control = homeport.Control()
        actions = homeport._action_ports(_ports(), None, control)
        from agl.app import homeport_actions
        with mock.patch.object(homeport, "_state", return_value={}):
            self.assertIn("ask", homeport_actions.run("stop", False, ports=actions))
            self.assertFalse(control.stopping.is_set())
            self.assertIn("msg", homeport_actions.run("stop", True, ports=actions))
        self.assertTrue(control.stopping.is_set())

    def test_stop_command_goes_through_the_loopback_api_first_then_a_signal(self):
        fake, calls, box = _fake_module({"pid": 9, "page_port": 11436, "token": "t"})
        fake.request_stop = lambda saved: calls.append(("request_stop",)) or box.update(state=None) or True
        lines = []
        with mock.patch.object(homeport, "life", fake):
            self.assertEqual(homeport.main(["stop"], out=lines.append), 0)
        self.assertEqual([c[0] for c in calls], ["request_stop"])
        self.assertEqual(lines, ["Homeport stopped."])
        fake, calls, box = _fake_module({"pid": 9, "page_port": 11436, "token": "t"})
        fake.request_stop = lambda saved: False
        fake.signal_stop = lambda pid: calls.append(("signal_stop", pid)) or box.update(state=None)
        with mock.patch.object(homeport, "life", fake):
            homeport.main(["stop"], out=lines.append)
        self.assertEqual(calls, [("signal_stop", 9)])

    def test_stop_with_nothing_running_says_so_and_clears_a_stale_file(self):
        fake, calls, _ = _fake_module({"pid": 9, "page_port": 11436}, alive=False)
        lines = []
        with mock.patch.object(homeport, "life", fake):
            self.assertEqual(homeport.main(["stop"], out=lines.append), 0)
        self.assertEqual(lines, ["Homeport isn't running."])
        self.assertEqual(calls, [("delete_state",)])

    def test_stop_with_a_bad_ollama_base_still_stops_cleanly_when_nothing_runs(self):
        # The old stop never parsed OLLAMA_API_BASE. A port that is not a number must not crash it.
        fake, calls, _ = _fake_module({"pid": 9, "page_port": 11436}, alive=False)
        lines = []
        with mock.patch.dict(os.environ, {"OLLAMA_API_BASE": "http://localhost:abc"}), \
                mock.patch.object(homeport, "life", fake):
            self.assertEqual(homeport.main(["stop"], out=lines.append), 0)
        self.assertEqual(lines, ["Homeport isn't running."])
        self.assertEqual(calls, [("delete_state",)])


class OwnedOllama(unittest.TestCase):
    def test_owns_ollama_comes_from_the_state_file_and_dies_with_the_pid(self):
        with mock.patch.object(homeport, "life", _fake_module({"owns_ollama": True, "ollama_pid": 5}, alive=True)[0]):
            self.assertEqual(homeport._state()["owns_ollama"], True)
        with mock.patch.object(homeport, "life", _fake_module({"owns_ollama": True, "ollama_pid": 5}, alive=False)[0]):
            self.assertEqual(homeport._state()["owns_ollama"], False)
        facts = homeport._facts(_ports(), None, {"owns_ollama": True, "ollama_pid": 5})
        self.assertEqual((facts["owns_ollama"], facts["ollama_pid"]), (True, 5))
        self.assertEqual(facts["vram_after"](32768), "VRAM after: not reported")

    def test_an_ollama_homeport_did_not_start_is_refused_with_no_call(self):
        fake, calls, _ = _fake_module({"owns_ollama": False, "ollama_pid": 5})
        with mock.patch.object(homeport, "life", fake), self.assertRaises(OSError):
            homeport._restart_ollama(_ports(), homeport.Control(), "http://127.0.0.1:11434", "32k")
        self.assertEqual(calls, [])

    def test_the_login_toggle_saves_the_start_setting_only_when_it_worked(self):
        saved = []
        ports = _ports()
        ports.store.save = saved.append
        fake, _, _ = _fake_module()
        with mock.patch.object(homeport, "life", fake):
            self.assertTrue(homeport._set_login(ports, True)["on"])
            homeport._set_login(ports, False)
            fake.login_set = lambda on: {"available": False, "on": False, "reason": "no"}
            homeport._set_login(ports, True)
        self.assertEqual([s["start"] for s in saved], ["boot", "demand"])


class RequestStop(unittest.TestCase):
    def test_the_stop_request_carries_the_token_the_origin_and_the_json_type(self):
        seen = {}

        def get_json(url, *, timeout, headers=None, data=None):
            seen.update(url=url, headers=headers, data=json.loads(data))
            return {"msg": "Stopping."}

        self.assertTrue(plat.request_stop({"page_port": 11436, "token": "tok"}, get_json=get_json))
        self.assertEqual(seen["url"], "http://127.0.0.1:11436/api/run")
        self.assertEqual(seen["headers"], {"Content-Type": "application/json", "Origin": "http://127.0.0.1:11436",
                                           "X-Homeport-Token": "tok"})
        self.assertEqual(seen["data"], {"line": "stop", "confirm": True})
        self.assertFalse(plat.request_stop({"page_port": 11436}, get_json=get_json))
        self.assertFalse(plat.request_stop({"page_port": 1, "token": "t"}, get_json=lambda *a, **k: 1 / 0))


if __name__ == "__main__":
    unittest.main()
