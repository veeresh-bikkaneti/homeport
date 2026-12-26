"""The committed schema dump (SDK 0.1.23) agrees with the file-tool table in agl/core/tool_prompts.py."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agl.core.tool_prompts import FILE_TOOL_SCHEMAS  # noqa: E402
from scripts.dump_tool_schemas import file_tool_args  # noqa: E402

DUMP = ROOT / "tests" / "data" / "tool_schemas_0_1_23.json"


class ToolSchemaDumpTests(unittest.TestCase):
    def setUp(self):
        with DUMP.open(encoding="utf-8") as handle:
            self.tools = json.load(handle)

    def test_dump_lists_every_file_tool_in_the_schema_table(self):
        self.assertEqual(sorted(file_tool_args(self.tools)), sorted(FILE_TOOL_SCHEMAS))

    def test_recorded_names_and_arguments_match_the_schema_table(self):
        for name, args in file_tool_args(self.tools).items():
            with self.subTest(tool=name):
                self.assertEqual(FILE_TOOL_SCHEMAS[name], args)

    def test_replace_file_content_is_the_real_wire_name(self):
        names = {tool["function"]["name"] for tool in self.tools}
        self.assertIn("replace_file_content", names)
        self.assertNotIn("replace_file_content_v2", names)

    def test_helper_ignores_tools_without_a_file_path_argument(self):
        sample = [
            {"function": {"name": "search_web", "parameters": {"properties": {"query": {}}, "required": ["query"]}}},
            {"function": {"name": "view_file", "parameters": {
                "properties": {"AbsolutePath": {}, "EndLine": {}}, "required": ["AbsolutePath"]}}},
        ]
        self.assertEqual(file_tool_args(sample), {"view_file": (("AbsolutePath",), ("EndLine",))})


if __name__ == "__main__":
    unittest.main()
