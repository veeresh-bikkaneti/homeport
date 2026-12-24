"""Which models Home Chat personas use, read strictly: unknown is never the same as unused (#331)."""
import tempfile
import unittest
from pathlib import Path

from agl.platform import home_chat_store


class PersonaModelsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "personas"

    def test_lists_each_personas_model(self):
        self.assertEqual(home_chat_store.persona_models(self.root), [])
        store = home_chat_store.PersonaStore(self.root)
        store.create("A", "", "qwen2.5:14b")
        store.create("B", "", "")
        self.assertEqual(home_chat_store.persona_models(self.root), ["qwen2.5:14b"])

    def test_a_damaged_persona_raises(self):
        (self.root / "a").mkdir(parents=True)
        (self.root / "a" / "persona.json").write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            home_chat_store.persona_models(self.root)


if __name__ == "__main__":
    unittest.main()
