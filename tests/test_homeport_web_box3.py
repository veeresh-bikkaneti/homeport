"""Page parts of box 3: timeline, inspector, command bar and the action helper. Static checks on the web files;
the view's command list comes from the engine."""

import re
import unittest
from pathlib import Path

from agl.core import homeport_commands, homeport_view

WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"
JS = [WEB / "components" / "timeline.js", WEB / "components" / "inspector.js",
      WEB / "components" / "command-bar.js", WEB / "ui" / "actions.js"]
STYLES = ["timeline.css", "inspector.css", "command-bar.css"]
SENTENCE = re.compile(r'"[A-Z][^"]*\.\s*"')  # a quoted sentence that ends in a full stop


def _text(path):
    return Path(path).read_text(encoding="utf-8")


class PageParts(unittest.TestCase):
    def test_the_files_exist_and_index_links_every_new_style(self):
        index = _text(WEB / "index.html")
        for path in JS:
            self.assertTrue(path.exists(), path.name)
        for name in STYLES:
            self.assertTrue((WEB / "styles" / name).exists(), name)
            self.assertIn(f'href="styles/{name}"', index)

    def test_the_post_sends_the_json_type_and_the_token_header_to_the_two_named_endpoints_only(self):
        text = _text(WEB / "ui" / "actions.js")
        for needle in ('method: "POST"', '"Content-Type": "application/json"', '"X-Homeport-Token": token', '"/api/run"'):
            self.assertIn(needle, text)
        self.assertEqual(text.count("fetch("), 1)
        self.assertEqual(sorted(set(re.findall(r'"(/api/[^"]*)"', text))), ["/api/exact", "/api/run"])

    def test_only_the_helper_fetches_and_no_component_touches_the_token(self):
        for path in JS[:3]:
            text = _text(path)
            self.assertNotIn("fetch(", text, path.name)
            self.assertNotIn("homeport-token", text, path.name)

    def test_the_shell_posts_through_the_helper_and_routes_bars_and_the_form(self):
        text = _text(WEB / "shell" / "main.js")
        for needle in ("post(token, line, confirm)", "[data-req]", "form[data-cmd-form]", "ask(reply.ask"):
            self.assertIn(needle, text)

    def test_no_inline_style_and_no_sentence_that_states_a_fact_in_the_new_js(self):
        for path in JS:
            text = _text(path)
            self.assertNotIn('setAttribute("style"', text, path.name)
            self.assertNotIn(".style.", text, path.name)
            self.assertIsNone(SENTENCE.search(text), path.name)


class ViewCommands(unittest.TestCase):
    def test_the_view_carries_the_engines_command_list_for_completion(self):
        self.assertEqual(homeport_view.build({"state": "IDLE"})["commands"], list(homeport_commands.COMMANDS))


if __name__ == "__main__":
    unittest.main()
