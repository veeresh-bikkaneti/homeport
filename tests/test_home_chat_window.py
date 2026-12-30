"""#392: Home Chat always knows the window it sends with, loaded model or not, and sends it as num_ctx."""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agl.core import home_chat as core  # noqa: E402
from agl.platform import home_chat_model as model_io  # noqa: E402

PERSONA = {"model": "m:1b", "system_prompt": "Be brief."}


class ChatWindowTests(unittest.TestCase):
    def window(self, loaded, shown, environ=None, vram=16):
        with mock.patch.object(model_io, "_loaded_context", lambda _m: loaded), \
                mock.patch.object(model_io.ollama, "show", lambda *_a, **_k: shown), \
                mock.patch.object(model_io.hardware, "get_hardware_profile", lambda: {"vram_gb": vram}):
            return model_io.chat_window("m:1b", environ or {})

    def test_a_loaded_model_uses_exactly_its_window(self):
        self.assertEqual(self.window(32768, {"parameters": "num_ctx 8192"}), 32768)

    def test_an_unloaded_model_still_has_a_window(self):
        self.assertEqual(self.window(None, {"parameters": "num_ctx 8192"}), 8192)
        self.assertEqual(self.window(None, {"parameters": ""}), 4096)

    def test_no_answer_from_ollama_stays_unknown(self):
        self.assertIsNone(self.window(None, None))

    def test_the_stream_sends_the_window_it_trimmed_to(self):
        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"turn {i} " + "x" * 900}
                   for i in range(40)]
        request = core.build_chat_request(PERSONA, history, "what did I say?", window=4096)
        self.assertTrue(core.left_out(history, request))
        sent = {}

        def open_url(_url, **kwargs):
            sent.update(json.loads(kwargs["data"]))
            return io.BytesIO(b"")

        with mock.patch.object(model_io, "chat_window", lambda *_a: 4096), \
                mock.patch.object(model_io, "_loaded_context", lambda _m: None), \
                mock.patch.object(model_io.http, "open_url", open_url):
            model_io.ollama_stream_call(request, "http://127.0.0.1:11434")
        self.assertEqual(sent["options"]["num_ctx"], 4096)


if __name__ == "__main__":
    unittest.main()
