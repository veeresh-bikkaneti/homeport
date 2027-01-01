"""Build R lane A: #340 deck cut off, #341 notebook line, #337 small hardware, dark-mode sky, thinking label,
and long Home Chat messages (RT-09, RT-10)."""
import unittest
from pathlib import Path
from unittest import mock

from agl.app import homeport as snapshot_app
from agl.app import pick
from agl.core import home_chat as core
from agl.core import homeport_view
from agl.platform import download_size, home_chat_model, homeport_server
from agl.ui import homeport_deck

ROOT = Path(__file__).resolve().parent.parent
MANUAL = ("Homeport didn't start Ollama, so it won't restart it. To change the notebook size, set "
          "OLLAMA_CONTEXT_LENGTH in Ollama's own settings, then restart Ollama.")


class DeckWrapsTheManualStep(unittest.TestCase):
    def test_the_whole_step_is_readable_at_80_and_118_columns(self):
        for width in (80, 118):
            lines = homeport_deck.render({"word": "Ready", "verdict": "ok"}, width=width, plain=True, message=MANUAL)
            self.assertIn(MANUAL, " ".join(lines))
            self.assertTrue(all(len(line) <= width for line in lines))


class NotebookLine(unittest.TestCase):
    def test_a_low_fill_is_calm(self):
        for fill in (0, 10, 54):
            line = str(homeport_view._notebook(fill, 8192, 90))
            self.assertNotIn("filling up", line)
            self.assertNotIn("amber", line)

    def test_from_the_nudge_it_still_warns(self):
        self.assertIn("filling up", str(homeport_view._notebook(55, 8192, 90)))

    def test_a_request_with_no_counts_is_not_reported(self):
        loaded = {"name": "m", "context_length": 8192}
        self.assertIsNone(snapshot_app._context_fill(loaded, [{"model": "m", "prompt": None, "answer": None}]))


class SmallHardware(unittest.TestCase):
    def vitals(self, ram, vram):
        said = []
        hw = {"ram_gb": ram, "vram_gb": vram, "gpu_name": "none"}
        pick._print_vitals(hw, {"gpu_known": False, "free_disk_gb": 100}, 0.0, 4.0, out=said.append)
        return "\n".join(said)

    def test_8_gb_without_a_gpu_is_told_plainly(self):
        self.assertIn("can't do coding work", self.vitals(8.0, 0.0))

    def test_bigger_machines_are_not(self):
        self.assertNotIn("can't do coding work", self.vitals(32.0, 0.0))
        self.assertNotIn("can't do coding work", self.vitals(8.0, 8.0))

    def test_llama32_3b_size_is_within_ten_percent_of_the_pull(self):
        with mock.patch.object(download_size, "ollama_registry_size", return_value=None):
            found = download_size.resolve("llama3.2:3b")
        self.assertAlmostEqual(found["gb"], 2.0, delta=0.2)


class PageSources(unittest.TestCase):
    def test_the_island_sky_follows_the_theme(self):
        play = (ROOT / "assets" / "island" / "play.js").read_text(encoding="utf-8")
        built = (ROOT / "agl/ui/homeport_web/scene/island-view.js").read_text(encoding="utf-8")
        for text in (play, built):
            self.assertIn("--sky1", text)
            self.assertIn("data-theme", text)

    def test_the_island_stops_drawing_while_its_screen_is_hidden(self):
        play = (ROOT / "assets" / "island" / "play.js").read_text(encoding="utf-8")
        self.assertIn("const off = motionOff() || hidden() || document.hidden;", play)
        self.assertIn("return !canvas.clientWidth;", play)

    def test_the_thinking_label_goes_when_reply_words_start(self):
        chat = (ROOT / "agl/ui/homeport_web/components/home-chat.js").read_text(encoding="utf-8")
        delta = next(line for line in chat.splitlines() if 'data.type === "delta"' in line)
        self.assertIn("refs.thinking.hidden = true", delta)


class LongMessages(unittest.TestCase):
    def test_4001_characters_are_accepted(self):
        self.assertEqual(len(core.validate_message("x" * 4001)), 4001)

    def test_a_long_body_is_not_413(self):
        self.assertGreaterEqual(homeport_server.CHAT_MAX_BODY, 4 * core.MAX_MESSAGE)

    def test_more_than_the_window_holds_is_refused_in_plain_words(self):
        request = {"model": "m", "messages": [{"role": "user", "content": "x" * 20000}]}
        with mock.patch.object(home_chat_model, "_loaded_context", return_value=4096):
            with self.assertRaisesRegex(ValueError, "too long for this model's window"):
                home_chat_model._check_fits(request)
        with mock.patch.object(home_chat_model, "_loaded_context", return_value=32768):
            home_chat_model._check_fits(request)

    def test_a_short_message_asks_ollama_nothing(self):
        with mock.patch.object(home_chat_model, "_loaded_context", side_effect=AssertionError):
            home_chat_model._check_fits({"model": "m", "messages": [{"role": "user", "content": "hi"}]})


if __name__ == "__main__":
    unittest.main()
