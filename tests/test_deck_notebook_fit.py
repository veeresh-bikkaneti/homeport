"""RC-10c: the deck offers a bigger notebook (context window) only when the card can hold it.

Shape: qwen2.5:14b, 9.0 GB of weights, 196608 KV bytes a token (same as test_deck_fit_kv), loaded at 16K.
Ports are fakes. No sockets, no processes.
"""
import json
import unittest
from types import SimpleNamespace

from agl.app import homeport as snapshot_app
from agl.app import homeport_facts
from agl.core import homeport_commands, homeport_view, window_fit

GIB = 2 ** 30
MIB = 2 ** 20
PER_TOKEN = 196608
WEIGHTS = 9_000_000_000
QWEN = {"general.architecture": "qwen2", "qwen2.block_count": 48, "qwen2.attention.head_count": 40,
        "qwen2.attention.head_count_kv": 8, "qwen2.embedding_length": 5120, "qwen2.context_length": 131072}
NAME = "qwen2.5:14b"


def _loaded(window=16384, vram_share=1.0):
    size = WEIGHTS + PER_TOKEN * window
    return {"name": NAME, "size": size, "size_vram": int(size * vram_share), "context_length": window}


def _gpu(total_gib, other_mib=0, loaded=None):
    """A card of `total_gib`, with the loaded model's VRAM and `other_mib` of other programs in use."""
    used = (loaded or _loaded())["size_vram"] // MIB + other_mib
    return {"vram_total_mb": total_gib * 1024, "vram_used_mb": used}


def _ports(loaded, gpu, shown=None):
    calls = []
    ollama = SimpleNamespace(check_service=lambda: True, loaded_models=lambda: [loaded] if loaded else [])
    if shown is not None:
        def show(name):
            calls.append(name)
            if isinstance(shown, Exception):
                raise shown
            return shown
        ollama.show = show
    ports = SimpleNamespace(ollama=ollama, gpu=SimpleNamespace(read_gpu=lambda: gpu),
                            store=SimpleNamespace(load=lambda: {}))
    return ports, calls


def _view(fill, max_window, window=16384):
    model = _loaded(window)
    snap = {"state": "IDLE", "service_up": True, "model": model, "vram": {"gpu_pct": 100, "spills": False},
            "context_fill": fill, "gpu": {}, "settings": {}, "captions": [], "in_flight": 0}
    if max_window != "unknown":
        snap["context_max"] = max_window
    return homeport_view.build(snap)


def _cmd(view):
    action = view["lines"][1]["action"]
    return action and action["cmd"]


class SetUp(unittest.TestCase):
    def setUp(self):
        homeport_facts._SHAPE_SEEN.clear()


class LargestWindow(unittest.TestCase):
    def test_largest_command_window_that_fits_the_room(self):
        per = PER_TOKEN
        for room_gib, want in ((2.9, 0), (3.0, 16384), (6.0, 32768), (12.0, 65536), (24.0, 131072), (80.0, 131072)):
            with self.subTest(room=room_gib):
                self.assertEqual(window_fit.largest_window(room_gib, per), want)

    def test_the_trained_length_caps_it(self):
        self.assertEqual(window_fit.largest_window(80.0, PER_TOKEN, trained=32768), 32768)

    def test_a_missing_reading_is_unknown(self):
        self.assertIsNone(window_fit.largest_window(None, PER_TOKEN))
        self.assertIsNone(window_fit.largest_window(8.0, None))


class OneListOfWindows(unittest.TestCase):
    def test_the_fit_sum_and_the_context_command_name_the_same_windows(self):
        self.assertEqual(window_fit.COMMAND_WINDOWS, tuple(homeport_commands.CONTEXT_TOKENS.values()))


class ContextMax(SetUp):
    def test_16gb_card_holds_16k_not_32k_or_64k(self):
        loaded = _loaded()
        # 1915 MiB idle/desktop + runtime overhead (measured on 16 GB card) leaves < 6.0 GiB for 32K.
        ports, _ = _ports(loaded, _gpu(16, 1915), {"model_info": QWEN})
        self.assertEqual(homeport_facts.context_max(ports, loaded, _gpu(16, 1915)), 16384)

    def test_20gb_card_holds_32k_not_64k(self):
        loaded = _loaded()
        ports, _ = _ports(loaded, _gpu(20), {"model_info": QWEN})
        self.assertEqual(homeport_facts.context_max(ports, loaded, _gpu(20)), 32768)

    def test_48gb_card_holds_128k(self):
        loaded = _loaded()
        ports, _ = _ports(loaded, _gpu(48), {"model_info": QWEN})
        self.assertEqual(homeport_facts.context_max(ports, loaded, _gpu(48)), 131072)

    def test_the_model_trained_for_less_is_capped(self):
        loaded = _loaded()
        small = dict(QWEN, **{"qwen2.context_length": 32768})
        ports, _ = _ports(loaded, _gpu(48), {"model_info": small})
        self.assertEqual(homeport_facts.context_max(ports, loaded, _gpu(48)), 32768)

    def test_a_model_already_spilling_to_the_cpu_has_no_room(self):
        loaded = _loaded(vram_share=0.7)
        ports, _ = _ports(loaded, _gpu(12, loaded=loaded), {"model_info": QWEN})
        self.assertEqual(homeport_facts.context_max(ports, loaded, _gpu(12, loaded=loaded)), 0)

    def test_any_missing_reading_is_unknown(self):
        loaded = _loaded()
        for label, ports_args, gpu, model in (
                ("no show", (loaded, _gpu(16)), _gpu(16), loaded),
                ("show fails", (loaded, _gpu(16), OSError("refused")), _gpu(16), loaded),
                ("no shape", (loaded, _gpu(16), {"model_info": {}}), _gpu(16), loaded),
                ("no vram reading", (loaded, {}, {"model_info": QWEN}), {}, loaded),
                ("nothing loaded", (None, _gpu(16), {"model_info": QWEN}), _gpu(16), None),
                ("no window reported", (loaded, _gpu(16), {"model_info": QWEN}), _gpu(16),
                 {k: v for k, v in loaded.items() if k != "context_length"})):
            with self.subTest(label):
                homeport_facts._SHAPE_SEEN.clear()
                ports, _ = _ports(*ports_args)
                self.assertIsNone(homeport_facts.context_max(ports, model, gpu))

    def test_each_loaded_model_is_shown_once_across_refreshes(self):
        loaded = _loaded()
        ports, calls = _ports(loaded, _gpu(16), {"model_info": QWEN})
        for _ in range(5):
            homeport_facts.context_max(ports, loaded, _gpu(16))
        self.assertEqual(len(calls), 1)

    def test_a_failed_show_is_not_retried_every_refresh(self):
        loaded = _loaded()
        ports, calls = _ports(loaded, _gpu(16), OSError("refused"))
        for _ in range(3):
            self.assertIsNone(homeport_facts.context_max(ports, loaded, _gpu(16)))
        self.assertEqual(len(calls), 1)


class SnapshotCarriesIt(SetUp):
    def test_snapshot_has_the_fact_and_is_json_safe(self):
        loaded = _loaded()
        ports, calls = _ports(loaded, _gpu(20), {"model_info": QWEN})
        snap = snapshot_app.snapshot(ports)
        snapshot_app.snapshot(ports)
        self.assertEqual(snap["context_max"], 32768)
        json.dumps(snap)
        self.assertEqual(len(calls), 1)

    def test_ports_without_show_leave_the_fact_unknown(self):
        loaded = _loaded()
        ports, _ = _ports(loaded, _gpu(20))
        self.assertNotIn("context_max", snapshot_app.snapshot(ports))

    def test_nothing_loaded_reads_nothing(self):
        ports, calls = _ports(None, {}, {"model_info": QWEN})
        self.assertNotIn("context_max", snapshot_app.snapshot(ports))
        self.assertEqual(calls, [])


class TheDeckOffer(unittest.TestCase):
    def test_16gb_card_at_fill_60_is_not_offered_64k_or_32k(self):
        self.assertIsNone(_cmd(_view(60, 16384)))

    def test_fill_60_offers_the_biggest_that_fits_up_to_64k(self):
        self.assertEqual(_cmd(_view(60, 32768)), "context 32k")
        self.assertEqual(_cmd(_view(60, 65536)), "context 64k")
        self.assertEqual(_cmd(_view(60, 131072)), "context 64k")

    def test_fill_90_offers_128k_only_when_it_fits(self):
        self.assertEqual(_cmd(_view(90, 131072)), "context 128k")
        self.assertEqual(_cmd(_view(90, 65536)), "context 64k")
        self.assertEqual(_cmd(_view(90, 32768)), "context 32k")
        self.assertIsNone(_cmd(_view(90, 16384)))

    def test_it_never_offers_a_window_no_bigger_than_the_one_running(self):
        self.assertIsNone(_cmd(_view(90, 32768, window=32768)))
        self.assertEqual(_cmd(_view(90, 65536, window=32768)), "context 64k")

    def test_a_zero_fit_offers_nothing(self):
        self.assertIsNone(_cmd(_view(90, 0)))

    def test_unknown_keeps_todays_offer(self):
        self.assertEqual(_cmd(_view(60, "unknown")), "context 64k")
        self.assertEqual(_cmd(_view(90, "unknown")), "context 128k")
        self.assertIsNone(_cmd(_view(40, "unknown")))

    def test_a_non_number_fact_counts_as_unknown(self):
        for junk in ("big", True, -5, 1.5):
            with self.subTest(junk=junk):
                self.assertEqual(_cmd(_view(60, junk)), "context 64k")

    def test_the_needs_row_agrees_with_the_notebook_line(self):
        for fill, fact in ((60, 16384), (60, 32768), (90, 131072), (90, "unknown")):
            with self.subTest(fill=fill, fact=fact):
                view = _view(fill, fact)
                needs = [n["action"] for n in view["needs"] if "notebook" in n["text"]]
                self.assertEqual(needs, [view["lines"][1]["action"]])

    def test_nothing_bigger_fits_reads_well_and_points_at_steps(self):
        plain = _view(90, 16384)["lines"][1]["plain"]
        self.assertIn("/steps", plain)
        self.assertNotIn("/steps", _view(90, 131072)["lines"][1]["plain"])
        self.assertNotIn("/steps", _view(90, "unknown")["lines"][1]["plain"])
        self.assertNotIn("/steps", _view(40, 16384)["lines"][1]["plain"])


if __name__ == "__main__":
    unittest.main()
