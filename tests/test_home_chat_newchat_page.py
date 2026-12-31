"""New chat on the page: nothing typed after it may land in the old chat. The real home-chat.js runs under Node."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).parent.parent
WEB = ROOT / "agl" / "ui" / "homeport_web"
HARNESS = Path(__file__).parent / "fixtures" / "home_chat_page.mjs"


@real_tool
@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class NewChatPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        page = Path(cls.tmp.name)
        for name in ("components/home-chat.js", "ui/dom.js"):
            (page / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(WEB / name, page / name)
        shutil.copyfile(HARNESS, page / HARNESS.name)
        (page / "package.json").write_text('{"type": "module"}', encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_page(self, scenario):
        done = subprocess.run([shutil.which("node"), HARNESS.name, scenario], cwd=self.tmp.name,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_new_chat_while_a_reply_is_writing_moves_the_next_messages_to_the_new_chat(self):
        seen = self.run_page("during_reply")
        self.assertEqual(seen["sent"], [{"message": "old secret", "chat_id": 1},
                                        {"message": "fresh start", "chat_id": 2},
                                        {"message": "and again", "chat_id": 2}])
        self.assertTrue(seen["oldReplyStopped"])

    def test_send_pressed_before_the_new_chat_exists_waits_for_it(self):
        seen = self.run_page("slow_new_chat")
        self.assertEqual(seen["sentEarly"], [])
        self.assertEqual(seen["sent"], [{"message": "fresh start", "chat_id": 2}])
        self.assertIn("fresh start", seen["onScreen"])

    def test_when_new_chat_fails_the_typed_message_stays_and_goes_nowhere(self):
        seen = self.run_page("failed_new_chat")
        self.assertEqual(seen["sent"], [])
        self.assertEqual(seen["box"], "fresh start")
        self.assertFalse(seen["sendDisabled"])

    def test_a_switch_while_a_reply_is_writing_names_only_the_new_model(self):
        seen = self.run_page("switch_during_reply")
        self.assertEqual(len(seen["afterOld"]), 1, seen["afterOld"])
        self.assertIn("Now using b:7b.", seen["afterOld"][0])
        self.assertEqual(seen["afterNew"], seen["afterOld"])


if __name__ == "__main__":
    unittest.main()
