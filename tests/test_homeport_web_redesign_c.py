"""Static checks for lane C of the redesign: the menu, live pane, Monitor, Agents, Models and Log screens.
No browser: the rules are read off the files, the same way tests/test_homeport_web.py does it.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "agl" / "ui" / "homeport_web"
COMP = WEB / "components"
STYLES = WEB / "styles"
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
# Lane C owns these style files, so colours stay in tokens.css.
LANE_C_CSS = ("shell.css", "screens.css", "live.css")


def read(path):
    return path.read_text(encoding="utf-8")


class MenuTests(unittest.TestCase):
    def test_the_menu_draws_an_inline_svg_icon_per_screen(self):
        text = read(COMP / "menu.js")
        self.assertIn('svg("svg"', text)
        for name in ("chat", "monitor", "agents", "models", "log"):
            self.assertIn(f"{name}:", text)

    def test_the_menu_slot_is_in_index_and_survives_connecting(self):
        index = read(WEB / "index.html")
        self.assertIn('data-slot="menu"', index)
        self.assertIn('"menu"', read(WEB / "shell" / "main.js"))


class LivePaneTests(unittest.TestCase):
    def test_the_pane_is_headed_right_now_with_pause_and_keep(self):
        text = read(COMP / "live.js")
        self.assertIn('"Right now"', text)
        self.assertIn('"Pause"', text)
        self.assertIn('"keep loaded"', text)
        self.assertIn('"Model unloads in"', text)

    def test_the_pane_has_a_memory_bar_and_two_column_readings(self):
        text = read(COMP / "live.js")
        self.assertIn('"progress"', text)
        self.assertIn('"readings"', text)

    def test_the_monitor_gets_the_same_samples_from_the_pane(self):
        self.assertIn("export function history", read(COMP / "live.js"))
        self.assertIn("series: live.history()", read(WEB / "shell" / "main.js"))

    def test_a_gap_draws_no_line_through_missing_samples(self):
        dom = read(WEB / "ui" / "dom.js")
        self.assertIn("export function wavePath", dom)
        self.assertIn("if (v === null) return;", dom)
        self.assertIn('"M" : "L"', dom)


class MonitorTests(unittest.TestCase):
    def test_monitor_has_the_mockup_cards(self):
        text = read(COMP / "monitor.js")
        for title in ("Live", "Speed", "Context window", "Where the time went", "Health checks",
                      "Where the model runs", "Settings used", "This computer", "Recent requests",
                      "Show everything about this request"):
            self.assertIn(title, text, title)

    def test_monitor_picks_a_request_by_its_id(self):
        text = read(COMP / "monitor.js")
        self.assertIn('"data-req"', text)
        self.assertIn("picked", text)

    def test_monitor_says_why_a_reading_is_missing(self):
        text = read(COMP / "monitor.js")
        self.assertIn("readingText", text)
        self.assertIn("Not reported", read(WEB / "ui" / "dom.js"))


class AgentsModelsLogTests(unittest.TestCase):
    def test_agents_shows_where_a_request_goes(self):
        text = read(COMP / "agents.js")
        self.assertIn("Where a request goes", text)
        self.assertIn("Show me how to connect", text)

    def test_models_shows_fit_and_a_switch_panel(self):
        text = read(COMP / "models.js")
        self.assertIn("Switch model", text)
        self.assertIn("map(modelCard)", text)  # the card moved to dom.js so the switch panel can share it
        self.assertIn("fit_text", read(COMP.parent / "ui" / "dom.js"))

    def test_log_lists_the_events_from_the_view(self):
        text = read(COMP / "log.js")
        self.assertIn("screens.log.events", text)
        self.assertNotIn("Homeport started", text)


class CssRuleTests(unittest.TestCase):
    def test_lane_c_styles_hold_no_colour_values(self):
        for name in LANE_C_CSS:
            self.assertEqual(HEX.findall(read(STYLES / name)), [], name)

    def test_lane_c_components_write_no_inline_style(self):
        for name in ("menu.js", "live.js", "monitor.js", "agents.js", "models.js", "log.js"):
            text = read(COMP / name)
            self.assertNotIn(".style", text, name)
            self.assertNotIn("innerHTML", text, name)


if __name__ == "__main__":
    unittest.main()
