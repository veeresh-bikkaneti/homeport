import builtins
import contextlib
import unittest
from unittest import mock

from agl.ui import menu_cursor, model_menu
from agl.ui.menu_cursor import Cursor


def run(events, numbers=(1, 2, 3), start=0):
    cur = Cursor(list(numbers), start)
    for event in events:
        answer = cur.feed(event)
        if answer is not None:
            return answer
    return cur


class CursorStates(unittest.TestCase):
    def test_enter_and_esc_without_a_move_keep(self):
        self.assertEqual(run(["enter"]), "")
        self.assertEqual(run(["down", "esc"]), "")

    def test_moves_wrap_at_both_ends_then_enter_picks(self):
        self.assertEqual(run(["up", "enter"]), "3")
        self.assertEqual(run(["down", "down", "down", "enter"]), "1")
        self.assertEqual(run(["char:j", "char:j", "char:k", "enter"]), "2")
        self.assertEqual(run(["wheel:+1", "enter"]), "2")
        self.assertEqual(run(["wheel:-1", "enter"]), "3")

    def test_second_click_on_the_same_row_picks(self):
        self.assertEqual(run(["click:1", "click:1"]), "2")
        self.assertEqual(run(["click:1", "click:2", "click:2"]), "3")
        self.assertIsInstance(run(["click:1", "down", "click:1"]), Cursor)
        self.assertIsInstance(run(["click:None", "click:None"]), Cursor)

    def test_other_keys_start_a_typed_answer(self):
        self.assertEqual(run(["char:m", "enter"]), "m")
        self.assertEqual(run(["char:q", "char:k", "backspace", "char:w", "enter"]), "qw")
        self.assertEqual(run(["char:1", "backspace", "enter"]), "")


class FakeKeys:
    def __init__(self, events, mode="mouse", height=80, cursor=None):
        self.events, self.mode, self.height, self.cursor, self.out = list(events), mode, height, cursor, []

    def available(self):
        return self.mode

    @contextlib.contextmanager
    def session(self):
        yield self

    def read(self):
        return self.events.pop(0)

    def write(self, text):
        self.out.append(text)

    def size(self):
        return 120, self.height

    def cursor_row(self):
        return self.cursor


def menu():
    return [{"tag": "a:1b", "installed": True}, {"tag": "b:2b", "installed": True},
            {"tag": "c:3b", "installed": False, "hidden": True}]


class ChooseWithKeys(unittest.TestCase):
    def pick(self, keys, **kw):
        ended = {}
        got = model_menu.choose(menu(), "a:1b", out=lambda _line: None, keys=keys, result=ended, **kw)
        return got, ended["how"]

    def test_arrow_and_enter_picks_the_row(self):
        keys = FakeKeys(["down", "enter"])
        self.assertEqual(self.pick(keys), ("b:2b", "pick"))
        self.assertIn("click or tap a row twice", "".join(keys.out))
        self.assertIn("\x1b[7m", "".join(keys.out))

    def test_esc_keeps_the_current_model(self):
        self.assertEqual(self.pick(FakeKeys(["down", "esc"])), ("a:1b", "enter"))

    def test_no_mouse_footer_does_not_promise_clicks(self):
        keys = FakeKeys(["enter"], mode="keys")
        self.pick(keys)
        self.assertNotIn("tap", "".join(keys.out))
        self.assertIn("j/k and Enter", "".join(keys.out))

    def test_click_row_comes_from_the_drawn_lines(self):
        lines, at = [], []
        lines = model_menu.render(menu(), "a:1b", live="mouse", rows_at=at)
        prompt_row = len(lines) + 1
        screen_row = prompt_row - (len(lines) - at[1][0])
        keys = FakeKeys([f"click:{screen_row}"] * 2, cursor=prompt_row)
        self.assertEqual(self.pick(keys)[0], "b:2b")

    def test_more_list_gets_the_same_keys(self):
        keys = FakeKeys(["char:m", "enter", "down", "enter"])
        self.assertEqual(self.pick(keys)[0], "c:3b")

    def test_swapped_input_or_no_terminal_keeps_the_plain_path(self):
        for keys, patched in ((FakeKeys([]), True), (FakeKeys([], mode=None), False)):
            typed = mock.Mock(return_value="2")
            with mock.patch.object(builtins, "input", typed) if patched else contextlib.nullcontext():
                got = model_menu.choose(menu(), "a:1b", input_fn=None if patched else typed,
                                        out=lambda _line: None, keys=keys)
            self.assertEqual((got, keys.out), ("b:2b", []))
        self.assertFalse(menu_cursor.wants_keys(None, None))
