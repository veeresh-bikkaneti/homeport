"""The coding agent's tool list. The SDK default has no way to list or search files (issue #316)."""
import pathlib
import sys
import unittest
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agl.app import agent, agent_code  # noqa: E402

WANTED = ["list_directory", "search_directory", "view_file", "create_file", "edit_file", "run_command"]


def _config(model):
    sdk = NS(CapabilitiesConfig=lambda **kw: kw, LocalOpenAIAgentConfig=lambda **kw: kw, policy=mock.MagicMock())
    with mock.patch.object(agent_code.agent_policy, "policies_for", return_value=[]):
        return agent_code.agent_config(sdk, "u", model, "ws")


class ToolListTests(unittest.TestCase):
    def test_coding_agent_names_its_tools_so_it_can_find_files(self):
        self.assertEqual(_config("gpt-oss:20b")["capabilities"], {"enabled_tools": WANTED})

    def test_a_model_without_tool_support_still_gets_none(self):
        self.assertEqual(_config("gemma2:9b")["capabilities"], {"enabled_tools": []})

    def test_run_py_shell_names_the_same_tools(self):
        self.assertEqual(agent._offered(None, lambda **kw: kw), {"enabled_tools": WANTED})

    def test_run_py_shell_keeps_a_model_without_tools_bare(self):
        self.assertEqual(agent._offered("held", lambda **kw: kw), "held")


if __name__ == "__main__":
    unittest.main()
