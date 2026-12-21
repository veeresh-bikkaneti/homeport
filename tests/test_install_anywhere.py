"""Tests for install-anywhere (#276, #277, #278): data/models prompt, env record/restore, direct run.py
recording, and removing personas/cache from a custom data folder created by Homeport."""
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

import run
from agl.app import bootstrap, uninstall, uninstall_extras as extras
from agl.platform import setup_record, uninstall_ops


def _write(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class _FakeState:
    def __init__(self, *, existing_record=None, old_envs=None):
        self._existing_record = existing_record
        self.old_envs = dict(old_envs or {})
        self.set_calls = []
        self.recorded = []
        self.started = 0

    def read_record(self):
        return self._existing_record

    def set_user_env(self, name, value):
        self.set_calls.append((name, value))
        if name in self.old_envs:
            return True, self.old_envs[name]
        return False, None

    def start_record(self):
        self.started += 1

    def record_setup(self, kind, target, *, backup=None):
        self.recorded.append((kind, target, backup))


def _fake_ports(state, *, is_win=True, env=None, running=True, models=()):
    env_map = dict(env or {})
    return types.SimpleNamespace(
        IS_WIN=is_win,
        state=state,
        environ_copy=lambda: dict(env_map),
        ollama=types.SimpleNamespace(check_service=lambda: running, installed_models=lambda: set(models)),
    )


class ModelsFolderTests(unittest.TestCase):
    """OLLAMA_MODELS moves only when that can't hide models the user already has (never re-pull)."""

    def _run(self, ports):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(bootstrap, "default_data_dir", return_value=os.path.join(tmp, "homeport-data")):
            lines = []
            bootstrap.choose_data_dir(project_dir=tmp, ports=ports, out=lines.append, input_fn=lambda _p: "")
            moved = "OLLAMA_MODELS" in os.environ
        return [n for n, _v in ports.state.set_calls], "\n".join(lines), moved

    def test_installed_models_keep_their_folder(self):
        names, text, moved = self._run(_fake_ports(_FakeState(), models=("qwen2.5:14b", "gemma2:27b")))
        self.assertEqual(names, ["HOMEPORT_HOME"])
        self.assertFalse(moved)
        self.assertIn("Left OLLAMA_MODELS as it is: Ollama already has 2 model(s)", text)

    def test_ollama_installed_but_not_running_keeps_the_folder(self):
        with mock.patch.object(bootstrap.shutil, "which", return_value="ollama.exe"):
            names, text, _moved = self._run(_fake_ports(_FakeState(), running=False))
        self.assertEqual(names, ["HOMEPORT_HOME"])
        self.assertIn("installed but not running", text)

    def test_no_ollama_yet_moves_the_folder(self):
        with mock.patch.object(bootstrap.shutil, "which", return_value=None):
            names, _text, moved = self._run(_fake_ports(_FakeState(), running=False))
        self.assertEqual(names, ["HOMEPORT_HOME", "OLLAMA_MODELS"])
        self.assertTrue(moved)

    def test_running_ollama_with_no_models_moves_the_folder(self):
        names, _text, moved = self._run(_fake_ports(_FakeState()))
        self.assertEqual(names, ["HOMEPORT_HOME", "OLLAMA_MODELS"])
        self.assertTrue(moved)


class ChooseDataDirTests(unittest.TestCase):
    def test_default_data_dir_uses_clone_drive(self):
        if sys.platform != "win32":
            self.skipTest("Windows drive-letter check")
        got = bootstrap.default_data_dir(r"X:\homeport")
        self.assertEqual(got, r"X:\homeport-data")

    def test_enter_keeps_default_sets_both_vars_and_records_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            chosen_base = os.path.join(tmp, "homeport-data")
            state = _FakeState(old_envs={"OLLAMA_MODELS": r"C:\old-models"})
            ports = _fake_ports(state, env={})
            lines = []
            with mock.patch.dict(os.environ, {}, clear=True), \
                 mock.patch.object(bootstrap, "default_data_dir", return_value=chosen_base):
                got = bootstrap.choose_data_dir(
                    project_dir=tmp, ports=ports, out=lines.append, input_fn=lambda _p: "")
                self.assertEqual(got, chosen_base)
                self.assertEqual(os.environ["HOMEPORT_HOME"], chosen_base)
                self.assertEqual(os.environ["OLLAMA_MODELS"], os.path.join(chosen_base, "models"))
            self.assertEqual(state.set_calls, [
                ("HOMEPORT_HOME", chosen_base),
                ("OLLAMA_MODELS", os.path.join(chosen_base, "models")),
            ])
            self.assertEqual(state.started, 1)
            self.assertEqual(state.recorded, [
                ("folder", chosen_base, None),
                ("env", "HOMEPORT_HOME", None),
                ("env", "OLLAMA_MODELS", r"C:\old-models"),
            ])
            text = "\n".join(lines)
            self.assertIn("Set HOMEPORT_HOME=", text)
            self.assertIn("Set OLLAMA_MODELS=", text)
            self.assertIn("reads OLLAMA_MODELS only when it starts", text)
            self.assertFalse(os.path.exists(os.path.join(chosen_base, "models")),
                             "empty models/ folder is not pre-created")

    def test_yes_and_answers_take_default_and_say_so(self):
        for flag_name, flag_val in (("yes", True), ("answers", "answers.txt")):
            with self.subTest(flag=flag_name), tempfile.TemporaryDirectory() as tmp:
                chosen_base = os.path.join(tmp, "homeport-data")
                state = _FakeState()
                ports = _fake_ports(state, env={})
                lines = []
                args = types.SimpleNamespace(yes=(flag_name == "yes"), answers=(flag_val if flag_name == "answers" else None))
                asked = []
                with mock.patch.dict(os.environ, {}, clear=True), \
                     mock.patch.object(bootstrap, "default_data_dir", return_value=chosen_base):
                    got = bootstrap.choose_data_dir(
                        project_dir=tmp, ports=ports, out=lines.append,
                        input_fn=lambda p: (asked.append(p) or "nope"), args=args)
                self.assertEqual(got, chosen_base)
                self.assertEqual(asked, [], f"--{flag_name} must not consume an input line")
                self.assertIn(f"--{flag_name}: using default {chosen_base}", "\n".join(lines))

    def test_skips_when_homeport_home_already_set(self):
        state = _FakeState()
        ports = _fake_ports(state, env={"HOMEPORT_HOME": r"D:\already-set"})
        got = bootstrap.choose_data_dir(project_dir=r"X:\hp", ports=ports, out=lambda *_: None)
        self.assertIsNone(got)
        self.assertEqual(state.set_calls, [])

    def test_skips_when_record_already_exists(self):
        state = _FakeState(existing_record=[])
        ports = _fake_ports(state, env={})
        got = bootstrap.choose_data_dir(project_dir=r"X:\hp", ports=ports, out=lambda *_: None)
        self.assertIsNone(got)
        self.assertEqual(state.set_calls, [])

    def test_refuses_drive_root_without_setting_env(self):
        if sys.platform != "win32":
            self.skipTest("Windows drive-root check")
        state = _FakeState()
        ports = _fake_ports(state, env={})
        lines = []
        got = bootstrap.choose_data_dir(
            project_dir=r"X:\hp", ports=ports, out=lines.append, input_fn=lambda _p: "X:\\")
        self.assertIsNone(got)
        self.assertEqual(state.set_calls, [])
        self.assertIn("Cannot use", "\n".join(lines))


class EnvRecordAndRestoreTests(unittest.TestCase):
    def test_env_record_preserves_empty_string_backup_vs_unset(self):
        on = {setup_record.SWITCH: "1"}
        with tempfile.TemporaryDirectory() as tmp:
            setup_record.record_setup("env", "HOMEPORT_HOME", backup=None, data_dir=tmp, env=on)
            setup_record.record_setup("env", "OLLAMA_MODELS", backup="", data_dir=tmp, env=on)
            entries = setup_record.read_record(tmp)
            self.assertNotIn("backup", entries[0])
            self.assertIn("backup", entries[1])
            self.assertEqual(entries[1]["backup"], "")

    def test_extras_plan_and_apply_restore_env_vars(self):
        record = [
            {"kind": "env", "target": "HOMEPORT_HOME"},
            {"kind": "env", "target": "OLLAMA_MODELS", "backup": r"C:\old-models"},
        ]
        p = extras.plan(record, home=r"C:\Users\me", project_dir=r"X:\hp")
        self.assertEqual(p["envs"], [
            ("HOMEPORT_HOME", False, None),
            ("OLLAMA_MODELS", True, r"C:\old-models"),
        ])
        preview = "\n".join(extras.preview_lines(p))
        self.assertIn("removed: HOMEPORT_HOME", preview)
        self.assertIn("put back to its old value: OLLAMA_MODELS", preview)
        restored = []
        system = types.SimpleNamespace(
            ollama_tags=lambda: [],
            restore_env=lambda name, old=None: restored.append((name, old)) or True,
        )
        failed = extras.apply(p, system, lambda *_: None)
        self.assertEqual(failed, [])
        self.assertEqual(restored, [
            ("HOMEPORT_HOME", None),
            ("OLLAMA_MODELS", r"C:\old-models"),
        ])


class OwnedCustomDataFolderTests(unittest.TestCase):
    def _fake_system(self, record):
        return types.SimpleNamespace(
            read_record=lambda _data_dir: record,
            ollama_tags=lambda: [],
            has_local_work=lambda _proj: True,
            is_git_checkout=lambda _proj: True,
            stop_server=lambda: None,
            remove_startup=lambda: None,
            after_exit=None,
            restore_env=lambda _n, _v=None: True,
            remove_path=lambda _p: True,
        )

    def test_custom_data_folder_recorded_as_created_loses_personas_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            project = os.path.join(tmp, "repo")
            custom = os.path.join(tmp, "hp-data")
            _write(os.path.join(project, "workspace", "mine.txt"))
            _write(os.path.join(custom, "ledger.jsonl"))
            _write(os.path.join(custom, "personas", "ada", "persona.json"))
            _write(os.path.join(custom, "cache", "model.bin"))
            _write(os.path.join(custom, "logs", "a.log"))
            record = [{"kind": "folder", "target": custom}]
            lines = []
            rc = uninstall.run_uninstall(
                project_dir=project, data_dir=custom, yes=True, home=home,
                out=lines.append, system=self._fake_system(record))
            self.assertEqual(rc, 0)
            self.assertFalse(os.path.lexists(custom))
            self.assertTrue(os.path.isfile(os.path.join(project, "workspace", "mine.txt")))

    def test_custom_data_folder_keeps_models_subfolder_when_non_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            project = os.path.join(tmp, "repo")
            custom = os.path.join(tmp, "hp-data")
            _write(os.path.join(custom, "personas", "ada", "persona.json"))
            _write(os.path.join(custom, "models", "blob.gguf"))
            record = [{"kind": "folder", "target": custom}]
            lines = []
            rc = uninstall.run_uninstall(
                project_dir=project, data_dir=custom, yes=True, home=home,
                out=lines.append, system=self._fake_system(record))
            self.assertEqual(rc, 0)
            self.assertFalse(os.path.lexists(os.path.join(custom, "personas")))
            self.assertTrue(os.path.isfile(os.path.join(custom, "models", "blob.gguf")))
            self.assertIn("Kept in", "\n".join(lines))


class KeptRepoFolderMessageTests(unittest.TestCase):
    """The folder stays in both cases. What we tell the user about why has to match the folder."""

    def _preview(self, project, data):
        system = types.SimpleNamespace(
            read_record=lambda _data_dir: [],
            ollama_tags=lambda: [],
            has_local_work=lambda _proj: True,
            is_git_checkout=uninstall_ops.is_git_checkout,
            stop_server=lambda: None,
            remove_startup=lambda: None,
            after_exit=None,
        )
        lines = []
        uninstall.run_uninstall(project_dir=project, data_dir=data, home=os.path.dirname(project),
                                input_fn=lambda _prompt: "n", out=lines.append, system=system)
        return "\n".join(lines)

    def test_zip_download_is_not_blamed_on_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = os.path.join(tmp, "homeport-zip")
            _write(os.path.join(project, "run.py"))
            text = self._preview(project, os.path.join(tmp, "data"))
            self.assertIn("it is not a git clone, for example a zip download", text)
            self.assertIn("Copy what you need, then delete it yourself.", text)
            self.assertNotIn("git shows changes", text)
            self.assertTrue(os.path.isfile(os.path.join(project, "run.py")))

    def test_git_clone_keeps_the_git_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = os.path.join(tmp, "homeport")
            _write(os.path.join(project, ".git", "HEAD"))
            text = self._preview(project, os.path.join(tmp, "data"))
            self.assertIn("(git shows changes that are not committed or not pushed)", text)
            self.assertNotIn("not a git clone", text)


class DirectRunRecordTests(unittest.TestCase):
    def test_direct_run_outside_unittest_sets_record_switch(self):
        env = {}
        real_modules = dict(sys.modules)
        real_modules.pop("unittest", None)
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(run, "_main", return_value=None), \
             mock.patch.object(sys, "modules", real_modules):
            run.main([])
            self.assertEqual(os.environ.get("HOMEPORT_SETUP_RECORD"), "1")

    def test_uninstall_does_not_enable_record_switch(self):
        real_modules = dict(sys.modules)
        real_modules.pop("unittest", None)
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(run, "_main", return_value=None), \
             mock.patch.object(sys, "modules", real_modules):
            run.main(["--uninstall"])
            self.assertNotIn("HOMEPORT_SETUP_RECORD", os.environ)


class RegistryFallbackDataDirTests(unittest.TestCase):
    def test_data_dir_reads_registry_when_env_and_home_omitted(self):
        from agl.platform import userdata
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(sys, "platform", "win32"), \
             mock.patch.object(userdata, "get_user_env", return_value=(True, r"X:\homeport-data")):
            self.assertEqual(str(userdata.data_dir()), r"X:\homeport-data")

    def test_data_dir_never_reads_registry_when_env_dict_passed(self):
        from agl.platform import userdata
        with mock.patch.object(userdata, "get_user_env", side_effect=AssertionError("must not read registry")):
            got = userdata.data_dir(home=r"C:\fake-home", env={})
            self.assertEqual(str(got), os.path.join(r"C:\fake-home", ".homeport"))
