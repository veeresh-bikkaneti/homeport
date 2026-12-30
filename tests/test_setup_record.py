"""Setup record and record-driven uninstall: setup writes a line for each thing it adds outside the repo, and
uninstall takes exactly those away again, leaving what was there before. The residue test compares the fake
home before setup with the fake home after uninstall: any difference fails."""
import os
import tempfile
import types
import unittest
from unittest import mock
from pathlib import Path

from agl.app import uninstall, uninstall_extras as extras
from agl.app.agent_claude import COPY_MARKER
from agl.core.paths import clear_repo, remove_tree, workspace_has_work
from agl.platform import ollama, setup_record

ON = {setup_record.SWITCH: "1"}


def snapshot(root):
    """Every file and folder under root with its content, as a dict."""
    found = {}
    for folder, dirs, files in os.walk(root):
        for name in dirs:
            found[os.path.relpath(os.path.join(folder, name), root)] = "<dir>"
        for name in files:
            path = os.path.join(folder, name)
            found[os.path.relpath(path, root)] = Path(path).read_text(encoding="utf-8")
    return found


class FakeSystem:
    """The machine side of uninstall: real file work in temp folders, fake Ollama and npm."""

    def __init__(self, data_dir, models=(), npm=(), local_work=False):
        self.data_dir, self.models, self.npm = data_dir, set(models), set(npm)
        self.local_work, self.winget = local_work, []
        self.after_exit = None
        self.stop_server = self.remove_startup = None

    def read_record(self, _data_dir=None):
        return setup_record.read_record(self.data_dir)

    def ollama_tags(self):
        return sorted(self.models)

    def ollama_rm(self, tag):
        self.models.discard(tag)
        return True

    def npm_uninstall(self, pkg):
        self.npm.discard(pkg)
        return True

    def winget_uninstall(self, package_id):
        self.winget.append(package_id)
        return True

    def restore_config(self, target, backup):
        os.replace(backup, target)
        return True

    def remove_path(self, path):
        remove_tree(path)
        return not os.path.lexists(path)

    def has_local_work(self, _project_dir):
        return self.local_work

    def is_git_checkout(self, _project_dir):
        return True


class RecordTests(unittest.TestCase):
    def test_nothing_is_written_without_the_launcher_switch(self):
        with tempfile.TemporaryDirectory() as tmp:
            setup_record.record_setup("model", "a:1", data_dir=tmp, env={})
            self.assertIsNone(setup_record.read_record(tmp))

    def test_lines_read_back_oldest_first_and_bad_lines_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            setup_record.record_setup("model", "a:1", data_dir=tmp, env=ON)
            setup_record.record_setup("nonsense", "x", data_dir=tmp, env=ON)
            with open(setup_record.record_path(tmp), "a", encoding="utf-8") as f:
                f.write("not json\n")
            setup_record.record_setup("config", "/c.json", backup="/c.json.bak", data_dir=tmp, env=ON)
            got = setup_record.read_record(tmp)
            self.assertEqual([(e["kind"], e["target"], e.get("backup")) for e in got],
                             [("model", "a:1", None), ("config", "/c.json", "/c.json.bak")])


class StartRecordTests(unittest.TestCase):
    def test_a_launcher_run_starts_an_empty_record_so_the_install_is_not_older(self):
        with tempfile.TemporaryDirectory() as data:
            setup_record.start_record(data, env=ON)
            self.assertEqual(setup_record.read_record(data), [])

    def test_without_the_switch_no_record_is_started(self):
        with tempfile.TemporaryDirectory() as data:
            setup_record.start_record(data, env={})
            self.assertIsNone(setup_record.read_record(data))

    def test_an_existing_record_keeps_its_lines(self):
        with tempfile.TemporaryDirectory() as data:
            setup_record.record_setup("model", "a-ctx16k", data_dir=data, env=ON)
            setup_record.start_record(data, env=ON)
            self.assertEqual([e["target"] for e in setup_record.read_record(data)], ["a-ctx16k"])


class CopyRecordTests(unittest.TestCase):
    """A -ctx copy the user already had is theirs: making it again must not put it in the record."""

    def _copy(self, existing):
        seen = []
        run = lambda cmd, **k: types.SimpleNamespace(returncode=0, stdout="", stderr="")
        show = lambda tag: {"template": "t"} if tag in existing else {}
        with mock.patch("agl.platform.setup_record.record_setup", lambda *a, **k: seen.append(a)):
            self.assertIsNone(ollama.create_copy("qwen2.5:14b", "qwen2.5:14b-ctx16k", 16384, run=run, show_fn=show, replace=True))
        return seen

    def test_a_new_copy_is_recorded(self):
        self.assertEqual(self._copy({"qwen2.5:14b"}), [("model", "qwen2.5:14b-ctx16k")])

    def test_a_copy_that_was_already_there_is_not_recorded(self):
        self.assertEqual(self._copy({"qwen2.5:14b", "qwen2.5:14b-ctx16k"}), [])


class RecordNameTests(unittest.TestCase):
    def test_uninstall_removes_the_file_the_recorder_writes(self):
        self.assertEqual(uninstall.RECORD_FILE_NAMES, (setup_record.RECORD_NAME,))


class LifeFileNameTests(unittest.TestCase):
    def test_uninstall_removes_the_background_start_files(self):
        from agl.platform import homeport_life
        self.assertEqual(uninstall.LIFE_FILE_NAMES, (homeport_life.STATE_NAME,))
        self.assertIn("logs", uninstall.DATA_SUBFOLDER_NAMES)
        self.assertEqual(homeport_life.start_log_path(env={"HOMEPORT_HOME": "/d"}).parent.name, "logs")


class PlanTests(unittest.TestCase):
    HOME, REPO = "/h/user", "/h/user/source/repos/homeport"

    def test_first_line_for_a_file_decides_restore_or_remove(self):
        record = [{"kind": "config", "target": "/h/user/.pi/a.json"},
                  {"kind": "config", "target": "/h/user/.pi/a.json", "backup": "/h/user/.pi/a.json.bak"},
                  {"kind": "config", "target": "/h/user/.vs/b.json", "backup": "/h/user/.vs/b.json.bak"}]
        p = extras.plan(record, home=self.HOME, project_dir=self.REPO)
        self.assertEqual(p["restore"], [("/h/user/.vs/b.json", "/h/user/.vs/b.json.bak")])
        self.assertEqual(p["remove"], ["/h/user/.pi/a.json", "/h/user/.pi/a.json.bak"])

    def test_home_a_folder_holding_it_and_the_repo_are_never_removed(self):
        record = [{"kind": "folder", "target": t} for t in ("/h/user", "/h", "/", self.REPO, "/h/user/.claude-local")]
        p = extras.plan(record, home=self.HOME, project_dir=self.REPO)
        self.assertEqual(p["folders"], ["/h/user/.claude-local"])

    def test_without_a_record_no_model_goes_and_ctx_copies_are_only_listed(self):
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, ".claude-local"))
            Path(home, ".claude-local", COPY_MARKER).write_text("x", encoding="utf-8")
            p = extras.plan(None, home=home, project_dir=self.REPO,
                            tags=["qwen2.5:14b", "qwen2.5:14b-ctx32k", "mine:latest"])
            self.assertEqual(p["models"], [])
            self.assertEqual(p["folders"], [os.path.join(home, ".claude-local")])
            self.assertIn("ollama rm qwen2.5:14b-ctx32k", "\n".join(extras.manual_lines(p)))

    def test_programs_uninstall_cannot_remove_get_their_exact_line(self):
        p = extras.plan([{"kind": "app", "target": "python"}, {"kind": "app", "target": "ollama"}],
                        home=self.HOME, project_dir=self.REPO)
        text = "\n".join(extras.manual_lines(p))
        self.assertIn("winget uninstall -e --id Python.Python.3.12", text)
        self.assertNotIn("ollama", text)


class RepoFolderTests(unittest.TestCase):
    def test_clear_repo_keeps_a_workspace_with_the_users_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "homeport")
            (root / "agl").mkdir(parents=True)
            (root / "workspace").mkdir()
            (root / "workspace" / ".gitkeep").write_text("", encoding="utf-8")
            self.assertFalse(workspace_has_work(root))
            (root / "workspace" / "mine.py").write_text("x", encoding="utf-8")
            self.assertTrue(workspace_has_work(root))
            self.assertEqual(clear_repo(str(root)), [])
            self.assertEqual(sorted(os.listdir(root)), ["workspace"])

    def test_clear_repo_removes_the_folder_when_the_workspace_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "homeport")
            (root / "workspace").mkdir(parents=True)
            (root / "run.py").write_text("x", encoding="utf-8")
            self.assertEqual(clear_repo(str(root)), [])
            self.assertFalse(root.exists())


class ResidueTests(unittest.TestCase):
    """Setup, then uninstall: the fake home is exactly as it was before setup, and the repo folder is gone."""

    def _setup(self, home, repo, data):
        os.makedirs(os.path.join(home, ".vscode"))
        Path(home, ".vscode", "settings.json").write_text('{"mine": 1}', encoding="utf-8")
        before = snapshot(home)
        record = lambda *a, **k: setup_record.record_setup(*a, data_dir=data, env=ON, **k)
        # what setup does, each change recorded at the moment it is made
        user_file = Path(home, ".vscode", "settings.json")
        backup = Path(str(user_file) + ".bak-antigravity-local")
        backup.write_text(user_file.read_text(encoding="utf-8"), encoding="utf-8")
        user_file.write_text('{"mine": 1, "homeport": 1}', encoding="utf-8")
        record("config", user_file, backup=backup)
        new_file = Path(home, ".pi", "agent", "models.json")
        new_file.parent.mkdir(parents=True)
        new_file.write_text("{}", encoding="utf-8")
        record("config", new_file)
        record("folder", Path(home, ".pi"))
        local = Path(home, ".claude-local")
        record("folder", local)
        local.mkdir()
        (local / COPY_MARKER).write_text("x", encoding="utf-8")
        record("model", "qwen2.5:14b")
        record("model", "qwen2.5:14b-ctx16k")
        record("npm", "opencode-ai")
        record("app", "ollama")
        for rel in ("venv/bin", "logs", "agl/__pycache__", "workspace"):
            os.makedirs(os.path.join(repo, rel))
        Path(repo, "workspace", ".gitkeep").write_text("", encoding="utf-8")
        Path(repo, ".env").write_text("X=1", encoding="utf-8")
        return before

    def test_uninstall_leaves_no_residue(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            repo = os.path.join(home, "source", "repos", "homeport")
            data = os.path.join(home, ".homeport")
            os.makedirs(repo)
            before = self._setup(home, repo, data)
            for rel in ("source", os.path.join("source", "repos"), os.path.join("source", "repos", "homeport")):
                del before[rel]
            system = FakeSystem(data, models=["qwen2.5:14b", "qwen2.5:14b-ctx16k", "users:7b"], npm=["opencode-ai"])
            lines = []
            code = uninstall.run_uninstall(project_dir=repo, data_dir=data, yes=True, out=lines.append,
                                           home=home, windows=False, system=system)
            self.assertEqual(code, 0)
            self.assertFalse(os.path.exists(repo), "\n".join(lines))
            after = snapshot(home)
            for rel in ("source", os.path.join("source", "repos")):
                after.pop(rel, None)
            self.assertEqual(after, before, "\n".join(lines))
            self.assertEqual(system.models, {"users:7b"})
            self.assertEqual(system.npm, set())
            self.assertEqual(system.winget, ["Ollama.Ollama"])

    def test_a_pc_that_had_everything_keeps_its_models(self):
        """Re-test 2026-12-14: setup added nothing outside the repo, and uninstall then went for a -ctx copy
        the user made before Homeport. A started record that stays empty removes no model."""
        for started in (True, False):
            with self.subTest(started=started), tempfile.TemporaryDirectory() as tmp:
                home = os.path.join(tmp, "home")
                repo = os.path.join(home, "repo")
                data = os.path.join(home, ".homeport")
                os.makedirs(repo)
                if started:
                    setup_record.start_record(data, env=ON)
                theirs = {"qwen2.5:14b", "qwen2.5:14b-ctx16k", "qwen2.5:14b-omb-32k"}
                system = FakeSystem(data, models=theirs)
                lines = []
                code = uninstall.run_uninstall(project_dir=repo, data_dir=data, yes=True, out=lines.append,
                                               home=home, windows=False, system=system)
                self.assertEqual(code, 0)
                self.assertEqual(system.models, theirs, "\n".join(lines))

    def test_unpushed_work_keeps_the_repo_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            repo = os.path.join(home, "source", "repos", "homeport")
            data = os.path.join(home, ".homeport")
            os.makedirs(repo)
            self._setup(home, repo, data)
            lines = []
            uninstall.run_uninstall(project_dir=repo, data_dir=data, yes=True, out=lines.append, home=home,
                                    windows=False, system=FakeSystem(data, local_work=True))
            self.assertTrue(os.path.isdir(os.path.join(repo, "workspace")))
            self.assertIn("Kept: the repo folder", "\n".join(lines))

    def test_windows_hands_the_repo_folder_to_the_cleaner(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            repo = os.path.join(home, "repo")
            data = os.path.join(home, ".homeport")
            os.makedirs(repo)
            self._setup(home, repo, data)
            calls = []
            system = FakeSystem(data)
            system.after_exit = lambda root, paths, clear_root=False: calls.append((root, clear_root))
            uninstall.run_uninstall(project_dir=repo, data_dir=data, yes=True, out=lambda *_: None, home=home,
                                    windows=True, system=system)
            self.assertEqual(calls, [(repo, True)])
            self.assertTrue(os.path.isdir(repo))  # the cleaner removes it after this process exits


class CleanerClearRootTests(unittest.TestCase):
    def test_the_cleaner_removes_the_repo_folder_with_the_flag(self):
        from agl.platform import cleaner
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "homeport")
            os.makedirs(os.path.join(root, "venv"))
            os.makedirs(os.path.join(root, "workspace"))
            self.assertEqual(cleaner.main([root, "0", cleaner.CLEAR_ROOT, os.path.join(root, "venv")]), 0)
            self.assertFalse(os.path.exists(root))

    def test_after_exit_passes_the_flag_and_starts_above_the_repo(self):
        from unittest import mock

        from agl.platform import cleaner
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "homeport")
            with mock.patch.object(cleaner.subprocess, "Popen") as popen:
                cleaner.after_exit(root, [], pid=7, clear_root=True)
            argv, kwargs = popen.call_args[0][0], popen.call_args[1]
            self.assertEqual(argv[-3:], [root, "7", cleaner.CLEAR_ROOT])
            self.assertIn("-B", argv)
            self.assertEqual(kwargs["cwd"], tmp)


class OllamaInstallTests(unittest.TestCase):
    def _ports(self, answer, setup_only=False, which=("winget",)):
        from agl.app import server
        calls, recorded = [], []
        ports = types.SimpleNamespace(
            IS_WIN=True, _SETUP_ONLY=setup_only, input_fn=lambda _p: answer,
            shutil=types.SimpleNamespace(which=lambda name: name if name in which else None),
            process=types.SimpleNamespace(call=lambda argv: calls.append(argv) or 0),
            state=types.SimpleNamespace(record_setup=lambda *a, **k: recorded.append(a)),
            os=types.SimpleNamespace(environ={}, path=os.path, pathsep=os.pathsep))
        return server, ports, calls, recorded

    def test_a_typed_y_installs_and_records_ollama(self):
        server, ports, calls, recorded = self._ports("y")
        server._install_ollama(ports, lambda *_: None)
        self.assertEqual(calls, [server.OLLAMA_WINGET])
        self.assertEqual(recorded, [("app", "ollama")])

    def test_runs_that_cannot_ask_or_a_no_install_nothing(self):
        for answer, setup_only in (("", False), ("y", True)):
            server, ports, calls, recorded = self._ports(answer, setup_only)
            self.assertIsNone(server._install_ollama(ports, lambda *_: None))
            self.assertEqual((calls, recorded), ([], []))


if __name__ == "__main__":
    unittest.main()


class ReadOnlyFileTests(unittest.TestCase):
    """Re-run 2026-12-14: the repo's .git folder (about 35 MB) stayed on Windows. Git's object files are
    read-only, and Windows refuses to delete a read-only file until the flag is cleared."""

    def test_a_refused_file_is_made_writable_and_deleted(self):
        from agl.core import paths
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, ".git", "objects", "pack", "pack-1.pack")
            target.parent.mkdir(parents=True)
            target.write_text("x", encoding="utf-8")
            real_remove, refused = os.remove, []

            def windows_remove(path):
                if not refused and str(path) == str(target):
                    refused.append(path)
                    raise PermissionError(13, "Access is denied")
                real_remove(path)

            with mock.patch.object(paths.os, "remove", windows_remove):
                remove_tree(os.path.join(tmp, ".git"))
            self.assertEqual(refused, [str(target)])
            self.assertFalse(os.path.exists(os.path.join(tmp, ".git")))


class StopWaitsTests(unittest.TestCase):
    """Re-run 2026-12-14: .homeport\\logs stayed. A Homeport that was asked to stop may still be exiting and
    holding its log, so the stop waits for the process to be gone."""

    def test_the_stop_waits_until_homeport_has_exited(self):
        from agl.platform import homeport_life
        alive = [True, True, False]
        naps = []
        with mock.patch.object(homeport_life, "read_state", return_value={"pid": 42}), \
                mock.patch.object(homeport_life, "request_stop", return_value=True), \
                mock.patch.object(homeport_life, "pid_alive", side_effect=lambda pid: alive.pop(0) if alive else False):
            homeport_life.stop_running(sleep=naps.append, clock=lambda: 0)
        self.assertEqual(naps, [0.25, 0.25])

    def test_the_wait_has_an_end(self):
        from agl.platform import homeport_life
        now = [0.0]

        def nap(seconds):
            now[0] += seconds

        with mock.patch.object(homeport_life, "read_state", return_value={"pid": 42}), \
                mock.patch.object(homeport_life, "request_stop", return_value=True), \
                mock.patch.object(homeport_life, "pid_alive", return_value=True), \
                mock.patch.object(homeport_life, "stop_pid"):
            homeport_life.stop_running(wait_seconds=2, sleep=nap, clock=lambda: now[0])
        self.assertGreaterEqual(now[0], 2)
        self.assertLess(now[0], 3)


class RepoLeftoverLineTests(unittest.TestCase):
    def test_the_windows_hand_off_names_the_folder_to_remove_by_hand(self):
        lines = []
        uninstall._hand_off(lambda *a, **k: None, r"C:\Users\u\source\repos\homeport", [], lines.append, True)
        self.assertIn(r'rmdir /s /q "C:\Users\u\source\repos\homeport"', "\n".join(lines))


class UninstallStopTests(unittest.TestCase):
    """Re-run 2026-12-14 (d4ac651): pressing y made workspace\\.agl\\memory\\index.sqlite. The uninstall's stop let
    Homeport save its memory index on the way out. `stop uninstall` stops without saving."""

    def test_the_command_runs_the_uninstall_stop(self):
        from agl.core import homeport_commands as commands
        decision = commands.decide("stop", "uninstall", {"state": "READY"})
        self.assertEqual((decision["run"], decision["arg"]), ("stop", "uninstall"))

    def test_the_uninstall_stop_cuts_and_skips_the_save(self):
        from agl.app import homeport_actions
        done = []
        ports = types.SimpleNamespace(cut_now=lambda: done.append("cut"), skip_save=lambda: done.append("skip"),
                                      request_stop=lambda: done.append("stop"))
        homeport_actions._stop("uninstall", ports, {})
        self.assertEqual(done, ["cut", "skip", "stop"])

    def test_a_skipped_save_writes_no_index(self):
        from agl.app import homeport_facts, homeport_serve
        control = homeport_facts.Control(project="C:/p")
        control.no_save = True
        host = types.SimpleNamespace(life=types.SimpleNamespace(
            SAVE_TIMEOUT_S=60, index_memory=lambda *a, **k: self.fail("the index was saved")))
        homeport_serve._save_index(host, control)

    def test_uninstall_asks_for_the_uninstall_stop(self):
        from agl.platform import homeport_life
        lines = []
        with mock.patch.object(homeport_life, "read_state", return_value={"pid": 42}), \
                mock.patch.object(homeport_life, "request_stop", side_effect=lambda saved, line="stop": lines.append(line) or True), \
                mock.patch.object(homeport_life, "pid_alive", return_value=False):
            homeport_life.stop_running(sleep=lambda s: None, clock=lambda: 0)
        self.assertEqual(lines, ["stop uninstall"])


class WorkspaceIndexTests(unittest.TestCase):
    def test_an_index_alone_is_not_the_users_work_and_goes_with_the_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "homeport")
            index = Path(repo, "workspace", ".agl", "memory", "index.sqlite")
            index.parent.mkdir(parents=True)
            index.write_text("x", encoding="utf-8")
            Path(repo, "workspace", ".gitkeep").write_text("", encoding="utf-8")
            self.assertFalse(workspace_has_work(repo))
            self.assertEqual(clear_repo(repo), [])
            self.assertFalse(os.path.exists(repo))

    def test_with_user_files_the_workspace_stays_and_only_the_index_goes(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "homeport")
            index = Path(repo, "workspace", ".agl", "memory", "index.sqlite")
            index.parent.mkdir(parents=True)
            index.write_text("x", encoding="utf-8")
            Path(repo, "workspace", "hello.py").write_text("print('hi')", encoding="utf-8")
            self.assertEqual(clear_repo(repo), [])
            self.assertTrue(os.path.isfile(os.path.join(repo, "workspace", "hello.py")))
            self.assertFalse(os.path.exists(os.path.join(repo, "workspace", ".agl", "memory")))


def _demo_repo(tmp, page="<html>dark</html>"):
    repo = os.path.join(tmp, "homeport")
    ws = Path(repo, "workspace")
    ws.mkdir(parents=True)
    Path(ws, ".gitkeep").write_text("", encoding="utf-8")
    Path(ws, "index.html").write_text(page, encoding="utf-8")
    return repo, ws


class DemoPageTests(unittest.TestCase):
    """Re-run 3 2026-12-14 (9eca900): the clone stayed, holding only the setup demo's workspace/index.html, and
    the closing line's rmdir /s /q would have deleted a kept workspace."""

    def test_an_unchanged_demo_page_goes_with_the_repo(self):
        from agl.core.paths import mark_demo_page
        with tempfile.TemporaryDirectory() as tmp:
            repo, ws = _demo_repo(tmp)
            mark_demo_page(str(ws))
            self.assertFalse(workspace_has_work(repo))
            self.assertEqual(clear_repo(repo), [])
            self.assertFalse(os.path.exists(repo))

    def test_a_changed_demo_page_stays_and_the_mark_goes(self):
        from agl.core.paths import mark_demo_page
        with tempfile.TemporaryDirectory() as tmp:
            repo, ws = _demo_repo(tmp)
            mark_demo_page(str(ws))
            Path(ws, "index.html").write_text("<html>mine now</html>", encoding="utf-8")
            self.assertTrue(workspace_has_work(repo))
            self.assertEqual(clear_repo(repo), [])
            self.assertEqual(Path(ws, "index.html").read_text(encoding="utf-8"), "<html>mine now</html>")
            self.assertFalse(os.path.exists(os.path.join(str(ws), ".agl")))

    def test_a_page_with_no_mark_is_the_users(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, ws = _demo_repo(tmp)
            self.assertTrue(workspace_has_work(repo))
            clear_repo(repo)
            self.assertTrue(os.path.isfile(os.path.join(str(ws), "index.html")))

    def test_beside_user_files_the_unchanged_page_still_goes(self):
        from agl.core.paths import mark_demo_page
        with tempfile.TemporaryDirectory() as tmp:
            repo, ws = _demo_repo(tmp)
            mark_demo_page(str(ws))
            Path(ws, "app.py").write_text("print('hi')", encoding="utf-8")
            self.assertEqual(clear_repo(repo), [])
            self.assertEqual(sorted(os.listdir(str(ws))), [".gitkeep", "app.py"])

    def test_no_page_means_no_mark(self):
        from agl.core.paths import mark_demo_page
        with tempfile.TemporaryDirectory() as tmp:
            mark_demo_page(tmp)
            self.assertEqual(os.listdir(tmp), [])

    def test_with_a_kept_workspace_the_hand_off_prints_no_rmdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, ws = _demo_repo(tmp)
            lines = []
            uninstall._hand_off(lambda *a, **k: None, repo, [], lines.append, True)
            text = "\n".join(lines)
            self.assertNotIn("rmdir /s /q", text)
            self.assertIn("keep workspace", text)
