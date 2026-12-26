"""Existing files are changed with the edit tool, and the prompt names every argument the schema requires."""
import json
import unittest
from pathlib import Path

from agl.core import steps, tool_prompts

SCHEMAS = Path(__file__).parent / "data" / "tool_schemas_0_1_23.json"


def _required(node, name):
    """The "required" list of the tool `name`, wherever the dump nests it."""
    if isinstance(node, dict):
        if node.get("name") == name or name in node:
            stack = [node.get(name, node)]
            while stack:
                item = stack.pop()
                if isinstance(item, dict):
                    if isinstance(item.get("required"), list):
                        return item["required"]
                    stack.extend(item.values())
        node = list(node.values())
    if isinstance(node, list):
        for item in node:
            found = _required(item, name)
            if found:
                return found
    return None


class EditPrompts(unittest.TestCase):
    def test_the_edit_instruction_names_every_required_argument(self):
        required = _required(json.loads(SCHEMAS.read_text(encoding="utf-8")), "replace_file_content")
        self.assertTrue(required)
        text = tool_prompts.code_instructions()
        for arg in required:
            with self.subTest(arg=arg):
                self.assertIn(f"`{arg}`", text)

    def test_existing_files_are_not_rewritten_whole(self):
        text = tool_prompts.code_instructions()
        self.assertNotIn("write the whole updated file back", text)
        self.assertIn("not file:// URIs", text)

    def test_the_step_prompt_names_both_tools(self):
        prompt = steps.step_prompt("", "x", window=100_000, system_tokens=0)
        self.assertIn("`write_to_file`", prompt)
        self.assertIn("`replace_file_content`", prompt)


if __name__ == "__main__":
    unittest.main()
