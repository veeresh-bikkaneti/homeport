"""Move a highlight over a numbered menu and pick a row. Standard library only.

A pick comes back as the text a person would have typed, so the menu's answer loop needs no second path.
The keyboard and mouse arrive through a port (agl.platform.keys), so tests just feed event lists.
"""
import builtins
import math

_REAL_INPUT = builtins.input
MOVES = {"up": -1, "char:k": -1, "wheel:-1": -1, "down": 1, "char:j": 1, "wheel:+1": 1}


class Cursor:
    """idle -> highlight moves -> pick or keep; any other printable key starts a typed answer."""

    def __init__(self, numbers, start=0):
        self.numbers, self.at, self.typed = numbers, start, ""
        self.moved, self.clicked = False, None

    def feed(self, event):
        """Take one event. Returns the answer, or None to keep going."""
        if event == "enter":
            return self.typed or (str(self.numbers[self.at]) if self.moved else "")
        if event == "esc":
            return ""
        if event.startswith("click:"):
            return self._click(event[6:])
        if event == "backspace":
            self.typed = self.typed[:-1]
        elif event in MOVES and not self.typed:
            self._move(MOVES[event])
        elif event.startswith("char:"):
            self.typed += event[5:]
        return None

    def _move(self, step):
        if self.numbers:
            self.at = (self.at + step) % len(self.numbers)
            self.moved, self.clicked = True, None

    def _click(self, where):
        if where == "None" or self.typed:
            return None
        row = int(where)
        if row == self.clicked:
            return str(self.numbers[row])
        self.at = self.clicked = row
        self.moved = True
        return None


def wants_keys(keys, input_fn):
    """"mouse" or "keys" when this run should read single keys. A swapped input() keeps the typed prompt."""
    if keys is None or input_fn is not None or builtins.input is not _REAL_INPUT:
        return None
    return keys.available()


def _heights(lines, width):
    return [max(1, math.ceil(len(line) / width)) for line in lines]


def _draw(term, lines, rows, cur):
    width, height = term.size()
    total = sum(_heights(lines, width))
    at_line = rows[cur.at][0] if rows else None
    typed = cur.typed[-(width - 5):]
    if total >= height:  # the top has scrolled away, so name the highlighted row on the prompt line instead
        label = lines[at_line].strip() if cur.moved and not typed else typed
        term.write(f"\r\x1b[2K  > {label[:width - 5]}")
        return
    body = [f"\x1b[7m{line}\x1b[0m" if i == at_line and not typed else line for i, line in enumerate(lines)]
    up = f"\x1b[{total}A" if total else ""
    term.write("\r" + up + "\x1b[J" + "".join(line + "\n" for line in body) + "  > " + typed)


def _event(term, lines, rows):
    """The next event, with a click's screen row turned into a row of this menu."""
    event = term.read()
    if not event.startswith("click:"):
        return event
    prompt_row = term.cursor_row()
    if prompt_row is None:
        return "click:None"
    heights = _heights(lines, term.size()[0])
    for index, (line, _number) in enumerate(rows):
        top = prompt_row - sum(heights[line:])
        if top <= int(event[6:]) < top + heights[line]:
            return f"click:{index}"
    return "click:None"


class KeyInput:
    """Stands in for input(): sub-prompts stay typed, numbered menus get the highlight."""

    def __init__(self, keys, mode):
        self.keys, self.mode = keys, mode

    def __call__(self, prompt=""):
        return input(prompt)

    def menu(self, lines, rows, start, out):
        """Print `lines`, highlight one of `rows` [(line index, number)] and return the answer."""
        for line in lines:
            out(line)
        cur = Cursor([number for _line, number in rows], start)
        answer = None
        with self.keys.session() as term:
            while answer is None:
                _draw(term, lines, rows, cur)
                answer = cur.feed(_event(term, lines, rows))
            term.write("\r\x1b[2K")
        out(f"  > {answer}")
        return answer
