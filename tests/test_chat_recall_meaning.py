import tempfile
import unittest

from agl.app import home_chat as chat_app
from agl.core import chat_memory, home_chat as core
from agl.platform.home_chat_store import PersonaStore

SAID = "I adore growing dahlias."
ASKED = "Which hobby keeps someone outdoors?"


class FakeEmbedder:
    """Texts about flowers or the outdoors point one way, everything else the other."""

    mode = "fake"

    def __init__(self, broken=False):
        self.broken, self.fell_back, self.calls = broken, False, 0

    def embed_text(self, text):
        self.calls += 1
        self.fell_back = self.broken
        return [1.0, 0.0] if ("dahlias" in text or "outdoors" in text) else [0.0, 1.0]


class TestRecallByMeaning(unittest.TestCase):
    def make(self, embedder, said=SAID):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = PersonaStore(temp.name, embedder=lambda: embedder)
        pid = store.create("Gran", model="m")["id"]
        store.append_exchange(pid, said, "Lovely.")
        for n in range(core.HISTORY_WINDOW // 2):  # push it out of the messages that are sent
            store.append_exchange(pid, f"filler {n}", "ok")
        return store, pid

    def system(self, store, pid, message=ASKED):
        seen = []
        chat_app.chat(store, lambda request: seen.append(request) or "yo", pid, message)
        return "".join(m["content"] for m in seen[0]["messages"] if m["role"] == "system")

    def test_a_question_sharing_no_word_still_finds_it(self):
        self.assertFalse(chat_memory.words(SAID) & chat_memory.words(ASKED))
        store, pid = self.make(FakeEmbedder())
        self.assertIn(SAID, self.system(store, pid))

    def test_vectors_are_made_once(self):
        embedder = FakeEmbedder()
        store, pid = self.make(embedder)
        for _ in range(3):
            self.system(store, pid)
        before = embedder.calls
        self.system(store, pid)
        self.assertEqual(embedder.calls - before, 3)  # the question, and the exchange saved since

    def test_another_persona_never_sees_it(self):
        store, pid = self.make(FakeEmbedder())
        other = store.create("Kit", model="m")["id"]
        self.assertNotIn("dahlias", self.system(store, other))

    def test_without_an_embedder_words_still_find_it(self):
        for embedder in (None, FakeEmbedder(broken=True)):
            store, pid = self.make(embedder)
            self.assertIn(SAID, self.system(store, pid, "Are my dahlias fine?"))
            self.assertNotIn(SAID, self.system(store, pid))

    def test_text_search_finds_a_word_far_inside_a_long_paste(self):
        paste = "x. " * chat_memory.MAX_SEARCHED + "The boiler code is kingfisher."
        store, pid = self.make(None, said=paste)
        self.assertIn("kingfisher", self.system(store, pid, "what about kingfisher?"))


if __name__ == "__main__":
    unittest.main()
