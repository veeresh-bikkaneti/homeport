"""One test per gap closed after the redesign carry-over. The browser behaviour is in tests/browser."""
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class ContrastAndFocus(unittest.TestCase):
    def test_home_chat_reset_does_not_override_the_teal_button_text(self):
        css = read("styles/home-chat.css")
        self.assertIn(":where(.home-chat) button", css)
        self.assertNotIn("\n.home-chat button, .home-chat input {", css)

    def test_command_box_draws_a_focus_ring(self):
        self.assertRegex(read("styles/command-bar.css"), r"\.cmd:focus-within \{[^}]*outline: 3px solid var\(--focus\)")


class SpeedLine(unittest.TestCase):
    def test_speed_is_sampled_once_per_finished_request_and_is_zero_between(self):
        js = read("components/live.js")
        self.assertIn("function speedSample(view)", js)
        self.assertIn("return fresh ? numberOf(rows[0] && rows[0].speed) : 0;", js)


class IslandRest(unittest.TestCase):
    def test_island_stops_drawing_while_the_page_is_hidden(self):
        js = read("scene/island-view.js")
        self.assertIn("let e = vu() || d() || document.hidden;", js)
        self.assertIn('document.addEventListener("visibilitychange", h)', js)


class MonitorPanels(unittest.TestCase):
    def test_monitor_has_its_own_pause_that_the_shell_wires_to_the_live_pane(self):
        self.assertIn('setAttribute("data-pause", "")', read("components/monitor.js"))
        self.assertIn("live.togglePause()", read("shell/main.js"))
        self.assertIn("export function togglePause()", read("components/live.js"))

    def test_the_spill_is_named(self):
        self.assertIn('"Spilled to processor"', read("components/monitor.js"))


class SwitchPanel(unittest.TestCase):
    def test_switch_model_opens_a_panel_over_the_current_screen(self):
        self.assertIn('data-slot="switch-panel"', read("index.html"))
        self.assertIn('setAttribute("data-switch-open", "")', read("components/status.js"))
        panel = read("components/switch-panel.js")
        self.assertIn("What the next model gets", panel)
        self.assertIn("map(modelCard)", panel)
        self.assertIn("switchPanel.toggle()", read("shell/main.js"))


class StartAtLogin(unittest.TestCase):
    def test_start_at_login_sits_at_the_bottom_of_the_menu(self):
        index = read("index.html")
        nav = index[index.index("<nav"):index.index("</nav>")]
        self.assertIn('data-slot="login"', nav)
        self.assertNotIn("login-toggle", read("components/command-bar.js"))
        self.assertIn('setAttribute("id", "login-toggle")', read("components/login.js"))


class MonitorPickAndReset(unittest.TestCase):
    def test_each_request_is_picked_by_a_button_named_with_its_time(self):
        js = read("components/monitor.js")
        self.assertIn('String(item.at || "").slice(0, 5)', js)
        self.assertNotIn("new Date(", js)  # the server sends a clock time, which Date cannot parse
        self.assertIn('pick.setAttribute("data-req", item.id)', js)

    def test_hard_reset_button_is_red_on_the_card_not_on_teal(self):
        self.assertIn(".chat-danger-ghost { background: var(--card);", read("styles/home-chat.css"))


class TimelineFocus(unittest.TestCase):
    def test_a_focused_timeline_bar_shows_a_ring(self):
        self.assertIn(".timeline .bar:focus-visible{outline:3px solid var(--focus);stroke:var(--focus);stroke-width:3}",
                      read("styles/timeline.css"))


class NarrowScreens(unittest.TestCase):
    def test_menu_is_one_row_on_a_phone_and_columns_tighten_on_a_small_laptop(self):
        css = read("styles/shell.css")
        self.assertIn(".menu{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))", css)
        self.assertIn("grid-template-columns:168px minmax(0,1fr) 250px", css)

    def test_no_empty_gap_and_no_jammed_readings(self):
        self.assertIn(".notice:empty{display:none}", read("styles/shell.css"))
        self.assertIn(".reading-label,.reading-value{display:block}", read("styles/live.css"))


if __name__ == "__main__":
    unittest.main()
