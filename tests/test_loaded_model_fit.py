"""A loaded model must not make every other model look like it needs the CPU: Ollama unloads it to make room."""

import types
import unittest
from unittest import mock

from agl.app import pick
from agl.core import menu

GIB = 1024 ** 3


def ports_with_loaded(*sizes_gib):
    rows = [{"name": f"loaded{i}:latest", "size": s * GIB, "size_vram": s * GIB} for i, s in enumerate(sizes_gib)]
    return types.SimpleNamespace(http=types.SimpleNamespace(get_json=lambda url, timeout: {"models": rows}))


class LoadedModelFit(unittest.TestCase):
    hw = {"vram_gb": 16.0, "ram_gb": 64.0}
    res = {"free_vram_gb": 2.0, "gpu_known": True, "free_ram_gb": 40.0}

    def fit(self, ports):
        with mock.patch.dict("os.environ", {}, clear=True):
            res = pick.with_held_vram(self.res, "http://127.0.0.1:11434/v1", ports=ports)
            return pick._free_for_fit(self.hw, res)

    def test_a_smaller_model_that_fits_the_card_still_says_so(self):
        vram, ram = self.fit(ports_with_loaded(9))
        self.assertEqual(vram, 11.0)
        self.assertEqual(menu.speed_label(9.0, vram, ram), "Fast")

    def test_memory_another_program_holds_is_not_counted(self):
        vram, _ram = self.fit(ports_with_loaded(1))
        self.assertEqual(vram, 3.0)

    def test_never_more_than_the_card(self):
        self.assertEqual(menu.reclaimable_vram(10.0, 9.0, 16.0), 16.0)

    def test_nothing_loaded_changes_nothing(self):
        self.assertEqual(self.fit(ports_with_loaded())[0], 2.0)


if __name__ == "__main__":
    unittest.main()
