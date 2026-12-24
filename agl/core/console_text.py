"""Stand-ins for symbols a classic Windows console cannot draw (Consolas has no font fallback there)."""
import re

_STAND_INS = {"\u2705": "[ok]", "\u274c": "[x]", "\u26a0": "[!]", "\u25b6": ">", "\u2728": "*", "\u25c6": "*",
              "\u2713": "+", "\U0001f449": "->", "\ufe0f": ""}
_TABLE = str.maketrans(_STAND_INS)
_EMOJI = re.compile("[\U0001f000-\U0001faff]\ufe0f? ?")


def plain_symbols(text):
    """`text` with stand-ins for the missing symbols; other emoji, and the space after each, are dropped."""
    return _EMOJI.sub("", text.replace("\U0001f449", "->")).translate(_TABLE)
