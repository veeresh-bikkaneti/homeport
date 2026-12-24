"""Single keys and mouse clicks from a real terminal, as short event strings. Standard library only.

Events: up, down, enter, esc, backspace, char:X, click:ROW, wheel:-1, wheel:+1, cpr:ROW.
Codes come from xterm's ctlseqs (modes 1000 and 1006, CSI 6 n, wheel buttons) and from Microsoft's
SetConsoleMode and "Console Virtual Terminal Sequences" pages.
"""
import os
import select
import shutil
import sys
import time

MOUSE_ON = "\x1b[?1000h\x1b[?1006h"
MOUSE_OFF = "\x1b[?1006l\x1b[?1000l"
ESC_WAIT = 0.05  # a lone Esc has nothing right behind it; an arrow key does


def next_event(getch, ready, windows=False):
    """Read one key or click. None means "something we don't use"."""
    ch = getch()
    if windows and ch in ("\x00", "\xe0"):
        return {"H": "up", "P": "down"}.get(getch())
    if ch in ("\r", "\n"):
        return "enter"
    if ch == "\x03":
        raise KeyboardInterrupt
    if ch in ("\x04", "\x1a"):
        raise EOFError
    if ch in ("\x08", "\x7f"):
        return "backspace"
    if ch == "\x1b":
        return _sequence(getch, ready)
    return "char:" + ch if ch.isprintable() else None


def _sequence(getch, ready):
    if not ready() or getch() not in ("[", "O"):
        return "esc"
    body = ""
    while ready():
        ch = getch()
        if "@" <= ch <= "~":
            return _final(body, ch)
        body += ch
    return None


def _final(body, final):
    if body.startswith("<"):
        return _mouse(body[1:].split(";"), final)
    if final == "R":
        row = body.split(";")[0]
        return f"cpr:{row}" if row.isdigit() else None
    return {"A": "up", "B": "down"}.get(final)


def _mouse(parts, final):
    if final != "M" or len(parts) != 3:  # "m" is the button coming back up
        return None
    button, _column, row = parts
    if button == "0":
        return f"click:{row}"
    return {"64": "wheel:-1", "65": "wheel:+1"}.get(button)


class WindowsConsole:
    windows = True

    def __init__(self):
        import ctypes
        import msvcrt
        from ctypes import wintypes

        self.msvcrt, self.ctypes, self.dword = msvcrt, ctypes, wintypes.DWORD
        self.k32 = ctypes.WinDLL("kernel32")
        self.k32.GetStdHandle.restype = wintypes.HANDLE
        self.k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        self.k32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.saved = []

    def _mode(self, handle):
        mode = self.dword()
        if not self.k32.GetConsoleMode(handle, self.ctypes.byref(mode)):
            raise OSError("not a console")
        return mode.value

    def start(self):
        """Switch the console over. True when mouse reports can reach us too."""
        handle_in, handle_out = self.k32.GetStdHandle(-10), self.k32.GetStdHandle(-11)
        mode_in, mode_out = self._mode(handle_in), self._mode(handle_out)
        if not self.k32.SetConsoleMode(handle_out, mode_out | 0x0001 | 0x0004):  # processed, VT output
            raise OSError("no virtual terminal output")
        # 0x0080 (extended flags) has to be set for the quick-edit bit (0x0040) to count, both ways
        self.saved = [(handle_out, mode_out), (handle_in, mode_in | 0x0080)]
        wanted = (mode_in | 0x0200 | 0x0080) & ~0x0040  # VT input on, quick edit off
        return bool(self.k32.SetConsoleMode(handle_in, wanted))

    def stop(self):
        for handle, mode in reversed(self.saved):
            self.k32.SetConsoleMode(handle, mode)

    def getch(self):
        while not self.msvcrt.kbhit():  # sleeping in Python lets Ctrl+C through
            time.sleep(0.02)
        return self.msvcrt.getwch()

    def ready(self, wait=ESC_WAIT):
        end = time.monotonic() + wait
        while not self.msvcrt.kbhit():
            if time.monotonic() >= end:
                return False
            time.sleep(0.005)
        return True


class PosixConsole:
    windows = False

    def __init__(self, fd):
        self.fd = fd
        self.saved = None

    def start(self):
        import termios
        import tty

        self.saved = termios.tcgetattr(self.fd)
        # one key at a time, Ctrl+C still interrupts, and TCSADRAIN keeps keys typed ahead
        tty.setcbreak(self.fd, termios.TCSADRAIN)
        return True

    def stop(self):
        import termios

        termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)

    def getch(self):
        data = os.read(self.fd, 1)
        while data:
            try:
                return data.decode()
            except UnicodeDecodeError:
                if len(data) >= 4:
                    return "?"
                data += os.read(self.fd, 1)
        raise EOFError

    def ready(self, wait=ESC_WAIT):
        return bool(select.select([self.fd], [], [], wait)[0])


class Session:
    """Raw keys for as long as the `with` block lasts. Leaving it restores the terminal, Ctrl+C included."""

    def __init__(self, console, screen):
        self.console, self.screen = console, screen
        self.mouse, self._held = False, []

    def __enter__(self):
        self.mouse = self.console.start()
        try:
            if self.mouse:
                self.write(MOUSE_ON)
        except BaseException:  # Ctrl+C here would skip the `with` exit
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        try:
            if self.mouse:
                self.write(MOUSE_OFF)
        finally:
            self.console.stop()
        return False

    def write(self, text):
        self.screen.write(text)
        self.screen.flush()

    def _next(self):
        return next_event(self.console.getch, self.console.ready, self.console.windows)

    def read(self):
        while True:
            if self._held:
                return self._held.pop(0)
            event = self._next()
            if event and not event.startswith("cpr:"):
                return event

    def cursor_row(self):
        """The cursor's screen row, or None. Keys typed while we wait are kept for read()."""
        self.write("\x1b[6n")
        while self.console.ready(0.5):
            event = self._next()
            if event and event.startswith("cpr:"):
                return int(event[4:])
            if event:
                self._held.append(event)
        return None

    def size(self):
        size = shutil.get_terminal_size()
        return size.columns, size.lines


def _console(stdin):
    return WindowsConsole() if sys.platform == "win32" else PosixConsole(stdin.fileno())


def available(stdin=None, stdout=None, env=None):
    """"mouse" or "keys" when this terminal can do them, None when the typed prompt is the way."""
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    env = os.environ if env is None else env
    try:
        if env.get("TERM") == "dumb" or not (stdin.isatty() and stdout.isatty()):
            return None
        console = _console(stdin)
        mouse = console.start()
        console.stop()
    except Exception:  # noqa: BLE001 - any trouble here just means the typed prompt
        return None
    return "mouse" if mouse else "keys"


def session():
    # redraws skip the run log's tee: the menu is already in the log from its first printing
    return Session(_console(sys.stdin), getattr(sys.stdout, "_stream", sys.stdout))


def classic_console():
    """True in a classic console window (conhost). Windows Terminal and VS Code report a pseudo console."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
        kernel32.GetConsoleWindow.restype = ctypes.c_void_p
        user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        name = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(kernel32.GetConsoleWindow(), name, 64)
        return name.value == "ConsoleWindowClass"
    except Exception:
        return False
