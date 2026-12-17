"""Setup asks which coding app to land in when run.bat starts with no --agent, and saves the answer in .env."""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agl.app import agent, app_choice  # noqa: E402
from agl.platform import state  # noqa: E402


def answers(*replies):
    queue = list(replies)
    return lambda _prompt: queue.pop(0)


class ChosenApp(unittest.TestCase):
    def test_the_flag_wins_and_nothing_is_saved(self):
        save = mock.Mock()
        self.assertEqual(app_choice.chosen_app("pi", "opencode", True, input_fn=answers(), out=lambda *a: None,
                                               save=save), "pi")
        save.assert_not_called()

    def test_a_saved_choice_is_used_without_asking(self):
        ask = mock.Mock()
        self.assertEqual(app_choice.chosen_app(None, " OpenCode ", True, input_fn=ask, out=lambda *a: None),
                         "opencode")
        ask.assert_not_called()

    def test_a_run_that_cannot_ask_lands_in_the_shell(self):
        save = mock.Mock()
        self.assertEqual(app_choice.chosen_app(None, None, False, input_fn=mock.Mock(), out=lambda *a: None,
                                               save=save), "shell")
        save.assert_not_called()

    def test_a_saved_value_off_the_list_is_asked_again(self):
        save = mock.Mock()
        self.assertEqual(app_choice.chosen_app(None, "vim", True, input_fn=answers("3"), out=lambda *a: None,
                                               save=save), "opencode")
        save.assert_called_once_with("HOMEPORT_CODING_APP", "opencode")

    def test_the_answer_is_saved_and_the_user_told_how_to_undo_it(self):
        lines, save = [], mock.Mock()
        name = app_choice.chosen_app(None, "", True, input_fn=answers("2"), out=lines.append, save=save)
        self.assertEqual(name, "pi")
        save.assert_called_once_with("HOMEPORT_CODING_APP", "pi")
        self.assertIn("Saved as HOMEPORT_CODING_APP=pi in .env. Delete that line to be asked again.", lines[-1])


class Ask(unittest.TestCase):
    def quiet(self, *replies):
        return app_choice.ask(answers(*replies), lambda *a: None)

    def test_each_number_names_one_app(self):
        for number, name in enumerate(app_choice.NAMES, 1):
            self.assertEqual(self.quiet(str(number)), name)

    def test_a_name_works_too(self):
        self.assertEqual(self.quiet("Codex"), "codex")

    def test_enter_is_the_shell(self):
        self.assertEqual(self.quiet(""), "shell")

    def test_an_answer_off_the_list_is_the_shell_and_says_so(self):
        lines = []
        self.assertEqual(app_choice.ask(answers("9"), lines.append), "shell")
        self.assertIn("'9' is not on the list", lines[-1])

    def test_a_closed_input_is_the_shell(self):
        def closed(_prompt):
            raise EOFError
        self.assertEqual(app_choice.ask(closed, lambda *a: None), "shell")

    def test_the_list_shows_every_app(self):
        lines = []
        app_choice.ask(answers(""), lines.append)
        text = "\n".join(lines)
        for label in ("Homeport's own shell", "pi", "opencode", "codex", "Claude Code"):
            self.assertIn(label, text)


class UpdateEnvValue(unittest.TestCase):
    def test_adds_the_line_and_creates_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            self.assertIsNone(state.update_env_value("HOMEPORT_CODING_APP", "pi", env_file=path))
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "HOMEPORT_CODING_APP=pi\n")

    def test_replaces_only_that_key_and_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("LOCAL_LLM_MODEL=m1\nHOMEPORT_CODING_APP=pi\n# HOMEPORT_CODING_APP=old note")
            state.update_env_value("HOMEPORT_CODING_APP", "opencode", env_file=path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "LOCAL_LLM_MODEL=m1\nHOMEPORT_CODING_APP=opencode\n"
                                           "# HOMEPORT_CODING_APP=old note")

    def test_appends_after_a_file_without_a_final_newline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, ".env")
            with open(path, "w", encoding="utf-8") as f:
                f.write("LOCAL_LLM_MODEL=m1")
            state.update_env_value("HOMEPORT_CODING_APP", "codex", env_file=path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), "LOCAL_LLM_MODEL=m1\nHOMEPORT_CODING_APP=codex\n")

    def test_a_write_error_comes_back_instead_of_raising(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsInstance(state.update_env_value("K", "v", env_file=tmp), OSError)


class HandleAgentAsks(unittest.TestCase):
    def ports(self, saved=None):
        ports = mock.MagicMock()
        ports.environ_get = lambda key: saved if key == "HOMEPORT_CODING_APP" else None
        return ports

    def test_no_flag_and_a_saved_shell_returns_to_the_shell(self):
        ports, args = self.ports("shell"), SimpleNamespace(agent=None, workspace=None)
        self.assertIsNone(agent.handle_agent(args, "m1", "http://h:11434/v1", True, ports=ports,
                                             out=lambda *a: None))
        ports.context_check.assert_not_called()
        self.assertEqual(args.agent, "shell")

    def test_no_flag_and_a_saved_app_sets_that_app_up(self):
        ports = self.ports("opencode")
        args = SimpleNamespace(agent=None, workspace=None, agent_config_only=True, resume_from=None)
        agent.handle_agent(args, "m1", "http://h:11434/v1", False, ports=ports, out=lambda *a: None)
        self.assertEqual(args.agent, "opencode")
        self.assertEqual(ports.agent_setup.run.call_args.args[0], "opencode")

    def test_no_flag_nothing_saved_and_no_terminal_stays_in_the_shell(self):
        ports, args = self.ports(None), SimpleNamespace(agent=None, workspace=None)
        agent.handle_agent(args, "m1", "http://h:11434/v1", False, ports=ports, out=lambda *a: None)
        self.assertEqual(args.agent, "shell")
        ports.update_env_value.assert_not_called()


if __name__ == "__main__":
    unittest.main()
