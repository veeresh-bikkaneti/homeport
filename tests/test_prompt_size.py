"""The download prompt must show the size the menu showed and the pull fetches (qwen3.5:2b: 2.7 GB, not ~1.1)."""
import types
import unittest
from unittest import mock

from agl.app import newer, pick
from agl.core import menu
from agl.platform import download_size

MANIFEST = {"layers": [{"size": 671_000_000}, {"size": 2_029_000_000}]}
HW = {"vram_gb": 0, "ram_gb": 8}
RES = {"gpu_known": False, "free_vram_gb": 0, "free_ram_gb": 6, "free_disk_gb": 90, "disk_total_gb": 120}


class PromptSize(unittest.TestCase):
    def setUp(self):
        download_size.reset_cache()
        self.addCleanup(download_size.reset_cache)
        self.ports = types.SimpleNamespace(
            download_size=download_size, _catalog_size=lambda tag: None,
            model_wizard=types.SimpleNamespace(is_hf_tag=lambda tag: False, TAG_RE=menu.TAG_RE))

    def test_time_spent_at_the_menu_does_not_turn_the_size_into_a_guess(self):
        download_size._STATE["started"] = -1000.0  # the menu sat open far longer than the lookup budget
        with mock.patch.object(download_size.http, "get_json", return_value=MANIFEST):
            plan = pick._plan_download("qwen3.5:2b", HW, RES, ports=self.ports, out=lambda *a: None)
        self.assertEqual((plan["size_gb"], plan["size_source"]), (2.7, "registry"))

    def test_the_menu_size_beats_a_guess_when_the_registry_does_not_answer(self):
        asked = []
        self.ports.pull_gate = types.SimpleNamespace(ask_pull=lambda plan, _i: asked.append(dict(plan)) or "no")
        with mock.patch.object(download_size.http, "get_json", side_effect=OSError), \
                mock.patch.dict("os.environ", {"HOMEPORT_OFFLINE": "", "AGL_OFFLINE": ""}):
            pick._pull_with_gate_status("qwen3.5:2b", True, HW, RES, ports=self.ports, out=lambda *a: None,
                                        shown_gb=2.7)
        self.assertEqual(asked[0]["size_gb"], 2.7)
        self.assertNotEqual(asked[0]["size_source"], "estimate")

    def test_the_pick_flow_hands_the_suggestions_size_to_the_prompt(self):
        class Asked(Exception):
            pass
        asked = []

        def ask_pull(plan, _interactive):
            asked.append(plan["size_gb"])
            raise Asked
        ports = mock.MagicMock()
        ports.get_hardware_profile.return_value = {"vram_gb": 0, "ram_gb": 8, "gpu_name": "g"}
        ports.get_free_resources.return_value = dict(RES)
        ports._free_for_fit.return_value = (0, 6)
        ports.get_installed_ollama_models.return_value = []
        ports.download_size, ports._catalog_size = self.ports.download_size, self.ports._catalog_size
        ports.model_wizard = self.ports.model_wizard
        ports.pull_gate.ask_pull = ask_pull
        ports._plan_download = None  # use the real planner
        suggestion = types.SimpleNamespace(model=types.SimpleNamespace(name="qwen3.5:2b", size_gb=2.7))
        session = types.SimpleNamespace(suggestions=(suggestion,))
        with mock.patch.object(newer, "open_session", return_value=session), \
                mock.patch.object(pick, "_cli_pick", return_value=("pull", "qwen3.5:2b")), \
                mock.patch.object(download_size.http, "get_json", side_effect=OSError), \
                mock.patch.dict("os.environ", {"HOMEPORT_OFFLINE": "", "AGL_OFFLINE": ""}), \
                self.assertRaises(Asked):
            pick.select_and_pull_model("http://x", None, True, ports=ports, out=lambda *a: None,
                                       ask=lambda *a, **k: "qwen3.5:2b", stage=lambda *a: None, person=True)
        self.assertEqual(asked, [2.7])


if __name__ == "__main__":
    unittest.main()
