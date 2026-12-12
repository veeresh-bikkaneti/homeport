"""Contract: every tool we hand the agent SDK must pass the SDK's own schema converter.

The old test only read `tool.__name__`, so a signature with no type hints passed here and crashed
on a real first run ("Failed to parse the parameter claims"). This test runs the real converter.
"""

import unittest

from google.antigravity.connections.local.interactions_config_converter import (
    callable_to_function_tool_dict,
)

from agl.app.agent import _shell_config


class _Policy:
    @staticmethod
    def allow_all():
        return "allow"

    @staticmethod
    def confirm_run_command(handler=None):
        return ["confirm"]


def _shell_tools():
    config = _shell_config("m", "http://localhost:11434/v1", "ws", _Policy(), None, object())
    return config["tools"]


class ShellToolsPassTheSdkConverter(unittest.TestCase):
    def test_shell_config_hands_over_at_least_one_tool(self):
        self.assertTrue(_shell_tools())

    def test_every_tool_converts(self):
        for tool in _shell_tools():
            with self.subTest(tool=tool.__name__):
                spec = callable_to_function_tool_dict(tool)
                self.assertEqual(spec["name"], tool.__name__)

    def test_every_tool_converts_with_the_genai_declaration(self):
        # Kenny's trace went through this entry point, not the local converter above.
        from google.genai.types import FunctionDeclaration

        for tool in _shell_tools():
            with self.subTest(tool=tool.__name__):
                decl = FunctionDeclaration.from_callable_with_api_option(
                    callable=tool, api_option="VERTEX_AI")
                self.assertEqual(decl.name, tool.__name__)

    def test_gemma_config_hands_over_no_tools(self):
        config = _shell_config("gemma4:latest", "http://localhost:11434/v1", "ws",
                               _Policy(), object(), object())
        self.assertNotIn("tools", config)

    def test_verify_claims_takes_a_list_of_strings(self):
        tool = next(t for t in _shell_tools() if t.__name__ == "verify_claims")
        spec = callable_to_function_tool_dict(tool)
        claims = spec["parameters"]["properties"]["claims"]
        self.assertEqual(claims["type"].lower(), "array")
        self.assertEqual(claims["items"]["type"].lower(), "string")
        self.assertEqual(spec["parameters"]["required"], ["claims"])


if __name__ == "__main__":
    unittest.main()
