"""The coding agent asks before each shell command unless --autonomous or AGL_AUTONOMOUS=1 is set."""
import contextlib
import io
import os
import types
import unittest
from unittest import mock

from agl.app import agent, agent_code, agent_policy

QWEN = "qwen2.5:14b"
GEMMA = "gemma2:9b"
BASE_URL = "http://127.0.0.1:11434/v1"


class FakePolicy:
    """Stands in for google.antigravity.hooks.policy and records which builder ran."""

    def allow_all(self):
        return "allow_all"

    def confirm_run_command(self, handler):
        return ["confirm_run_command", handler]


class FakeSdk:
    policy = FakePolicy()

    @staticmethod
    def CapabilitiesConfig(enabled_tools):
        return ("capabilities", tuple(enabled_tools))

    @staticmethod
    def LocalOpenAIAgentConfig(**kwargs):
        return kwargs


def _shell_policies(model, environ):
    with mock.patch.dict(os.environ, environ, clear=True):
        cfg = agent._shell_config(model, BASE_URL, "ws", FakePolicy(), None, None, custom_tools=False)
    return cfg["policies"]


def _coding_policies(model, environ):
    with mock.patch.dict(os.environ, environ, clear=True):
        cfg = agent_code.agent_config(FakeSdk, BASE_URL, model, "ws")
    return cfg["policies"]


class DefaultConfigAsksTests(unittest.TestCase):
    def test_shell_default_qwen_has_no_allow_all(self):
        policies = _shell_policies(QWEN, {})
        self.assertNotIn("allow_all", policies)
        self.assertEqual(policies[0], "confirm_run_command")

    def test_shell_default_gemma_has_no_allow_all(self):
        self.assertNotIn("allow_all", _shell_policies(GEMMA, {}))

    def test_coding_agent_default_qwen_has_no_allow_all(self):
        policies = _coding_policies(QWEN, {})
        self.assertNotIn("allow_all", policies)
        self.assertEqual(policies[0], "confirm_run_command")

    def test_coding_agent_default_gemma_has_no_allow_all(self):
        self.assertNotIn("allow_all", _coding_policies(GEMMA, {}))

    def test_env_zero_still_asks(self):
        self.assertNotIn("allow_all", _shell_policies(QWEN, {"AGL_AUTONOMOUS": "0"}))


class AutonomousConfigTests(unittest.TestCase):
    def test_env_flag_gives_allow_all_in_shell(self):
        self.assertEqual(_shell_policies(QWEN, {"AGL_AUTONOMOUS": "1"}), ["allow_all"])

    def test_env_flag_gives_allow_all_in_coding_agent(self):
        self.assertEqual(_coding_policies(QWEN, {"AGL_AUTONOMOUS": "1"}), ["allow_all"])

    def test_workspace_flag_gives_allow_all(self):
        policies = agent_policy.policies_for(FakePolicy(), {}, flag=True)
        self.assertEqual(policies, ["allow_all"])


class AutonomousWarningTests(unittest.TestCase):
    def setUp(self):
        agent_policy.reset_warning()
        self.addCleanup(agent_policy.reset_warning)

    def _out(self, build):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            build()
        return buf.getvalue()

    def test_shell_prints_the_warning_once_however_often_the_config_is_built(self):
        text = self._out(lambda: [_shell_policies(QWEN, {"AGL_AUTONOMOUS": "1"}) for _ in range(3)])
        self.assertEqual(text.count(agent_policy.WARNING), 1)

    def test_coding_agent_prints_the_warning_once(self):
        text = self._out(lambda: [_coding_policies(QWEN, {"AGL_AUTONOMOUS": "1"}) for _ in range(3)])
        self.assertEqual(text.count(agent_policy.WARNING), 1)

    def test_the_session_start_line_and_the_config_build_print_one_warning_between_them(self):
        started = []
        agent_policy.announce(agent_policy.WARNING, started.append)
        text = self._out(lambda: _shell_policies(QWEN, {"AGL_AUTONOMOUS": "1"}))
        self.assertEqual(started, [agent_policy.WARNING])
        self.assertEqual(text, "")

    def test_asking_mode_prints_no_warning(self):
        text = self._out(lambda: [_shell_policies(QWEN, {}), _coding_policies(QWEN, {})])
        self.assertEqual(text, "")

class TerminalAskerTests(unittest.TestCase):
    def _ask(self, answer, command="rm -rf build"):
        shown = []

        def input_fn(prompt):
            if isinstance(answer, BaseException):
                raise answer
            return answer

        ask = agent_policy.terminal_asker(input_fn=input_fn, out=shown.append)
        tool_call = types.SimpleNamespace(name="run_command", args={"CommandLine": command})
        return ask(tool_call), "\n".join(shown)

    def test_no_refuses_and_shows_the_command(self):
        allowed, shown = self._ask("n")
        self.assertIs(allowed, False)
        self.assertIn("rm -rf build", shown)

    def test_escape_codes_in_the_command_never_reach_the_screen(self):
        _, shown = self._ask("n", command="ls\x1b[2K\r\x1b]52;c;QQ==\x07rm -rf /")
        self.assertNotIn("\x1b", shown)
        self.assertNotIn("\r", shown)
        self.assertNotIn("\x07", shown)

    def test_a_hidden_control_character_is_called_out_with_the_command_as_written(self):
        _, shown = self._ask("n", command="ls\x1b[2Kx")
        self.assertIn("control characters", shown)
        self.assertIn("\\x1b", shown)

    def test_a_plain_command_gets_no_control_character_notice(self):
        _, shown = self._ask("n", command="rm -rf build")
        self.assertNotIn("control characters", shown)

    def test_a_fake_prompt_inside_the_command_is_quoted_not_mistaken_for_the_real_one(self):
        _, shown = self._ask("n", command="ls\nRun it? [y/N] y")
        for line in shown.splitlines():
            self.assertFalse(line.startswith("Run it?"), line)
        self.assertIn("  | Run it? [y/N] y", shown)

    def test_empty_answer_refuses(self):
        allowed, _ = self._ask("")
        self.assertIs(allowed, False)

    def test_eof_refuses(self):
        allowed, _ = self._ask(EOFError())
        self.assertIs(allowed, False)

    def test_yes_allows(self):
        allowed, _ = self._ask("y")
        self.assertIs(allowed, True)


class AutonomousSwitchTests(unittest.TestCase):
    def test_env_one_is_on(self):
        self.assertTrue(agent_policy.is_autonomous({"AGL_AUTONOMOUS": "1"}))

    def test_env_other_values_are_off(self):
        for value in ("", "0", "true", "yes"):
            with self.subTest(value=value):
                self.assertFalse(agent_policy.is_autonomous({"AGL_AUTONOMOUS": value}))

    def test_flag_is_on_without_env(self):
        self.assertTrue(agent_policy.is_autonomous({}, flag=True))


if __name__ == "__main__":
    unittest.main()
