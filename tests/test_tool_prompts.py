"""Contract tests: file-tool prompt instructions match the real SDK 0.1.23 tool schema."""
import re
import unittest

from agl.app import agent, agent_code
from agl.core import steps


# Exact tool parameter schemas dumped live from google-antigravity 0.1.23 localharness.exe.
SDK_WRITE_REQUIRED = {"TargetFile", "Overwrite", "CodeContent", "Description", "toolSummary", "toolAction"}
SDK_WRITE_ALL = SDK_WRITE_REQUIRED | {"Append", "ArtifactMetadata"}
SDK_VIEW_REQUIRED = {"AbsolutePath", "toolSummary", "toolAction"}
SDK_VIEW_ALL = SDK_VIEW_REQUIRED | {"ContentOffset", "EndLine", "StartLine"}

# Backticked parameter-like tokens referenced in prompts that are not tool names or file paths.
_BACKTICK = re.compile(r"`([A-Za-z][A-Za-z0-9_]*)`")
_TOOL_NAMES = {"write_to_file", "view_file"}
_VALUES = {"true", "false"}


class TestFileToolInstructionsMatchSchema(unittest.TestCase):
    def test_code_prompt_names_all_required_write_and_view_args(self):
        prompt = agent_code.build_prompt("make a file", "/tmp/ws", "")
        named = set(_BACKTICK.findall(prompt)) - _TOOL_NAMES - _VALUES
        missing_write = SDK_WRITE_REQUIRED - named
        missing_view = SDK_VIEW_REQUIRED - named
        self.assertEqual(missing_write, set(), f"build_prompt omitted required write_to_file args: {sorted(missing_write)}")
        self.assertEqual(missing_view, set(), f"build_prompt omitted required view_file args: {sorted(missing_view)}")
        from agl.core import tool_prompts
        unknown = named - SDK_WRITE_ALL - SDK_VIEW_ALL - set(tool_prompts.all_args("replace_file_content")) - {"replace_file_content", "false"}
        self.assertEqual(unknown, set(), f"build_prompt named args not in SDK schema: {sorted(unknown)}")

    def test_demo_prompt_names_all_required_write_args(self):
        from agl.core import tool_prompts
        prompt = tool_prompts.demo_instructions("/tmp/ws/index.html")
        named = set(_BACKTICK.findall(prompt)) - _TOOL_NAMES - _VALUES
        missing = SDK_WRITE_REQUIRED - named
        self.assertEqual(missing, set(), f"demo prompt omitted required write_to_file args: {sorted(missing)}")
        from agl.core import tool_prompts
        unknown = named - SDK_WRITE_ALL
        self.assertEqual(unknown, set(), f"demo prompt named args not in SDK schema: {sorted(unknown)}")

    def test_step_prompt_names_all_required_write_args(self):
        prompt = steps.step_prompt("# ck", "write greeting.txt", window=8192, system_tokens=500)
        self.assertIsNotNone(prompt)
        named = set(_BACKTICK.findall(prompt)) - _TOOL_NAMES - _VALUES
        missing = SDK_WRITE_REQUIRED - named
        self.assertEqual(missing, set(), f"step_prompt omitted required write_to_file args: {sorted(missing)}")

    def test_agent_modules_use_shared_tool_prompts(self):
        self.assertTrue(hasattr(agent, "tool_prompts"))
        self.assertTrue(hasattr(agent_code, "tool_prompts"))


class CodeContentNeverEmptyTests(unittest.TestCase):
    """Live runs on qwen2.5:14b sometimes wrote an empty greeting.txt; the write instruction says not to."""

    def test_write_instruction_says_code_content_is_never_empty(self):
        from agl.core import tool_prompts
        self.assertIn("never empty", tool_prompts.write_to_file_instruction())


if __name__ == "__main__":
    unittest.main()
