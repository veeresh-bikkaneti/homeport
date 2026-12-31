"""A chat is named from its first message, so the tabs and Archive buttons can be told apart."""
import tempfile
import unittest
from pathlib import Path

from agl.platform.home_chat_store import PersonaStore


class ChatTitleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = PersonaStore(Path(self.tmp.name))
        self.pid = self.store.create("Pat")["id"]

    def titles(self):
        return [c["title"] for c in sorted(self.store.list_chats(self.pid), key=lambda c: c["id"])]

    def say(self, text, chat_id=None):
        self.store.append_exchange(self.pid, text, "ok", chat_id=chat_id)

    def test_the_first_message_names_the_chat_and_later_ones_do_not(self):
        self.say("Plan the week five")
        self.say("something else")
        self.assertEqual(self.titles(), ["Plan the week five"])

    def test_each_new_chat_gets_its_own_name(self):
        self.say("first chat")
        made = self.store.new_chat(self.pid)
        self.assertEqual(self.titles(), ["first chat", "New chat"])
        self.say("second chat", made["id"])
        self.assertEqual(self.titles(), ["first chat", "second chat"])

    def test_a_long_message_over_several_lines_becomes_one_short_line(self):
        self.say("  Fix the\n\n  build " + "x" * 200)
        title = self.titles()[0]
        self.assertTrue(title.startswith("Fix the build xxx"), title)
        self.assertEqual(len(title), 60)
        self.assertTrue(title.endswith("\u2026"), title)

    def test_a_chat_that_already_has_a_name_keeps_it(self):
        made = self.store.new_chat(self.pid, "Earlier chat")
        self.say("hello", made["id"])
        self.assertEqual(self.titles(), ["Earlier chat"])

    def test_a_long_name_in_the_archived_list_cannot_widen_the_page(self):
        # At 390 px the list grew to the width of its longest name and pushed Bring back off the screen.
        css = (Path(__file__).parent.parent / "agl" / "ui" / "homeport_web" / "styles" / "home-chat.css").read_text(
            encoding="utf-8")
        rule = css.split(".chat-archived {", 1)[1].split("}", 1)[0]
        self.assertIn("min-width: 0", rule)


if __name__ == "__main__":
    unittest.main()
