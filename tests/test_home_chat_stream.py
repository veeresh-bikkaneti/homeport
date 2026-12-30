"""Home Chat streaming: frames, Stop, and the wire to Ollama. Fakes only: no sockets, no processes."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agl.app import home_chat_http
from agl.platform import home_chat_model, homeport_server
from agl.platform.home_chat_store import PersonaStore

FINAL = {"message": {"content": ""}, "done": True, "eval_count": 14, "eval_duration": 700_000_000,
         "prompt_eval_count": 20, "context": 4096}


def words(*texts, final=FINAL):
    return [{"message": {"content": t}} for t in texts] + ([final] if final else [])


class Upstream:
    """Stands in for the model: hands out pieces and remembers whether it was hung up on."""

    def __init__(self, pieces):
        self.pieces, self.closed = iter(pieces), False

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.pieces)

    def close(self):
        self.closed = True


class StreamRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = PersonaStore(Path(tmp.name))
        self.who = self.store.create("Sam", "", "m1")["id"]

    def ask(self, pieces):
        self.upstream = Upstream(pieces)
        body = json.dumps({"persona_id": self.who, "message": "hi"}).encode()
        return home_chat_http.handle("POST", "/api/chat/stream", body, store=self.store, model_call=None,
                                     model_stream=lambda request: self.upstream)

    def saved(self):
        return [row["content"] for row in self.store.history(self.who)]

    def test_text_arrives_piece_by_piece_and_ends_with_native_timings(self):
        status, frames = self.ask(words("Your ", "name"))
        got = [json.loads(line) for line in frames]
        self.assertEqual(status, 200)
        self.assertEqual([f["text"] for f in got if f["type"] == "delta"], ["Your ", "name"])
        self.assertEqual([f["tokens"] for f in got if f["type"] == "stats"], [1, 2])
        done = got[-1]
        self.assertEqual((done["type"], done["tokens"], done["tok_s"]), ("done", 14, 20.0))
        self.assertIsNotNone(done["first_word_s"])
        self.assertEqual(self.saved(), ["hi", "Your name"])

    def test_stop_hangs_up_on_the_model_and_keeps_what_was_written(self):
        _, frames = self.ask(words("Okay, ", "never read"))
        next(frames)
        frames.close()
        self.assertTrue(self.upstream.closed)
        self.assertEqual(self.saved(), ["hi", "Okay, "])

    def test_a_finished_reply_with_only_thinking_still_keeps_the_question(self):
        _, frames = self.ask([{"message": {"thinking": "hmm"}}, FINAL])
        list(frames)
        self.assertEqual(self.saved(), ["hi", ""])

    def test_stop_while_it_is_still_thinking_keeps_the_question(self):
        _, frames = self.ask([{"message": {"thinking": "hmm"}}, FINAL])
        next(frames)
        frames.close()
        self.assertEqual(self.saved(), ["hi", ""])

    def test_a_history_that_cannot_be_written_says_so(self):
        _, frames = self.ask(words("a"))
        with mock.patch.object(self.store, "append_exchange", side_effect=PermissionError):
            last = json.loads(list(frames)[-1])
        self.assertEqual((last["type"], last["error"]), ("error", "chat storage failed"))

    def test_a_reply_with_no_final_message_is_an_error_not_a_done(self):
        _, frames = self.ask(words("half", final=None))
        self.assertEqual(json.loads(list(frames)[-1])["type"], "error")

    def test_a_bad_message_fails_before_anything_streams(self):
        status, payload = home_chat_http.handle(
            "POST", "/api/chat/stream", b'{"persona_id": "nobody", "message": "hi"}', store=self.store,
            model_call=None, model_stream=lambda request: self.fail("the model was called"))
        self.assertEqual((status, list(payload)), (404, ["error"]))


class WireTests(unittest.TestCase):
    def test_asks_ollama_natively_and_adds_the_loaded_window_to_the_last_message(self):
        reply = io.BytesIO(b'{"message":{"content":"a"}}\n{"done":true}\n')
        with mock.patch.object(home_chat_model.http, "open_url", return_value=reply) as opened, \
                mock.patch.object(home_chat_model, "_loaded_context", return_value=4096):
            got = list(home_chat_model.ollama_stream_call(
                {"model": "m1", "messages": [], "max_tokens": 9}, "http://127.0.0.1:11434", {}))
        self.assertEqual(opened.call_args.args[0], "http://127.0.0.1:11434/api/chat")
        self.assertEqual(json.loads(opened.call_args.kwargs["data"]),
                         {"model": "m1", "messages": [], "stream": True, "options": {"num_predict": 9, "num_ctx": 4096}})
        self.assertEqual(got[-1], {"done": True, "context": 4096})
        self.assertTrue(reply.closed)

    def test_the_server_sends_a_stream_with_no_length_and_closes_it_when_the_page_hangs_up(self):
        frames = Upstream(["a\n", "b\n"])

        class Gone:
            def write(self, data):
                raise BrokenPipeError

        homeport_server.write_stream(Gone(), frames)
        self.assertTrue(frames.closed)
        _, headers, _ = homeport_server._reply(200, homeport_server.STREAM_TYPE, frames)
        self.assertNotIn("Content-Length", headers)


if __name__ == "__main__":
    unittest.main()
