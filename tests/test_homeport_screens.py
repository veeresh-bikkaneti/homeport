"""agl/core/homeport_screens.py: the new view keys (header, live, screens) and their readings (contract section 3)."""

import types
import unittest
from datetime import datetime, timezone
from unittest import mock

from agl.app import homeport_actions, homeport_serve
from agl.core import homeport_commands, homeport_screens, homeport_view, switched_model

OLD_KEYS = {"state", "word", "verdict", "lines", "stations", "budget", "needs", "events", "requests", "tiles",
            "commands", "choices", "models", "log", "refresh_s"}


NOW = datetime(2026, 12, 30, 10, 0, 0, tzinfo=timezone.utc)


def loaded():
    return {"state": "IDLE",
            "model": {"name": "qwen2.5:7b", "context_length": 16384, "expires_at": "2026-12-30T10:04:00Z"},
            "vram": {"gpu_pct": 100, "spills": False},
            "gpu": {"util_pct": 0, "temp_c": 52, "vram_used_mb": 5200, "vram_total_mb": 8192, "power_w": None},
            "requests": [{"model": "qwen2.5:7b", "prompt": 1240, "answer": 200, "write_s": 10.0, "status": "Done"}]}


class ReadingTests(unittest.TestCase):
    def test_a_real_value_keeps_its_unit(self):
        self.assertEqual(homeport_screens.reading(7, "%"), {"value": 7, "unit": "%"})

    def test_a_missing_value_says_why_and_never_becomes_zero(self):
        self.assertEqual(homeport_screens.reading(None, reason="No CPU counter yet."),
                         {"not_reported": "No CPU counter yet."})


class ScreenTests(unittest.TestCase):
    def test_models_say_their_fit_and_offer_a_switch_only_when_it_can_work(self):
        rows = homeport_screens.model_list(
            [{"name": "a:7b", "fit": "gpu"}, {"name": "b:70b", "fit": "too big"}, {"name": "c:7b", "fit": "gpu"}], "a:7b")
        self.assertEqual([(r["loaded"], r["can_switch"]) for r in rows], [(True, False), (False, False), (False, True)])
        self.assertEqual(rows[1]["fit_text"], {"value": "Too big for this PC."})
        self.assertEqual(rows[2]["cmd"], "switch c:7b")

    def test_monitor_requests_are_newest_first_with_fixed_error_words(self):
        snap = loaded()
        snap["requests"].append({"model": "qwen2.5:7b", "agent": "aider", "status": "Error", "prompt": 10})
        requests = homeport_view.build(snap, now=NOW)["screens"]["monitor"]["requests"]
        self.assertEqual([r["status"] for r in requests], ["Error", "Done"])
        self.assertEqual(requests[0]["error"], {"value": "The request failed."})
        self.assertIn("not_reported", requests[0]["total"])

    def test_agents_say_whether_they_go_through_and_when_they_last_asked(self):
        rows = homeport_screens.agent_list([{"name": "aider", "wired": False}], [{"from": "aider", "at": "10:00:00"}])
        self.assertEqual(rows[0]["connect_cmd"], "rewire aider")
        self.assertEqual(rows[0]["last_request"], {"value": "10:00:00"})

    def test_the_connect_button_asks_to_wire_that_agent(self):
        rows = homeport_screens.agent_list([{"name": n, "wired": False} for n in homeport_commands.REWIRABLE], [])
        facts = {"state": "IDLE", "pass_port": 11437, "loaded": "qwen2.5:7b"}
        for row in rows:
            answer = homeport_commands.decide(*homeport_commands.parse(row["connect_cmd"]), facts)
            self.assertEqual((answer.get("run"), answer.get("arg")), ("rewire", row["name"]), answer)
            self.assertIn("ask", answer)

    def test_health_never_calls_an_unread_temperature_fine(self):
        checks = {c["id"]: c["level"] for c in homeport_screens.health("UNLOADED", None, None, None)}
        self.assertEqual(checks, {"service": "ok", "fit": "unknown", "heat": "unknown", "pass": "warn"})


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

    def test_live_reads_the_card_the_window_and_the_last_request(self):
        live = homeport_view.build(loaded(), now=NOW)["live"]
        self.assertEqual(live["gpu_load"], {"value": 0, "unit": "%"})
        self.assertEqual(live["gpu_temp"], {"value": 52, "unit": "C"})
        self.assertEqual(live["gpu_mem_used"], {"value": 5200, "unit": "MB"})
        self.assertEqual(live["gpu_mem_total"], {"value": 8192, "unit": "MB"})
        self.assertIn("not_reported", live["gpu_power"])
        self.assertEqual(live["context_used"], {"value": 1440, "unit": "tokens"})
        self.assertEqual(live["context_total"], {"value": 16384, "unit": "tokens"})
        self.assertEqual(live["speed"], {"value": 20.0, "unit": "tok/s"})
        self.assertEqual(live["unload_in"], {"value": 240, "unit": "s"})
        self.assertEqual(live["fit_text"], {"value": "The model fits on your graphics card."})
        self.assertFalse(live["keep"])

    def test_a_model_kept_loaded_has_no_countdown(self):
        snap = loaded()
        snap["model"]["expires_at"] = "2318-01-01T00:00:00Z"
        live = homeport_view.build(snap, now=NOW)["live"]
        self.assertTrue(live["keep"])
        self.assertIn("not_reported", live["unload_in"])

    def test_the_page_snapshot_carries_cpu_and_ram(self):
        sample = {"cpu_pct": 7.0, "ram_used": 9_400_000_000, "ram_total": 15_800_000_000}
        host = types.SimpleNamespace(server=types.SimpleNamespace(cached=lambda read: read), sysload=lambda: sample)
        live, control = types.SimpleNamespace(port=None), types.SimpleNamespace(project=None)
        with mock.patch.object(homeport_serve, "snapshot", return_value={}), \
                mock.patch.object(homeport_serve.homeport_facts, "extras", return_value={}):
            handlers = homeport_serve.page_handlers(None, host, live, control, None)
            self.assertEqual(handlers["snapshot"]()["sysload"], sample)

    def test_a_switch_made_on_the_page_reaches_the_page_snapshot(self):
        # Switch wrote one record and the page read another, so "Now using <model>" never appeared.
        facts = {"loaded": "qwen:7b", "installed": [{"name": "qwen:7b", "fit": "gpu"}]}
        host = types.SimpleNamespace(server=types.SimpleNamespace(cached=lambda read: read), sysload=lambda: {})
        live, control = types.SimpleNamespace(port=None), types.SimpleNamespace(project=None)
        self.addCleanup(switched_model.note, None)
        homeport_actions.run("switch qwen:7b", True, ports=types.SimpleNamespace(facts=lambda: facts))
        with mock.patch.object(homeport_serve, "snapshot", return_value={}), \
                mock.patch.object(homeport_serve.homeport_facts, "extras", return_value={}):
            handlers = homeport_serve.page_handlers(None, host, live, control, None)
            view = homeport_view.build(handlers["snapshot"]())
        self.assertEqual(view["screens"]["chat"]["switched_model"], {"value": "qwen:7b"})


if __name__ == "__main__":
    unittest.main()
