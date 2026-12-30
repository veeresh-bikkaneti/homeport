"""Review findings: an interrupted upgrade, a half-made backup, late imports, bad chat ids, embedding models."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agl.app import home_chat_http
from agl.platform import chat_db, home_chat_model
from agl.platform.home_chat_store import PersonaStore

FIXTURE = Path(__file__).parent / "fixtures" / "old_persona_v1"
PID = "old-helper"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / PID
        shutil.copytree(FIXTURE, self.folder)

    def tearDown(self):
        self.tmp.cleanup()

    def test_an_interrupted_upgrade_keeps_every_message_on_the_next_try(self):
        with mock.patch.object(chat_db, "_now", side_effect=OSError("power cut")), self.assertRaises(OSError):
            PersonaStore(self.root).history(PID)
        self.assertEqual(len(PersonaStore(self.root).history(PID)), 6)

    def test_a_half_made_backup_is_never_kept_as_the_backup(self):
        def half(src, dst):
            Path(dst).write_bytes(b"half")
            raise OSError("disk full")

        with mock.patch.object(chat_db.shutil, "copy2", half), self.assertRaises(OSError):
            PersonaStore(self.root).history(PID)
        PersonaStore(self.root).history(PID)
        backup = self.folder / chat_db.BACKUP / chat_db.NAME
        self.assertEqual(backup.read_bytes(), (FIXTURE / "chat.db").read_bytes())

    def test_old_json_is_imported_before_a_new_chat_is_made(self):
        (self.folder / chat_db.NAME).unlink()
        rows = [{"role": "user", "content": "from json"}]
        (self.folder / chat_db.OLD_JSON).write_text(json.dumps(rows), encoding="utf-8")
        store = PersonaStore(self.root)
        new = store.new_chat(PID)
        self.assertEqual(store.history(PID, new["id"]), [])

    def test_a_chat_id_this_persona_lacks_is_404_not_500(self):
        for bad in (999, "1", {"a": 1}):
            for path in ("/api/chat", "/api/chat/stream"):
                body = json.dumps({"persona_id": PID, "message": "hi", "chat_id": bad}).encode()
                status, _ = home_chat_http.handle("POST", path, body, store=PersonaStore(self.root),
                                                  model_call=lambda r: "ok", model_stream=lambda r: iter(()))
                self.assertEqual(status, 404, (path, bad))

    def test_a_loaded_embedding_model_never_answers(self):
        loaded = {"models": [{"name": "nomic-embed-text:latest", "details": {"family": "nomic-bert"}},
                             {"name": "all-minilm:latest", "details": {"family": "bert"}},
                             {"name": "qwen:7b", "details": {"family": "qwen2"}}]}
        with mock.patch.object(home_chat_model.http, "get_json", return_value=loaded):
            self.assertEqual(home_chat_model.loaded_model(), "qwen:7b")


if __name__ == "__main__":
    unittest.main()
