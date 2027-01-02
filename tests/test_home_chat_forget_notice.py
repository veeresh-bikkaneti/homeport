"""Home Chat says so when the model may no longer see the oldest messages (#330)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agl.app import home_chat_http
from agl.core import home_chat as core
from agl.platform import home_chat_model, home_chat_store


class NoticeRuleTests(unittest.TestCase):
    def test_row_window(self):
        self.assertEqual(core.forget_notice(40), "")
        self.assertEqual(core.forget_notice(41), core.MAY_FORGET)

    def test_full_context_warns_and_roomy_context_does_not(self):
        self.assertEqual(core.forget_notice(38, 8152, 8192), core.MAY_FORGET)
        self.assertEqual(core.forget_notice(38, 8913, 16384), "")

    def test_missing_numbers_are_ignored(self):
        self.assertEqual(core.forget_notice(2, None, 8192), "")
        self.assertEqual(core.forget_notice(2, 8000, None), "")


class NoticeStyleTests(unittest.TestCase):
    def test_the_notice_is_styled(self):
        css = Path(__file__).resolve().parent.parent / "agl/ui/homeport_web/styles/home-chat.css"
        self.assertIn(".chat-forgets {", css.read_text(encoding="utf-8"))


class AdapterTests(unittest.TestCase):
    REPLY = {"message": {"content": "hi"}, "prompt_eval_count": 8152}

    def setUp(self):  # the window that is sent has its own test; here it would ask a real Ollama
        stub = mock.patch.object(home_chat_model, "chat_window", return_value=None)
        stub.start()
        self.addCleanup(stub.stop)

    def call(self, ps):
        with mock.patch.object(home_chat_model.ollama, "chat_json", return_value=self.REPLY), \
                mock.patch.object(home_chat_model.http, "get_json", **ps):
            return home_chat_model.ollama_model_call({"model": "m", "messages": []}, "http://127.0.0.1:11434", {})

    def test_keeps_the_token_count_and_the_loaded_window(self):
        reply = self.call({"return_value": {"models": [{"name": "m:latest", "context_length": 8192}]}})
        self.assertEqual((reply, reply.prompt_tokens, reply.context), ("hi", 8152, 8192))

    def test_the_window_check_skips_the_pass_through(self):
        with mock.patch.object(home_chat_model.ollama, "chat_json", return_value=self.REPLY), \
                mock.patch.object(home_chat_model.config, "ollama_api_base", return_value="http://127.0.0.1:11434"), \
                mock.patch.object(home_chat_model.http, "get_json", return_value={"models": []}) as ps:
            home_chat_model.ollama_model_call({"model": "m", "messages": []}, "http://127.0.0.1:11437", {})
        self.assertEqual(ps.call_args.args[0], "http://127.0.0.1:11434/api/ps")

    def test_an_unreadable_window_never_fails_the_chat(self):
        for ps in ({"side_effect": OSError}, {"return_value": []}, {"return_value": {"models": [None]}}):
            reply = self.call(ps)
            self.assertEqual((reply, reply.context), ("hi", None))


class RouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = home_chat_store.PersonaStore(tmp.name)
        self.pid = self.store.create("P", "", "m")["id"]

    def request(self, method, path, body=None, reply="ok"):
        return home_chat_http.handle(method, path, json.dumps(body).encode() if body else None, store=self.store, model_call=lambda request: reply)[1]

    def test_a_full_window_is_reported_with_the_reply(self):
        payload = self.request("POST", "/api/chat", {"persona_id": self.pid, "message": "hello"},
                               reply=core.ModelReply("ok", prompt_tokens=8152, context=8192))
        self.assertEqual(payload["notice"], core.MAY_FORGET)

    def test_a_persona_deleted_mid_reply_does_not_fail_the_chat(self):
        def model_call(request):
            self.store.delete(self.pid)
            return "ok"

        status, payload = home_chat_http.handle(
            "POST", "/api/chat", json.dumps({"persona_id": self.pid, "message": "hi"}).encode(),
            store=self.store, model_call=model_call)
        self.assertEqual((status, payload["reply"]), (200, "ok"))  # the reply also names the chat and who answered

    def test_long_history_is_reported_on_reply_and_on_reload(self):
        page = f"/api/chat/personas/{self.pid}"
        self.assertNotIn("notice", self.request("GET", page))
        for _ in range(21):
            payload = self.request("POST", "/api/chat", {"persona_id": self.pid, "message": "hello"})
        self.assertEqual(payload["notice"], core.MAY_FORGET)
        self.assertEqual(self.request("GET", page)["notice"], core.MAY_FORGET)


if __name__ == "__main__":
    unittest.main()
