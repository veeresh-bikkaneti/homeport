import io
import unittest
from unittest import mock

from agl.platform import keys


def events(text, windows=False):
    chars = list(text)
    out = []
    while chars:
        event = keys.next_event(lambda: chars.pop(0), lambda: bool(chars), windows)
        if event:
            out.append(event)
    return out


class Decode(unittest.TestCase):
    def test_windows_prefixed_arrows(self):
        self.assertEqual(events("\xe0H\x00P\r", windows=True), ["up", "down", "enter"])

    def test_ansi_arrows_esc_and_text(self):
        self.assertEqual(events("\x1b[A\x1bOB\nj\x7f"), ["up", "down", "enter", "char:j", "backspace"])
        self.assertEqual(events("\x1b"), ["esc"])
        self.assertEqual(events("\xe0"), ["char:\xe0"])

    def test_sgr_mouse_press_release_and_wheel(self):
        self.assertEqual(events("\x1b[<0;10;7M\x1b[<0;10;7m"), ["click:7"])
        self.assertEqual(events("\x1b[<64;1;1M\x1b[<65;1;1M\x1b[<2;1;1M"), ["wheel:-1", "wheel:+1"])
        self.assertEqual(events("\x1b[12;5R"), ["cpr:12"])

    def test_ctrl_c_and_end_of_input(self):
        with self.assertRaises(KeyboardInterrupt):
            events("\x03")
        with self.assertRaises(EOFError):
            events("\x04")


class FakeConsole:
    windows = False

    def __init__(self, text="", mouse=True):
        self.chars, self.mouse, self.log = list(text), mouse, []

    def start(self):
        self.log.append("start")
        return self.mouse

    def stop(self):
        self.log.append("stop")

    def getch(self):
        return self.chars.pop(0)

    def ready(self, wait=0.0):
        return bool(self.chars)


class Cleanup(unittest.TestCase):
    def run_session(self, console, body):
        screen = io.StringIO()
        try:
            with keys.Session(console, screen) as session:
                body(session)
        except KeyboardInterrupt:
            pass
        return screen.getvalue()

    def test_mouse_and_console_are_restored_after_pick_esc_and_ctrl_c(self):
        for text in ("\r", "\x1b", "\x03"):
            console = FakeConsole(text)
            screen = self.run_session(console, lambda s: s.read())
            self.assertTrue(screen.endswith(keys.MOUSE_OFF), repr(text))
            self.assertEqual(console.log, ["start", "stop"])

    def test_interrupt_while_turning_the_mouse_on_still_restores(self):
        class Interrupted(io.StringIO):
            def write(self, text):
                if text == keys.MOUSE_ON:
                    raise KeyboardInterrupt
                return super().write(text)

        console, screen = FakeConsole(), Interrupted()
        with self.assertRaises(KeyboardInterrupt):
            keys.Session(console, screen).__enter__()
        self.assertEqual((console.log, screen.getvalue()), (["start", "stop"], keys.MOUSE_OFF))

    def test_posix_start_keeps_typed_ahead_keys(self):
        termios, tty = mock.Mock(), mock.Mock()
        with mock.patch.dict("sys.modules", {"termios": termios, "tty": tty}):
            keys.PosixConsole(5).start()
        tty.setcbreak.assert_called_once_with(5, termios.TCSADRAIN)  # the default would flush them

    def test_no_mouse_writes_no_mouse_codes(self):
        self.assertEqual(self.run_session(FakeConsole("\r", mouse=False), lambda s: s.read()), "")

    def test_cursor_row_keeps_keys_typed_while_asking(self):
        got = []
        self.run_session(FakeConsole("j\x1b[9;1R"), lambda s: got.extend([s.cursor_row(), s.read()]))
        self.assertEqual(got, [9, "char:j"])

    def test_not_a_terminal_means_the_plain_path(self):
        self.assertIsNone(keys.available(io.StringIO(), io.StringIO(), {}))


if __name__ == "__main__":
    unittest.main()
