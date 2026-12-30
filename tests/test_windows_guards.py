"""Windows install guard, clean uninstall, -ctx32k tool-call preservation, Home Chat off handling."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agl.app import agent, bootstrap, uninstall
from agl.platform import ollama


def win_ports(env):
    return SimpleNamespace(IS_WIN=True, environ_copy=lambda: dict(env))


WIN_ENV = {"WINDIR": r"C:\Windows", "ProgramFiles": r"C:\Program Files",
           "ProgramFiles(x86)": r"C:\Program Files (x86)"}


class SafeInstallDir(unittest.TestCase):
    def test_system32_is_blocked(self):
        out = []
        with self.assertRaises(SystemExit) as cm:
            bootstrap.check_safe_install_dir(r"C:\Windows\System32\homeport", ports=win_ports(WIN_ENV), out=out.append)
        self.assertEqual(cm.exception.code, 1)
        self.assertTrue(any("%USERPROFILE%" in line for line in out))

    def test_program_files_is_blocked(self):
        with self.assertRaises(SystemExit):
            bootstrap.check_safe_install_dir(r"C:\Program Files\homeport", ports=win_ports(WIN_ENV), out=lambda *_: None)

    def test_windows_root_itself_is_blocked(self):
        with self.assertRaises(SystemExit):
            bootstrap.check_safe_install_dir(r"C:\Windows", ports=win_ports(WIN_ENV), out=lambda *_: None)

    def test_user_folder_is_allowed(self):
        out = []
        self.assertTrue(bootstrap.check_safe_install_dir(r"C:\Users\sam\homeport", ports=win_ports(WIN_ENV), out=out.append))

    def test_different_drive_is_allowed(self):
        self.assertTrue(bootstrap.check_safe_install_dir(r"D:\Windows\homeport", ports=win_ports(WIN_ENV), out=lambda *_: None))

    def test_not_windows_is_allowed(self):
        ports = SimpleNamespace(IS_WIN=False, environ_copy=lambda: dict(WIN_ENV))
        self.assertTrue(bootstrap.check_safe_install_dir(r"C:\Windows\System32\x", ports=ports, out=lambda *_: None))

    def test_systemroot_fallback_when_windir_missing(self):
        env = {"SystemRoot": r"E:\WinNT", "ProgramFiles": r"C:\Program Files"}
        with self.assertRaises(SystemExit):
            bootstrap.check_safe_install_dir(r"E:\WinNT\System32\x", ports=win_ports(env), out=lambda *_: None)


class Uninstall(unittest.TestCase):
    def _tree(self, tmp):
        root = Path(tmp)
        for name in ("venv", "logs", "workspace"):
            (root / name).mkdir()
            (root / name / "keep.txt").write_text("x", encoding="utf-8")
        for name in (".env", ".claim_cache.sqlite", ".antigravity_upgrade_state.json"):
            (root / name).write_text("x", encoding="utf-8")
        data = root / "data"
        data.mkdir()
        (data / "ledger.jsonl").write_text("x", encoding="utf-8")
        return root, data

    def test_yes_removes_state_and_preserves_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = self._tree(tmp)
            stopped, startup = [], []
            lines = []
            code = uninstall.run_uninstall(project_dir=root, data_dir=data, yes=True, out=lines.append,
                                           stop_server=lambda: stopped.append(1),
                                           remove_startup=lambda: startup.append(1))
            self.assertEqual(code, 0)
            self.assertEqual(stopped, [1])
            self.assertEqual(startup, [1])
            self.assertFalse((root / "venv").exists())
            self.assertFalse((root / ".env").exists())
            self.assertFalse(data.exists())
            self.assertTrue((root / "workspace" / "keep.txt").exists())
            joined = "\n".join(lines)
            self.assertIn("workspace", joined)
            self.assertIn("ollama rm", joined)
            self.assertIn("npm uninstall -g", joined)
            self.assertIn(".claude-local", joined)

    def test_no_confirmation_removes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = self._tree(tmp)
            code = uninstall.run_uninstall(project_dir=root, data_dir=data, yes=False,
                                           input_fn=lambda prompt: "n", out=lambda *_: None,
                                           stop_server=lambda: None, remove_startup=lambda: None)
            self.assertEqual(code, 1)
            self.assertTrue((root / "venv").exists())

    def test_preview_lists_paths_before_confirming(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = self._tree(tmp)
            lines = []
            uninstall.run_uninstall(project_dir=root, data_dir=data, yes=False,
                                    input_fn=lambda prompt: "n", out=lines.append,
                                    stop_server=lambda: None, remove_startup=lambda: None)
            self.assertTrue(any("venv" in line for line in lines))


    def test_data_dir_holding_the_project_is_never_a_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = self._tree(tmp)
            holder = Path(tmp).parent  # any folder that contains the project
            self.assertNotIn(str(holder), [str(p) for p in uninstall.uninstall_targets(root, data_dir=holder)])
            code = uninstall.run_uninstall(project_dir=root, data_dir=holder, yes=True, out=lambda *_: None,
                                           stop_server=lambda: None, remove_startup=lambda: None)
            self.assertEqual(code, 0)
            self.assertTrue((root / "workspace" / "keep.txt").exists(), "workspace must survive a broad data dir")

    def test_data_dir_case_variant_of_project_root_is_never_a_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = self._tree(tmp)
            variant = str(root).swapcase()
            self.assertNotIn(variant, [str(p) for p in uninstall.uninstall_targets(root, data_dir=variant)])

    def test_a_drive_or_filesystem_root_as_data_dir_is_never_a_target(self):
        # HOMEPORT_HOME=C:\ (or /) holds the whole project. Only the target list is read here, never run.
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = self._tree(tmp)
            top = Path(tmp).resolve().anchor
            self.assertTrue(top)
            self.assertNotIn(top, [str(p) for p in uninstall.uninstall_targets(root, data_dir=top)])

    def test_leftover_files_are_reported_not_claimed_gone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = self._tree(tmp)
            lines = []
            original_remove = uninstall._remove

            def hold_in_place(path):
                pass  # simulate a running program locking every target

            uninstall._remove = hold_in_place
            try:
                uninstall.run_uninstall(project_dir=root, data_dir=data, yes=True, out=lines.append,
                                        stop_server=lambda: None, remove_startup=lambda: None)
            finally:
                uninstall._remove = original_remove
            joined = "\n".join(lines)
            self.assertIn("could not be removed", joined)
            self.assertTrue(any("venv" in line for line in lines), "the leftover list must name the stuck paths")
            self.assertNotIn("are gone", joined)

    def test_clean_removal_still_says_gone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = self._tree(tmp)
            lines = []
            uninstall.run_uninstall(project_dir=root, data_dir=data, yes=True, out=lines.append,
                                    stop_server=lambda: None, remove_startup=lambda: None)
            joined = "\n".join(lines)
            self.assertIn("are gone", joined)
            self.assertNotIn("could not be removed", joined)


class CtxCopyTemplate(unittest.TestCase):
    def test_modelfile_preserves_template_and_parameters(self):
        shown = {"template": "{{ .Prompt }}", "parameters": "temperature 0.2\nnum_ctx 4096\nstop \"<|end|>\""}
        text = ollama.build_modelfile("qwen2.5-coder:14b", 32768, shown=shown)
        self.assertIn("FROM qwen2.5-coder:14b", text)
        self.assertIn("TEMPLATE", text)
        self.assertIn("{{ .Prompt }}", text)
        self.assertIn("PARAMETER temperature 0.2", text)
        self.assertIn("PARAMETER num_ctx 32768", text)
        self.assertNotIn("num_ctx 4096", text)

    def test_modelfile_without_show_info_stays_two_lines(self):
        self.assertEqual(ollama.build_modelfile("a", 16384), "FROM a\nPARAMETER num_ctx 16384\n")



    def test_modelfile_dict_parameters_expand_one_line_per_value(self):
        shown = {"parameters": {"stop": ["<|end|>", "<|user|>"], "temperature": 0.2}}
        text = ollama.build_modelfile("m", 32768, shown=shown)
        self.assertIn("PARAMETER stop <|end|>", text)
        self.assertIn("PARAMETER stop <|user|>", text)
        self.assertIn("PARAMETER temperature 0.2", text)
        self.assertNotIn("[", text, "list values must never render as Python reprs")

    def test_create_copy_uses_the_shown_template(self):
        seen = {}

        def run(cmd, **kwargs):
            with open(cmd[4], encoding="utf-8") as fh:
                seen["mf"] = fh.read()
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        result = ollama.create_copy("qwen2.5-coder:14b", "qwen2.5-coder:14b-ctx32k", 32768, run=run,
                                    show_fn=lambda tag: None if "-ctx" in tag else {"template": "TPL", "capabilities": ["tools"]})
        self.assertIsNone(result)
        self.assertIn("TEMPLATE", seen["mf"])
        self.assertIn("TPL", seen["mf"])


class RawToolCallFallback(unittest.TestCase):
    def test_write_to_file_json_text_is_detected(self):
        text = '{"name": "write_to_file", "arguments": {"TargetFile": "x.html"}}'
        self.assertEqual(agent.raw_tool_call_name(text), "write_to_file")

    def test_send_message_json_text_is_detected(self):
        self.assertEqual(agent.raw_tool_call_name('{"name": "send_message", "arguments": {}}'), "send_message")

    def test_plain_text_and_real_prose_are_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name("Here is your file."))
        self.assertIsNone(agent.raw_tool_call_name('{"name": "banana", "arguments": {}}'))

    def test_hint_names_probe_and_model_switch(self):
        hint = agent.tool_call_hint("write_to_file", "qwen2.5-coder:14b-ctx32k")
        self.assertIn("--probe", hint)
        self.assertIn("qwen2.5-coder:14b", hint)


class HomeChatIntercept(unittest.TestCase):
    def test_home_words_are_intercepted(self):
        for text in ("home chat", "home", "tool home", "  Home Chat "):
            self.assertTrue(agent.is_home_chat_request(text), text)

    def test_other_text_is_not_intercepted(self):
        self.assertFalse(agent.is_home_chat_request("create a home page"))
        self.assertFalse(agent.is_home_chat_request("homework help"))

    def test_hint_shows_url_flag_and_restart_commands(self):
        lines = []
        agent.print_home_chat_hint(out=lines.append)
        joined = "\n".join(lines)
        self.assertIn("python homeport.py stop", joined)
        self.assertIn("python homeport.py --home-chat", joined)
        self.assertIn("AGL_HOME_CHAT=1", joined)
        self.assertIn("127.0.0.1", joined)


class HomeChatOffPage(unittest.TestCase):
    def test_page_disables_inputs_and_shows_restart_command_when_off(self):
        js = (Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"
              / "components" / "home-chat.js").read_text(encoding="utf-8")
        self.assertIn("showChatOff", js)
        self.assertIn("python homeport.py stop", js)
        self.assertIn("python homeport.py --home-chat", js)
        self.assertIn("AGL_HOME_CHAT=1", js)
        off = js.split("function showChatOff", 1)[1].split("\n}\n", 1)[0]
        self.assertIn(".disabled = true", off)
        self.assertIn("refs.msg", off)


class ShellGuards(unittest.TestCase):
    def test_launchers_hand_off_to_the_one_python_guard(self):
        # The native .bat and .ps1 guards are gone: every launcher reaches run.py, and setup.bat
        # runs the same check first. The blocked-folder behavior itself is in test_launcher_guards.
        root = Path(__file__).resolve().parents[1]
        for name in ("run.bat", "run.ps1"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertIn("run.py", text, name)
        setup = (root / "setup.bat").read_text(encoding="utf-8")
        self.assertIn("python run.py --check-install-dir", setup)


if __name__ == "__main__":
    unittest.main()
