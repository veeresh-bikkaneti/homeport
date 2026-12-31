"""#392: the non-streamed Home Chat call sends the same window as the streamed one."""
import unittest
from unittest import mock

from agl.platform import home_chat_model

BASE = "http://127.0.0.1:11434"


class NonStreamedWindowTests(unittest.TestCase):
    def test_window_is_sent_as_num_ctx_and_the_reply_is_read(self):
        answer = {"message": {"role": "assistant", "content": "hi", "thinking": "hm"}, "prompt_eval_count": 42}
        with mock.patch.object(home_chat_model, "chat_window", return_value=8192), \
                mock.patch.object(home_chat_model, "_loaded_context", return_value=8192), \
                mock.patch.object(home_chat_model.ollama, "chat_json", return_value=answer) as call:
            reply = home_chat_model.ollama_model_call(
                {"model": "m", "messages": [], "max_tokens": 7}, BASE, environ={})
        url, body = call.call_args[0][:2]
        self.assertEqual(url, f"{BASE}/api/chat")
        self.assertEqual(body["options"], {"num_predict": 7, "num_ctx": 8192})
        self.assertFalse(body["stream"])
        self.assertEqual((str(reply), reply.thinking), ("hi", "hm"))


if __name__ == "__main__":
    unittest.main()
