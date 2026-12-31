"""agl/core/homeport_screens.py: the new view keys (header, live, screens) and their readings (contract section 3)."""

import types
import unittest
from unittest import mock

from agl.app import homeport_serve
from agl.core import homeport_screens, homeport_view

OLD_KEYS = {"state", "word", "verdict", "lines", "stations", "budget", "needs", "events", "requests", "tiles",
            "commands", "choices", "models", "log", "refresh_s"}


class ReadingTests(unittest.TestCase):
    def test_a_real_value_keeps_its_unit(self):
        self.assertEqual(homeport_screens.reading(7, "%"), {"value": 7, "unit": "%"})

    def test_a_missing_value_says_why_and_never_becomes_zero(self):
        self.assertEqual(homeport_screens.reading(None, reason="No CPU counter yet."),
                         {"not_reported": "No CPU counter yet."})


class SysloadTests(unittest.TestCase):
    def test_cpu_is_percent_and_ram_is_gb_with_one_decimal(self):
        live = homeport_screens.sysload_readings({"cpu_pct": 7.0, "ram_used": 9_400_000_000,
                                                  "ram_total": 15_800_000_000})
        self.assertEqual(live["cpu_load"], {"value": 7.0, "unit": "%"})
        self.assertEqual(live["ram_used"], {"value": 9.4, "unit": "GB"})
        self.assertEqual(live["ram_total"], {"value": 15.8, "unit": "GB"})

    def test_the_first_cpu_sample_is_not_reported_not_zero(self):
        live = homeport_screens.sysload_readings({"cpu_pct": None, "ram_used": None, "ram_total": None})
        self.assertIn("not_reported", live["cpu_load"])
        self.assertIn("not_reported", live["ram_used"])
        self.assertNotIn(0, [live[key].get("value") for key in live])


class HeaderTests(unittest.TestCase):
    def test_an_unnamed_model_is_not_reported(self):
        header = homeport_screens.header("UNLOADED", None)
        self.assertEqual(header["model"], {"not_reported": "No model is named right now."})
        self.assertEqual(header["state"], "UNLOADED")

    def test_switch_and_unload_follow_the_state(self):
        self.assertFalse(homeport_screens.header("STOPPED", None)["can_switch"])
        ready = homeport_screens.header("IDLE", "qwen2.5:7b")
        self.assertEqual((ready["can_switch"], ready["can_unload"]), (True, True))
        self.assertEqual(ready["status_line"], "Loaded and waiting.")


class ViewKeysTests(unittest.TestCase):
    def test_build_adds_the_three_keys_and_keeps_every_old_key(self):
        view = homeport_view.build({})
        self.assertLessEqual(OLD_KEYS, set(view))
        self.assertTrue({"header", "live", "screens"} <= set(view))

    def test_live_carries_the_sysload_readings_from_the_snapshot(self):
        view = homeport_view.build({"sysload": {"cpu_pct": 7.0, "ram_used": 9_400_000_000,
                                                "ram_total": 15_800_000_000}})
        self.assertEqual(view["live"]["cpu_load"], {"value": 7.0, "unit": "%"})
        self.assertEqual(view["live"]["ram_total"], {"value": 15.8, "unit": "GB"})

    def test_live_names_every_contract_reading_so_the_pane_can_say_why(self):
        live = homeport_view.build({})["live"]
        for key in ("speed", "context_used", "context_total", "gpu_load", "gpu_mem_used", "gpu_mem_total",
                    "gpu_temp", "gpu_power", "cpu_load", "ram_used", "ram_total", "unload_in"):
            self.assertIn("not_reported", live[key], key)

    def test_the_page_snapshot_carries_cpu_and_ram(self):
        sample = {"cpu_pct": 7.0, "ram_used": 9_400_000_000, "ram_total": 15_800_000_000}
        host = types.SimpleNamespace(server=types.SimpleNamespace(cached=lambda read: read), sysload=lambda: sample)
        live, control = types.SimpleNamespace(port=None), types.SimpleNamespace(project=None)
        with mock.patch.object(homeport_serve, "snapshot", return_value={}), \
                mock.patch.object(homeport_serve.homeport_facts, "extras", return_value={}):
            handlers = homeport_serve.page_handlers(None, host, live, control, None)
            self.assertEqual(handlers["snapshot"]()["sysload"], sample)


if __name__ == "__main__":
    unittest.main()
