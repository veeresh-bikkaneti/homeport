"""New chat: the route makes an empty chat, the page uses it, and an old folder opens whole."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from agl.app import home_chat_http
from agl.platform.home_chat_store import PersonaStore

ROOT = Path(__file__).parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "old_persona_v1"
PID = "old-helper"


class FakeModel:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return "ok"


class NewChatRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(FIXTURE, self.root / PID)
        self.store = PersonaStore(self.root)
        self.model = FakeModel()

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, method, path, body=None):
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        return home_chat_http.handle(method, path, raw, store=self.store, model_call=self.model)

    def test_new_chat_route_makes_an_empty_chat(self):
        status, payload = self.call("POST", f"/api/chat/personas/{PID}/chats", {"action": "new"})
        self.assertEqual(status, 201)
        self.assertEqual(payload["chat"]["title"], "New chat")
        self.assertEqual(self.store.history(PID, payload["chat"]["id"]), [])

    def test_reload_shows_the_newest_open_chat_only(self):
        _, made = self.call("POST", f"/api/chat/personas/{PID}/chats", {"action": "new"})
        status, payload = self.call("GET", f"/api/chat/personas/{PID}")
        self.assertEqual(status, 200)
        self.assertEqual(payload["chat_id"], made["chat"]["id"])
        self.assertEqual(payload["history"], [])

    def test_chat_post_with_chat_id_sends_no_old_message(self):
        _, made = self.call("POST", f"/api/chat/personas/{PID}/chats", {"action": "new"})
        status, _ = self.call("POST", "/api/chat", {"persona_id": PID, "message": "hello",
                                                     "chat_id": made["chat"]["id"]})
        self.assertEqual(status, 200)
        sent = json.dumps(self.model.requests[0]["messages"])
        self.assertNotIn("question", sent)
        self.assertIn("hello", sent)

    def test_old_folder_reload_shows_every_old_message_in_one_chat(self):
        status, payload = self.call("GET", f"/api/chat/personas/{PID}")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["history"]), 6)


class NewChatButtonTests(unittest.TestCase):
    def test_new_chat_button_posts_action_new_to_the_chats_route(self):
        text = (ROOT / "agl" / "ui" / "homeport_web" / "components" / "home-chat.js").read_text(encoding="utf-8")
        self.assertRegex(text, r'"POST", "/api/chat/personas/" \+ encodeURIComponent\(\w+\) \+ "/chats", \{ action: "new" \}')


if __name__ == "__main__":
    unittest.main()
