"""Chat tabs, Archive and Bring back, the carry-over and limits for the fridge, and who answers (D2).

Archive hides a chat and can be undone. It deletes nothing, and it is not Hard reset (D8).
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agl.app import home_chat_http
from agl.core import home_chat as core
from agl.core import switched_model
from agl.platform.home_chat_store import PersonaStore

FIXTURE = Path(__file__).parent / "fixtures" / "old_persona_v1"
PID = "old-helper"


class FakeModel:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return "ok"


class ArchiveBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(FIXTURE, self.root / PID)
        self.model = FakeModel()
        self.store = PersonaStore(self.root, answer=self.answer)

    def tearDown(self):
        switched_model.note(None)
        self.tmp.cleanup()

    def answer(self, persona_model):
        return core.answering_model(switched_model.current(), persona_model, None, "")[0]

    def call(self, method, path, body=None):
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        return home_chat_http.handle(method, path, raw, store=self.store, model_call=self.model)

    def new_chat(self):
        status, body = self.call("POST", f"/api/chat/personas/{PID}/chats", {"action": "new"})
        self.assertEqual(status, 201)
        return body["chat"]["id"]

    def say(self, text, chat_id):
        return self.call("POST", "/api/chat", {"persona_id": PID, "message": text, "chat_id": chat_id})


class ChatRouteTests(ArchiveBase):
    def test_one_chat_can_be_read_by_its_id(self):
        cid = self.new_chat()
        self.say("hello there", cid)
        status, body = self.call("GET", f"/api/chat/personas/{PID}/chats/{cid}")
        self.assertEqual(status, 200)
        self.assertEqual(body["chat"]["id"], cid)
        self.assertEqual([row["content"] for row in body["history"]], ["hello there", "ok"])

    def test_an_unknown_chat_is_a_404(self):
        status, _ = self.call("GET", f"/api/chat/personas/{PID}/chats/999999")
        self.assertEqual(status, 404)


class ArchiveRouteTests(ArchiveBase):
    def test_archive_hides_the_chat_and_deletes_nothing(self):
        cid = self.new_chat()
        self.say("keep me", cid)
        status, body = self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "archive"})
        self.assertEqual(status, 200)
        self.assertTrue(body["chat"]["archived"])
        _, detail = self.call("GET", f"/api/chat/personas/{PID}")
        archived = [c for c in detail["chats"] if c["id"] == cid]
        self.assertEqual(len(archived), 1)
        self.assertTrue(archived[0]["archived"])
        _, kept = self.call("GET", f"/api/chat/personas/{PID}/chats/{cid}")
        self.assertIn("keep me", [row["content"] for row in kept["history"]])

    def test_bring_back_shows_the_chat_again(self):
        cid = self.new_chat()
        self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "archive"})
        status, body = self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "restore"})
        self.assertEqual(status, 200)
        self.assertFalse(body["chat"]["archived"])

    def test_archive_survives_a_restart(self):
        cid = self.new_chat()
        self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "archive"})
        restarted = PersonaStore(self.root, answer=self.answer)
        found = [c for c in restarted.list_chats(PID) if c["id"] == cid]
        self.assertTrue(found[0]["archived"])

    def test_an_unknown_action_is_refused(self):
        cid = self.new_chat()
        status, _ = self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "delete"})
        self.assertEqual(status, 400)

    def test_archiving_an_unknown_chat_is_a_404(self):
        status, _ = self.call("POST", f"/api/chat/personas/{PID}/chats/999999", {"action": "archive"})
        self.assertEqual(status, 404)

    def test_the_newest_open_chat_skips_an_archived_one(self):
        cid = self.new_chat()
        self.call("POST", f"/api/chat/personas/{PID}/chats/{cid}", {"action": "archive"})
        _, detail = self.call("GET", f"/api/chat/personas/{PID}")
        self.assertNotEqual(detail["chat_id"], cid)


class DetailAndReplyTests(ArchiveBase):
    def test_persona_detail_carries_the_chat_list_limits_carry_and_answering(self):
        cid = self.new_chat()
        self.say("first", cid)
        _, detail = self.call("GET", f"/api/chat/personas/{PID}")
        self.assertEqual({c["id"] for c in detail["chats"]}, {c["id"] for c in self.store.list_chats(PID)})
        self.assertEqual(set(detail["limits"]), {"facts", "chars", "chars_used"})
        self.assertIsInstance(detail["carry"], list)
        self.assertTrue(all(set(item) == {"title", "text"} for item in detail["carry"]))
        self.assertEqual(set(detail["answering"]), {"model", "source"})

    def test_a_reply_names_the_chat_what_answered_and_what_was_carried(self):
        cid = self.new_chat()
        self.store.add_fact(PID, "I like tea")
        status, body = self.say("second", cid)
        self.assertEqual(status, 200)
        self.assertEqual(body["chat_id"], cid)
        self.assertEqual(set(body["answering"]), {"model", "source"})
        self.assertEqual(body["carried"]["notes"], len(self.store.facts(PID)))  # the fixture already has notes
        self.assertIn("messages", body["carried"])

    def test_a_switch_on_the_page_is_who_answers_and_the_chat_is_carried(self):
        cid = self.new_chat()
        self.say("before the switch", cid)
        switched_model.note("second:7b")
        status, body = self.say("after the switch", cid)
        self.assertEqual(status, 200)
        self.assertEqual(self.model.requests[-1]["model"], "second:7b")
        self.assertEqual(body["answering"], {"model": "second:7b", "source": "switched"})
        sent = [m["content"] for m in self.model.requests[-1]["messages"] if m["role"] != "system"]
        self.assertIn("before the switch", sent)

    def test_a_switch_never_rewrites_the_persona(self):
        cid = self.new_chat()
        before = self.store.get(PID)["model"]
        switched_model.note("second:7b")
        self.say("hi", cid)
        self.assertEqual(self.store.get(PID)["model"], before)


if __name__ == "__main__":
    unittest.main()
