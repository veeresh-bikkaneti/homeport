"""Home Chat chats: one persona, many chats. New chat sends no old message; old folders open whole, after a backup."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agl.app import home_chat as app_chat
from agl.platform.home_chat_store import PersonaStore

FIXTURE = Path(__file__).parent / "fixtures" / "old_persona_v1"
PID = "old-helper"


class FakeModel:
    """Stands in for the local model server and keeps every request it was sent."""

    def __init__(self, reply="ok"):
        self.reply = reply
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return self.reply


class OldFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(FIXTURE, self.root / PID)
        self.folder = self.root / PID

    def tearDown(self):
        self.tmp.cleanup()

    def test_old_folder_opens_with_every_message_and_fact(self):
        store = PersonaStore(self.root)
        self.assertEqual(
            [row["content"] for row in store.history(PID)],
            ["question 0", "answer 0", "question 1", "answer 1", "question 2", "answer 2"])
        self.assertEqual(store.facts(PID), ["The user lives in Leeds.", "The user has a cat called Miso."])

    def test_first_open_backs_up_the_old_database_before_it_changes(self):
        PersonaStore(self.root).history(PID)
        backup = self.folder / "backup-before-chats" / "chat.db"
        self.assertTrue(backup.is_file(), "no backup was made before the storage changed")
        self.assertEqual(backup.read_bytes(), (FIXTURE / "chat.db").read_bytes())

    def test_old_rows_land_in_one_chat(self):
        store = PersonaStore(self.root)
        chats = store.list_chats(PID)
        self.assertEqual(len(chats), 1)
        self.assertEqual(len(store.history(PID, chats[0]["id"])), 6)


class ChatScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(FIXTURE, self.root / PID)
        self.store = PersonaStore(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_chat_sends_no_old_message(self):
        new = self.store.new_chat(PID)
        model = FakeModel("hi there")
        app_chat.chat(self.store, model, PID, "hello", chat_id=new["id"])
        sent = json.dumps(model.requests[0]["messages"])
        for old in ("question 0", "answer 0", "question 2", "answer 2"):
            self.assertNotIn(old, sent)
        self.assertIn("hello", sent)

    def test_a_late_reply_to_the_old_chat_leaves_the_new_chat_on_screen(self):
        old = self.store.active_chat(PID)
        new = self.store.new_chat(PID)
        self.store.append_exchange(PID, "late question", "late reply", chat_id=old)
        self.assertEqual(self.store.active_chat(PID), new["id"])

    def test_history_of_a_new_chat_is_empty(self):
        new = self.store.new_chat(PID)
        self.assertEqual(self.store.history(PID, new["id"]), [])

    def test_removed_fact_is_not_in_the_next_request(self):
        self.store.forget_fact(PID, 0)
        model = FakeModel()
        app_chat.chat(self.store, model, PID, "what do you know about me?")
        self.assertNotIn("Leeds", json.dumps(model.requests[0]))
        self.assertIn("Miso", json.dumps(model.requests[0]))


if __name__ == "__main__":
    unittest.main()
