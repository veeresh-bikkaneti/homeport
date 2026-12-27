import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import edit_eval_litert  # noqa: E402
import edit_eval_trial  # noqa: E402

OPTS = {"model": "g4", "base_url": "http://x/v1", "litert_model": "m.litertlm",
        "litert_backend": "npu", "litert_cache": "c"}


class LiteRTArmTests(unittest.TestCase):
    def test_arm_l_runs_the_litert_child_with_the_task(self):
        argv = edit_eval_trial.command("L", Path("trial"), "do it", OPTS)
        self.assertTrue(argv[1].endswith("edit_eval_litert.py"), argv[1])
        self.assertEqual(argv[argv.index("--litert-model") + 1], "m.litertlm")
        self.assertEqual(argv[argv.index("--task") + 1], "do it")

    def test_config_swaps_ollama_settings_for_litert_and_keeps_tools_on(self):
        make = edit_eval_litert.litert_config(dict, "m.litertlm", "npu", "c")
        config = make(model="gemma", base_url="u", capabilities="tools off", workspaces=["w"])
        self.assertEqual(config, {"model_path": "m.litertlm", "backend": "npu", "cache_dir": "c",
                                  "workspaces": ["w"]})


if __name__ == "__main__":
    unittest.main()
