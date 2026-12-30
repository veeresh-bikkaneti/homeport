import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agl.core import home_chat as core
from agl.platform import chat_db
from agl.platform.home_chat_store import PersonaStore

OLD = Path(__file__).parent / "fixtures" / "home_chat_history_v1.json"


class StoreCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = PersonaStore(temp.name)
        self.pid = self.store.create("Gran")["id"]
        self.folder = Path(temp.name) / self.pid


class TestAppendOnly(StoreCase):
    def test_saving_an_exchange_leaves_older_rows_alone(self):
        self.store.append_exchange(self.pid, "one", "two")
        with chat_db._open(self.folder) as conn:  # any UPDATE or DELETE of a row now fails the save
            for verb in ("UPDATE", "DELETE"):
                conn.execute(f"CREATE TRIGGER no_{verb} BEFORE {verb} ON messages BEGIN SELECT RAISE(ABORT, 'x'); END")
        before = chat_db.rows(self.folder)
        self.assertTrue(self.store.append_exchange(self.pid, "three", "four"))
        self.assertEqual(chat_db.rows(self.folder)[:2], before)
        self.assertEqual(len(self.store.history(self.pid)), 4)

    def test_the_limit_drops_the_oldest(self):
        for n in range(core.STORED_HISTORY // 2 + 3):
            self.store.append_exchange(self.pid, f"q{n}", f"a{n}")
        rows = self.store.history(self.pid)
        self.assertEqual(len(rows), core.STORED_HISTORY)
        self.assertEqual(rows[0]["content"], "q3")
        self.assertEqual(self.store.search(self.pid, "q0"), [])

    def test_hard_reset_leaves_no_copy_behind(self):
        shutil.copy(OLD, self.folder / chat_db.KEPT_JSON)
        self.store.append_exchange(self.pid, "secretword", "ok")
        self.store.hard_reset(self.pid, confirm=True)
        self.assertEqual(self.store.history(self.pid), [])
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["facts.json", "persona.json"])

    def test_delete_removes_the_folder(self):
        self.store.append_exchange(self.pid, "a", "b")
        self.store.delete(self.pid)
        self.assertFalse(self.folder.exists())


class TestOldChatsMoveOver(StoreCase):
    def test_every_row_of_an_old_file_arrives_once(self):
        shutil.copy(OLD, self.folder / chat_db.OLD_JSON)
        expected = json.loads(OLD.read_text(encoding="utf-8"))
        self.assertEqual(self.store.history(self.pid), expected)
        self.assertFalse((self.folder / chat_db.OLD_JSON).exists())
        shutil.copy(OLD, self.folder / chat_db.OLD_JSON)  # as if we stopped before removing it
        self.assertEqual(self.store.history(self.pid), expected)

    def test_a_save_before_any_read_keeps_the_order(self):
        shutil.copy(OLD, self.folder / chat_db.OLD_JSON)
        self.store.append_exchange(self.pid, "new", "reply")
        self.assertEqual([r["content"] for r in self.store.history(self.pid)][-3:], ["Noted.", "new", "reply"])

    def test_a_damaged_old_file_is_not_thrown_away(self):
        (self.folder / chat_db.OLD_JSON).write_text("{not json", encoding="utf-8")
        self.assertEqual(self.store.history(self.pid), [])
        self.assertTrue((self.folder / chat_db.OLD_JSON).exists())


class TestTextSearch(StoreCase):
    def check_search(self):
        self.store.append_exchange(self.pid, "We planted tomatoes", "Nice")
        self.store.append_exchange(self.pid, "The car is blue", "Ok")
        ids = [row["id"] for row in chat_db.rows(self.folder)]
        self.assertEqual(self.store.search(self.pid, "how is the tomato doing?"), ids[:1])
        self.assertEqual(self.store.search(self.pid, "\"quotes\" AND (brackets) *"), [])

    def test_full_text_search(self):
        self.check_search()

    def test_search_without_fts5(self):
        with mock.patch.object(chat_db, "FTS", False):
            self.folder.joinpath(chat_db.NAME).unlink(missing_ok=True)
            self.check_search()
            with chat_db._open(self.folder) as conn:
                self.assertFalse(chat_db._has_fts(conn))


if __name__ == "__main__":
    unittest.main()
