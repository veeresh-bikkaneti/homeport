"""The whole Home Chat request fits the loaded window: persona, notes and the new message always go, and the oldest
messages make way. Through the real chat routes, with a fake model and a temp store."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agl.app import home_chat_http
from agl.core import home_chat as core
from agl.platform import home_chat_model
from agl.platform.home_chat_store import PersonaStore

FINAL = {"message": {"content": ""}, "done": True, "eval_count": 3, "eval_duration": 1_000_000}
WINDOW = 16384
NOTE = "my dog is Max"


class WholeRequest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store, self.sent = PersonaStore(Path(tmp.name)), []
        self.sam = self.store.create("Sam", "Answer in one short sentence.")["id"]
        self.store.add_fact(self.sam, NOTE)

    def stream(self, request):
        self.sent.append(request["messages"])
        return (piece for piece in [{"message": {"content": "Okay."}}, FINAL])

    def call(self, request):
        self.sent.append(request["messages"])
        return "Okay."

    def post(self, message, window=WINDOW, path="/api/chat/stream"):
        extra = {"window_of": lambda model: window} if window else {}
        body = json.dumps({"persona_id": self.sam, "message": message}).encode()
        return home_chat_http.handle("POST", path, body, store=self.store, model_call=self.call,
                                     model_stream=self.stream, **extra)

    def fill(self, exchanges=20, size=2000):
        for i in range(exchanges):
            self.store.append_exchange(self.sam, f"q{i} " + "x" * size, f"a{i} " + "y" * size)

    def test_a_long_chat_keeps_the_notes_and_drops_the_oldest_rows(self):
        self.fill()
        for path in ("/api/chat/stream", "/api/chat"):
            with self.subTest(path=path):
                status, answer = self.post("What is my dog's name?", path=path)
                self.assertEqual(status, 200)
                done = answer if isinstance(answer, dict) else json.loads(list(answer)[-1])
                system, *rows, asked = self.sent[-1]
                self.assertLessEqual(sum(len(row["content"]) for row in self.sent[-1]), core.message_limit(WINDOW))
                self.assertTrue(system["content"].startswith("Answer in one short sentence."))
                self.assertIn(NOTE, system["content"])
                self.assertIn(core.FACTS_END, system["content"])
                self.assertEqual(asked["content"], "What is my dog's name?")
                self.assertTrue(rows[-1]["content"].startswith("a19 " if path.endswith("stream") else "Okay."))
                self.assertGreater(len(rows), 10)
                self.assertEqual(done["notice"], core.MAY_FORGET)

    def test_a_row_dropped_for_room_can_still_be_recalled(self):
        self.store.append_exchange(self.sam, "My sister Anna is allergic to walnuts.", "Noted.")
        self.fill(15, 2000)
        self.post("What is my sister allergic to?")
        self.assertIn("walnuts", self.sent[-1][0]["content"])
        self.assertNotIn("walnuts", str(self.sent[-1][1:]))

    def test_every_size_of_chat_stays_inside_every_window(self):
        self.fill(30, 700)
        for window in (4096, 5000, 8192, 16384, 131072):
            with self.subTest(window=window):
                self.assertEqual(self.post("Tell me about q3 x", window)[0], 200)
                self.assertLessEqual(sum(len(r["content"]) for r in self.sent[-1]), core.message_limit(window))
                self.assertIn(NOTE, self.sent[-1][0]["content"])

    def test_notes_plus_message_over_the_window_is_refused_with_the_numbers(self):
        message = "z" * (core.message_limit(WINDOW) - 100)  # fits alone, not beside the notes
        status, answer = self.post(message)
        self.assertEqual(status, 400)
        self.assertIn("too long for this model's window", answer["error"])
        self.assertIn(str(len(message)), answer["error"])
        self.assertEqual(self.sent, [])

    def test_a_small_window_still_sends_the_newest_rows_that_fit(self):
        self.sam = self.store.create("Long", "Be kind. " * 220)["id"]
        for i in range(20):
            self.store.add_fact(self.sam, f"note {i} " + "n" * 80)
        self.fill(5, 100)
        message = "m" * 1000
        self.assertEqual(self.post(message, 4096)[0], 200)
        system, *rows, asked = self.sent[-1]
        room = core.message_limit(4096) - sum(len(row["content"]) for row in (system, asked)) - 2 * core.ROW_COST
        self.assertTrue(0 < room < core.RECALL_ROOM, room)  # the case: rows fit, a recall block does not
        self.assertTrue(rows, "no history was sent although some fits")
        self.assertTrue(rows[-1]["content"].startswith("a4 "))
        self.assertLessEqual(sum(len(row["content"]) + core.ROW_COST for row in rows), room)

    def test_with_no_known_window_the_newest_forty_rows_go(self):
        self.fill(25)
        self.post("hi", window=None)
        self.assertEqual(len(self.sent[-1]), 1 + core.HISTORY_WINDOW + 1)

    def test_a_short_chat_gets_no_notice(self):
        self.fill(2, 50)
        _, frames = self.post("hi")
        self.assertEqual(json.loads(list(frames)[-1])["notice"], "")
        self.assertEqual(len(self.sent[-1]), 6)


class WindowOfTheModel(unittest.TestCase):
    def test_a_persona_without_a_model_uses_the_default_one(self):
        with mock.patch.object(home_chat_model, "_loaded_context", side_effect={"mine": 4096, "own": 8192}.get):
            self.assertEqual(home_chat_model.loaded_window("", {"LOCAL_LLM_MODEL": "mine"}), 4096)
            self.assertEqual(home_chat_model.loaded_window("own", {}), 8192)
            self.assertIsNone(home_chat_model.loaded_window("", {}))


if __name__ == "__main__":
    unittest.main()
