"""Uninstall leaves less behind: default data folder cleanup, models named as manual steps, and the
Windows detached cleaner for the venv and __pycache__ folders. Every test uses a temp HOME and
fakes; the one test that starts a real process is marked @real_tool."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from agl.app import uninstall
from agl.core.paths import is_under, remove_tree as real_remove_tree
from agl.platform import cleaner
from real_tool import real_tool  # noqa: E402


class ManualModelTests(unittest.TestCase):
    def test_models_are_named_by_a_placeholder_never_a_real_tag(self):
        text = "\n".join(uninstall.MANUAL_LINES)
        self.assertIn("ollama list", text)
        self.assertIn("ollama rm <name>", text)
        self.assertIsNone(re.search(r"ollama rm (?!<name>)", text), "no model tag may be hardcoded")

    def test_uninstall_never_runs_ollama(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("subprocess.Popen") as popen:
            uninstall.run_uninstall(project_dir=tmp, data_dir=None, yes=True,
                                    out=lambda *_: None, stop_server=lambda: None,
                                    remove_startup=lambda: None)
            popen.assert_not_called()


def _write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def _layout(tmp, name=".homeport"):
    """A fake home with a default-looking data folder and a fake repo. Never the real home."""
    home = os.path.join(tmp, "home")
    data = os.path.join(home, name)
    project = os.path.join(tmp, "repo")
    _write(os.path.join(project, "venv", "lib.txt"))
    _write(os.path.join(project, "workspace", "mine.txt"))
    _write(os.path.join(data, "ledger.jsonl"))
    _write(os.path.join(data, "personas", "ada", "persona.json"))
    _write(os.path.join(data, "cache", "model.bin"))
    return home, data, project


def _run(project, data, home, lines, yes=True, answer="n"):
    return uninstall.run_uninstall(project_dir=project, data_dir=data, yes=yes, home=home,
                                   input_fn=lambda prompt: answer, out=lines.append,
                                   stop_server=lambda: None, remove_startup=lambda: None)


class DefaultFolderTests(unittest.TestCase):
    def test_default_folder_loses_personas_cache_and_known_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            _write(os.path.join(data, "notes.txt"))  # a file Homeport does not know
            lines = []
            self.assertEqual(_run(project, data, home, lines), 0)
            self.assertFalse(os.path.lexists(os.path.join(data, "personas")))
            self.assertFalse(os.path.lexists(os.path.join(data, "cache")))
            self.assertFalse(os.path.lexists(os.path.join(data, "ledger.jsonl")))
            self.assertTrue(os.path.isfile(os.path.join(data, "notes.txt")), "unknown files stay")
            self.assertTrue(os.path.isdir(data), "a folder with an unknown file stays")
            self.assertIn(f"Kept in {data}", "\n".join(lines))
            self.assertTrue(os.path.isfile(os.path.join(project, "workspace", "mine.txt")))

    def test_default_folder_is_removed_once_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            self.assertEqual(_run(project, data, home, []), 0)
            self.assertFalse(os.path.lexists(data))

    def test_antigravity_local_default_gets_the_same_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp, name=".antigravity-local")
            self.assertEqual(_run(project, data, home, []), 0)
            self.assertFalse(os.path.lexists(data))

    def test_preview_lists_personas_and_cache_and_removes_nothing_on_no(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            lines = []
            self.assertEqual(_run(project, data, home, lines, yes=False, answer="n"), 1)
            joined = "\n".join(lines)
            self.assertIn(os.path.join(data, "personas"), joined)
            self.assertIn(os.path.join(data, "cache"), joined)
            self.assertTrue(os.path.isfile(os.path.join(data, "personas", "ada", "persona.json")))
            self.assertTrue(os.path.isfile(os.path.join(data, "cache", "model.bin")))

    def test_custom_folder_keeps_personas_and_cache_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, _, project = _layout(tmp)
            custom = os.path.join(tmp, "custom-data")
            _write(os.path.join(custom, "ledger.jsonl"))
            _write(os.path.join(custom, "personas", "ada", "persona.json"))
            _write(os.path.join(custom, "cache", "model.bin"))
            lines = []
            self.assertEqual(_run(project, custom, home, lines), 0)
            self.assertFalse(os.path.lexists(os.path.join(custom, "ledger.jsonl")))
            self.assertTrue(os.path.isfile(os.path.join(custom, "personas", "ada", "persona.json")))
            self.assertTrue(os.path.isfile(os.path.join(custom, "cache", "model.bin")))
            self.assertIn("personas and cache folders stay", "\n".join(lines))

    def test_a_folder_named_like_the_default_elsewhere_is_custom(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, _, project = _layout(tmp)
            elsewhere = os.path.join(tmp, "other", ".homeport")
            _write(os.path.join(elsewhere, "personas", "ada", "persona.json"))
            _run(project, elsewhere, home, [])
            self.assertTrue(os.path.isfile(os.path.join(elsewhere, "personas", "ada", "persona.json")))


class LinkTests(unittest.TestCase):
    def _link(self, target, link):
        try:
            os.symlink(target, link, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"cannot create a link here: {error}")

    def test_link_inside_personas_is_unlinked_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            outside = os.path.join(tmp, "outside")
            _write(os.path.join(outside, "keep.txt"))
            link = os.path.join(data, "personas", "ada", "shared")
            self._link(outside, link)
            _run(project, data, home, [])
            self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))
            self.assertFalse(os.path.lexists(link))

    def test_personas_folder_that_is_a_link_is_unlinked_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            outside = os.path.join(tmp, "outside")
            _write(os.path.join(outside, "keep.txt"))
            shutil.rmtree(os.path.join(data, "personas"))
            self._link(outside, os.path.join(data, "personas"))
            _run(project, data, home, [])
            self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))
            self.assertFalse(os.path.lexists(os.path.join(data, "personas")))

    def test_data_folder_that_is_a_link_is_never_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, _, project = _layout(tmp)
            target = os.path.join(tmp, "elsewhere")
            _write(os.path.join(target, "ledger.jsonl"))
            _write(os.path.join(target, "keep.txt"))
            link = os.path.join(home, ".homeport")
            shutil.rmtree(link)
            self._link(target, link)
            lines = []
            _run(project, link, home, lines)
            self.assertTrue(os.path.isfile(os.path.join(target, "ledger.jsonl")))
            self.assertTrue(os.path.isfile(os.path.join(target, "keep.txt")))

    def test_junction_inside_personas_is_unlinked_not_followed(self):
        if sys.platform != "win32":
            self.skipTest("Windows junction test")
        import _winapi
        with tempfile.TemporaryDirectory() as tmp:
            home, data, project = _layout(tmp)
            outside = os.path.join(tmp, "outside")
            _write(os.path.join(outside, "keep.txt"))
            junction = os.path.join(data, "personas", "ada", "shared")
            _winapi.CreateJunction(outside, junction)
            _run(project, data, home, [])
            self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))
            self.assertFalse(os.path.lexists(junction))


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _repo(tmp):
    project = os.path.join(tmp, "repo")
    for rel in ("venv/lib.txt", "agl/app/__pycache__/x.pyc", "tests/__pycache__/y.pyc",
                "workspace/__pycache__/mine.pyc", ".git/__pycache__/g.pyc",
                "node_modules/__pycache__/n.pyc"):
        _write(os.path.join(project, rel))
    return project


def _stub(name):
    return lambda *_: None


class RepoCacheTests(unittest.TestCase):
    def test_repo_caches_are_targets_but_workspace_git_and_node_modules_are_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            targets = uninstall.uninstall_targets(project)
            self.assertIn(os.path.join(project, "agl", "app", "__pycache__"), targets)
            self.assertIn(os.path.join(project, "tests", "__pycache__"), targets)
            self.assertFalse(any(os.sep + "workspace" + os.sep in t for t in targets))
            self.assertFalse(any(".git" in t or "node_modules" in t for t in targets))

    def test_off_windows_venv_and_caches_go_in_process_and_workspace_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            later = []
            code = uninstall.run_uninstall(project_dir=project, yes=True, home=tmp, out=_stub("out"),
                                           stop_server=_stub("stop"), remove_startup=_stub("start"),
                                           after_exit=lambda root, paths: later.append(paths), windows=False)
            self.assertEqual(code, 0)
            self.assertFalse(os.path.lexists(os.path.join(project, "venv")))
            self.assertFalse(os.path.lexists(os.path.join(project, "agl", "app", "__pycache__")))
            self.assertEqual(later, [], "no cleaner off Windows")
            self.assertTrue(os.path.isfile(os.path.join(project, "workspace", "__pycache__", "mine.pyc")))
            self.assertTrue(os.path.isfile(os.path.join(project, ".git", "__pycache__", "g.pyc")))


class WindowsDeferralTests(unittest.TestCase):
    def test_venv_and_caches_wait_for_the_cleaner_and_nothing_inside_workspace_is_sent(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            calls, lines = [], []
            code = uninstall.run_uninstall(project_dir=project, yes=True, home=tmp, out=lines.append,
                                           stop_server=_stub("stop"), remove_startup=_stub("start"),
                                           after_exit=lambda root, paths: calls.append((root, list(paths))),
                                           windows=True)
            self.assertEqual(code, 0)
            self.assertEqual(len(calls), 1)
            root, paths = calls[0]
            self.assertEqual(root, project)
            self.assertIn(os.path.join(project, "venv"), paths)
            self.assertIn(os.path.join(project, "agl", "app", "__pycache__"), paths)
            self.assertTrue(all(is_under(p, project) for p in paths))
            self.assertFalse(any("workspace" in p for p in paths))
            self.assertTrue(os.path.isfile(os.path.join(project, "venv", "lib.txt")), "in-process removal skipped it")
            self.assertIn("background cleaner", "\n".join(lines))

    def test_preview_says_so_and_answering_no_starts_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            calls, lines = [], []
            code = uninstall.run_uninstall(project_dir=project, yes=False, home=tmp, out=lines.append,
                                           input_fn=lambda prompt: "n", stop_server=_stub("stop"),
                                           remove_startup=_stub("start"),
                                           after_exit=lambda root, paths: calls.append(paths), windows=True)
            self.assertEqual(code, 1)
            self.assertEqual(calls, [])
            self.assertIn("after this program exits", "\n".join(lines))
            self.assertTrue(os.path.isfile(os.path.join(project, "venv", "lib.txt")))
            self.assertTrue(os.path.isfile(os.path.join(project, "agl", "app", "__pycache__", "x.pyc")))

    def test_a_cleaner_that_cannot_start_leaves_its_paths_reported(self):
        def cannot_start(root, paths):
            raise OSError("no interpreter")

        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            lines = []
            uninstall.run_uninstall(project_dir=project, yes=True, home=tmp, out=lines.append,
                                    stop_server=_stub("stop"), remove_startup=_stub("start"),
                                    after_exit=cannot_start, windows=True)
            joined = "\n".join(lines)
            self.assertIn("could not be removed", joined)
            self.assertNotIn("are gone", joined)
            self.assertIn(os.path.join(project, "venv"), joined)


class CleanerSpawnTests(unittest.TestCase):
    def test_spawn_uses_the_base_interpreter_isolated_detached_and_windowless(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = _repo(tmp)
            venv = os.path.join(project, "venv")
            outside = os.path.join(tmp, "outside")
            with mock.patch.object(cleaner.subprocess, "Popen") as popen:
                cleaner.after_exit(project, [venv, outside, project], pid=4242)
            argv = popen.call_args.args[0]
            kwargs = popen.call_args.kwargs
            self.assertEqual(argv[0], getattr(sys, "_base_executable", sys.executable))
            self.assertIn("-I", argv)
            self.assertIn("from agl.platform import cleaner", argv[argv.index("-c") + 1])
            self.assertIn("4242", argv)
            self.assertEqual(argv[-1], venv, "outside paths and the root itself are dropped")
            self.assertEqual(kwargs["creationflags"], 0x08000000, "CREATE_NO_WINDOW")
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)

    def test_nothing_inside_the_repo_starts_no_cleaner(self):
        with mock.patch.object(cleaner.subprocess, "Popen") as popen:
            self.assertIsNone(cleaner.after_exit("/repo", ["/elsewhere/venv"]))
        popen.assert_not_called()


class CleanerMainTests(unittest.TestCase):
    def test_retries_a_locked_path_then_removes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "venv")
            _write(os.path.join(target, "lib.txt"))
            attempts = []

            def locked_twice(path):
                attempts.append(path)
                if len(attempts) < 3:
                    raise OSError("locked")
                real_remove_tree(path)

            with mock.patch.object(cleaner, "remove_tree", side_effect=locked_twice), \
                    mock.patch.object(cleaner.time, "sleep"):
                self.assertEqual(cleaner.main([tmp, "0", target]), 0)
            self.assertEqual(len(attempts), 3)
            self.assertFalse(os.path.lexists(target))

    def test_gives_up_when_the_retry_window_is_over(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "venv")
            _write(os.path.join(target, "lib.txt"))
            with mock.patch.object(cleaner, "remove_tree", side_effect=OSError("locked")), \
                    mock.patch.object(cleaner, "RETRY_SECONDS", 0), mock.patch.object(cleaner.time, "sleep"):
                self.assertEqual(cleaner.main([tmp, "0", target]), 1)
            self.assertTrue(os.path.isfile(os.path.join(target, "lib.txt")))

    def test_never_touches_a_path_outside_the_root_or_the_root_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "repo")
            outside = os.path.join(tmp, "outside")
            _write(os.path.join(outside, "keep.txt"))
            _write(os.path.join(root, "keep.txt"))
            self.assertEqual(cleaner.main([root, "0", outside, root]), 0)
            self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))
            self.assertTrue(os.path.isfile(os.path.join(root, "keep.txt")))


class RealCleanerTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "the detached cleaner is Windows only")
    @real_tool
    def test_real_cleaner_removes_a_folder_after_the_pid_exits(self):
        # The cleaner imports agl from the repo root, so the target folder sits inside it.
        work = tempfile.mkdtemp(prefix="uninstall-cleaner-test-", dir=REPO_ROOT)
        try:
            target = os.path.join(work, "venv")
            _write(os.path.join(target, "lib.txt"))
            child = subprocess.Popen([sys.executable, "-c", "pass"])
            child.wait()
            proc = cleaner.after_exit(REPO_ROOT, [target], pid=child.pid)
            self.assertEqual(proc.wait(timeout=120), 0)
            self.assertFalse(os.path.lexists(target))
        finally:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
