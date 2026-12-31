"""Home Chat page, the Fridge design: the code is read as text (no browser in unit tests), so each test names
the exact thing it guards. The real behaviour was also driven in a headless browser; see the PR."""
import re
import unittest
from pathlib import Path

from agl.core import home_chat as core

WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"


def _js():
    return (WEB / "components" / "home-chat.js").read_text(encoding="utf-8")


def _css():
    return (WEB / "styles" / "home-chat.css").read_text(encoding="utf-8")


def _const(name):
    found = re.search(rf"^const {name} = (\d+);", _js(), re.MULTILINE)
    assert found, f"{name} is not declared in home-chat.js"
    return int(found.group(1))


class TestBudgetBarMatchesTheServer(unittest.TestCase):
    def test_the_page_constants_equal_the_core_limits(self):
        self.assertEqual(_const("MAX_FACTS"), core.MAX_FACTS)
        self.assertEqual(_const("FACTS_BUDGET"), core.MAX_FACTS_CHARS)

    def test_the_per_fact_overhead_the_bar_assumes_is_the_one_core_uses(self):
        # Facts of 97 characters cost 100 each, so exactly 20 fit in 2,000; at 98 they cost 101 and only 19 fit.
        # An overhead of 2 would give 20 for both, and an overhead of 4 would give 19 for both.
        def sent(length):
            facts = ["a" * length] * 25
            system = core.build_chat_request({}, [], "hi", facts=facts)["messages"][0]["content"]
            return sum(1 for line in system.splitlines() if line.startswith("- "))
        self.assertEqual(_const("FACT_OVERHEAD"), 3)
        self.assertEqual(sent(97), 20)
        self.assertEqual(sent(98), 19)


class TestFridgeUi(unittest.TestCase):
    def test_the_stop_button_starts_off_and_send_is_off_while_a_reply_is_on_its_way(self):
        js = _js()
        self.assertIn("stopBtn.disabled = true;", js)
        self.assertIn("refs.send.disabled = on;", js)
        self.assertIn("refs.stop.disabled = !on;", js)
        self.assertIn("if (busy) return;", js)

    def test_the_reset_question_starts_hidden_and_keep_it_closes_it(self):
        js = _js()
        self.assertIn("confirmBox.hidden = true;", js)
        self.assertIn('keepBtn.addEventListener("click", () => { confirmBox.hidden = true; resetBtn.focus(); });', js)
        self.assertIn(".home-chat [hidden] { display: none !important; }", _css())  # a flex box must still hide

    def test_picking_a_persona_ignores_a_reply_still_on_its_way(self):
        js = _js()
        select = js.split("function select(id) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("controller = null;", select)
        self.assertIn("setBusy(false);", select)
        self.assertIn("if (controller === mine) { controller = null; setBusy(false); }", js)

    def test_a_saved_chat_is_shown_when_a_persona_is_picked_and_only_for_the_one_still_picked(self):
        js = _js()
        detail = js.split("async function loadDetail() {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("if (mine !== current) return;", detail)
        self.assertIn("for (const row of data.history || []) addLine(", detail)

    def test_cards_and_notes_are_drawn_as_text(self):
        js = _js()
        self.assertIn('el("span", "chat-card-sub", p.system_prompt || "No instructions yet.")', js)
        self.assertIn('el("span", "chat-fact", String(text))', js)
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval(", "new Function"):
            self.assertNotIn(bad, js)

    def test_enter_sends_a_message_and_saves_a_fact(self):
        js = _js()
        self.assertIn("onEnter(msg, send);", js)
        self.assertIn("onEnter(fact, rememberFact);", js)

    def test_every_control_has_a_name_a_screen_reader_can_read(self):
        js = _js()
        for label in ('"Message"', '"New note"', "New persona name",
                      "Instructions for this persona", "Preferred model (optional)"):
            self.assertIn(label, js)
        self.assertIn('log.setAttribute("role", "log");', js)
        self.assertIn('confirmBox.setAttribute("role", "alert");', js)
        self.assertIn('card.setAttribute("aria-pressed"', js)


def _body(name, js=None):
    """The text of one top-level function in the page code, from its opening line to the closing brace."""
    js = js or _js()
    match = re.search(rf"^(?:async )?function {name}\(.*?\) \{{\n(.*?)\n\}}\n", js, re.DOTALL | re.MULTILINE)
    assert match, f"function {name} not found in home-chat.js"
    return match.group(1)


class TestOneOwnerOfTheCurrentPersona(unittest.TestCase):
    def test_current_is_assigned_in_exactly_one_place_and_it_is_select(self):
        js = _js()
        self.assertEqual(re.findall(r"^\s+current = ", js, re.MULTILINE), ["  current = "])
        select = _body("select")
        for line in ("  current = id;", "  controller = null;", "  setBusy(false);", "  refs.confirm.hidden = true;",
                     '  refs.log.textContent = "";', '  refs.notes.textContent = "";'):
            self.assertIn(line, select)

    def test_select_aborts_nothing_and_only_send_owns_an_abort_controller(self):
        js = _js()
        self.assertNotIn(".abort(", _body("select"))
        self.assertEqual(js.count("new AbortController()"), 1)
        self.assertIn("new AbortController()", _body("send"))
        self.assertIn("mine.signal", _body("send"))
        for name in ("rememberFact", "forgetFact", "loadDetail", "hardReset"):  # none of these share the stop switch
            self.assertNotIn("signal", _body(name), name)
            self.assertNotIn("controller", _body(name), name)
        self.assertIn("async function call(method, path, data, signal) {", js)

    def test_create_selects_the_new_persona_after_refresh_so_refresh_cannot_undo_it(self):
        create = _body("create")
        self.assertLess(create.index("await refresh();"), create.index("select(data.persona.id);"))

    def test_refresh_and_reset_go_through_select_and_a_late_reply_is_dropped(self):
        self.assertIn("select(people.length ? people[0].id : null);", _body("refresh"))
        reset = _body("hardReset")
        self.assertIn("select(who);", reset)
        self.assertLess(reset.index("if (who !== current) return;"), reset.index("select(who);"))
        self.assertIn("const ours = () => who === current && controller === mine;", _body("send"))
        self.assertIn("if (!ours()) { mine.abort(); return; }", _body("send"))

    def test_a_disowned_send_that_fails_leaves_no_note_on_the_new_persona(self):
        self.assertIn("else if (controller === mine) note(err && err.message", _body("send"))

    def test_clicking_the_card_that_is_already_picked_changes_nothing(self):
        self.assertIn("if (p.id !== current) select(p.id);", _body("renderCards"))

    def test_nothing_draws_after_an_await_without_checking_who_is_still_picked(self):
        for name in ("rememberFact", "forgetFact"):
            self.assertIn("if (who !== current)", _body(name), name)
        self.assertIn("if (mine !== current) return;", _body("loadDetail"))
        self.assertIn("who !== current", _body("hardReset"))


class TestKeyboardAndText(unittest.TestCase):
    def test_the_keyboard_stays_on_the_same_control_after_the_cards_and_the_notes_are_rebuilt(self):
        cards = _body("renderCards")
        self.assertIn('document.activeElement.getAttribute("data-key")', cards)
        self.assertIn("again.focus();", cards)
        self.assertIn('add.setAttribute("data-key", "");', cards)
        facts = _body("renderFacts")
        self.assertIn("document.activeElement", facts)
        self.assertIn("refs.fact).focus();", facts)

    def test_the_reset_question_hands_the_keyboard_to_keep_it_and_gets_it_back_on_close(self):
        self.assertIn("refs.keep.focus();", _body("askReset"))
        self.assertIn("refs.reset.focus();", _body("hardReset"))
        self.assertIn("confirmBox.hidden = true; resetBtn.focus(); });", _js())

    def test_enter_that_only_confirms_an_ime_candidate_does_not_send(self):
        self.assertIn('ev.key === "Enter" && !ev.isComposing', _body("onEnter"))

    def test_the_card_initial_is_the_first_character_not_the_first_utf16_unit(self):
        cards = _body("renderCards")
        self.assertIn("Array.from(String(p.name", cards)
        self.assertNotIn("charAt(0)", cards)


class TestOffVersusUnreachable(unittest.TestCase):
    def test_call_attaches_the_http_status_so_callers_can_tell_off_from_broken(self):
        self.assertIn("err.status = res.status;", _body("call"))

    def test_only_a_404_disables_the_panel_a_passing_error_keeps_it_usable(self):
        refresh = _body("refresh")
        self.assertIn("err.status === 404", refresh)
        self.assertIn("showChatOff();", refresh)
        self.assertLess(refresh.index("err.status === 404"), refresh.index("showChatOff();"))
        self.assertIn("try again in a moment", refresh)  # a passing failure stays a note, not a lockout

    def test_showChatOff_has_exactly_one_caller_the_404_branch(self):
        self.assertEqual(_js().count("showChatOff();"), 1)


class TestFridgeCss(unittest.TestCase):
    def test_colors_come_from_the_tokens_never_from_hex_values(self):
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", _css()), [])

    def test_the_layout_stacks_on_a_narrow_screen_and_buttons_are_big_enough_to_tap(self):
        css = _css()
        self.assertIn("@media (max-width: 760px)", css)
        self.assertIn("min-height: 44px", css)

    def test_every_class_the_page_builds_has_a_rule(self):
        classes = set(re.findall(r'el\("[a-z0-9]+", "([^"]+)"', _js()))
        names = {name for cls in classes for name in cls.split() if name.startswith("chat-")}
        missing = sorted(n for n in names if f".{n}" not in _css() and n not in ("chat-name", "chat-sys", "chat-model", "chat-msg", "chat-fact-input"))
        self.assertEqual(missing, [])


class TestChatTabs(unittest.TestCase):
    def test_each_open_chat_has_a_tab_and_an_archive_button_named_for_its_title(self):
        tabs = _body("renderTabs")
        self.assertIn('"Archive: " + chat.title', tabs)
        self.assertIn('aria-pressed', tabs)
        self.assertIn('"Archived (" + ', _js())
        self.assertIn('"Bring back: " + chat.title', _js())

    def test_new_chat_is_drawn_before_the_tabs_and_is_the_only_one(self):
        mount = _js().split("export function mount(root) {", 1)[1]
        self.assertEqual(mount.count('"New chat"'), 1)
        self.assertLess(mount.index('"New chat"'), mount.index("const tabs"))

    def test_send_passes_the_chat_it_was_typed_into_and_adopts_the_one_the_server_used(self):
        send = _body("send")
        self.assertIn("body.chat_id = chatId", send)
        self.assertIn("chatId = data.chat_id", send)

    def test_switching_and_archiving_are_refused_while_a_reply_or_a_new_chat_is_on_its_way(self):
        for name in ("openChat", "setArchived"):
            self.assertIn("if (!current || busy) return;", _body(name), name)
            self.assertIn("if (starting) return;", _body(name), name)

    def test_a_chat_that_is_read_or_changed_is_checked_against_the_persona_still_picked(self):
        for name in ("openChat", "setArchived"):
            self.assertIn("if (who !== current) return;", _body(name), name)
        self.assertIn("if (starting !== mine) return;", _body("startNewChat"))  # select() clears `starting`

    def test_the_empty_chat_says_what_to_type_and_a_sent_line_removes_it(self):
        self.assertIn("What are you working on?", _js())
        self.assertIn('refs.log.querySelector(".chat-empty")', _js())


class TestFridgeDrawer(unittest.TestCase):
    def test_the_fridge_starts_closed_and_its_button_names_the_count(self):
        mount = _js().split("export function mount(root) {", 1)[1]
        self.assertIn("fridge.hidden = true;", mount)
        self.assertIn('"What I know about you (" + ', _js())
        self.assertIn('"Close the fridge"', _js())
        self.assertIn("aria-expanded", _js())

    def test_each_note_has_a_take_down_button_named_for_it_and_a_new_note_field_that_adds_on_enter(self):
        js = _js()
        self.assertIn('"Take down: " + String(text)', js)
        self.assertIn('fact.setAttribute("aria-label", "New note");', js)
        self.assertIn("onEnter(fact, rememberFact);", js)
        self.assertNotIn('"Forget this note"', js)

    def test_the_budget_is_a_progress_element_and_no_script_sets_a_style(self):
        js = _js()
        self.assertNotIn(".style", js)
        self.assertIn('el("progress", "chat-meter")', js)

    def test_the_drawer_has_a_rule_for_its_open_state_in_the_grid(self):
        self.assertIn("drawer-open", _js())
        self.assertIn(".chat-grid.drawer-open", _css())


class TestPersonaButtonAndReset(unittest.TestCase):
    def test_a_persona_button_is_named_by_the_persona_alone(self):
        self.assertIn('card.setAttribute("aria-label", p.name);', _body("renderCards"))

    def test_the_model_line_names_the_new_model_and_what_it_received(self):
        js = _js()
        self.assertIn("Now using ", js)
        self.assertIn("It has this chat (", js)
        update = js.split("export function update(view) {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("switched_model", update)
        self.assertIn('.value', update)

    def test_hard_reset_still_confirms_and_names_the_history_and_the_notes(self):
        self.assertIn("chat history and fridge notes", _body("askReset"))


if __name__ == "__main__":
    unittest.main()
