"""The shell's big-prompt question (docs/mockups/real-window.md section 5).

A request over the running window is never cut and never refused. The shell asks once whether to send
it, counting the instructions and tools, the chat so far, the typed prompt and room for the reply. Empty Enter, `y` or `yes` sends it unchanged. `n`, `no` or end of input holds it, because a closed
pipe is not a typed Enter. `/steps` hands the prompt to step mode as its task. The model is not changed on
any path. Every message goes through `out`.
"""

from agl.core import checkpoint
from agl.core.relay_trim import RESERVE

INDENT = "       "
SEND, HOLD, STEPS = "send", "hold", "steps"


def known_window(checked):
    """The window stage 4 read, `(tokens, source, ...)`, or None when it read nothing."""
    if isinstance(checked, tuple) and checked and isinstance(checked[0], int) and checked[0] > 0:
        return checked[0]
    return None


def _warning(typed, window, fixed, history):
    """The line that says why this prompt is over the window, or None when it fits."""
    if not window:
        return None
    over = f"the {window:,} window, so the model may forget the start."
    if typed > window:
        return f"Over {over}"
    # When the fixed part alone does not fit, the start-up warning already said so. Asking on every
    # short prompt would add nothing and would eat --script lines, so only the typed text counts then.
    if fixed is None or fixed + RESERVE >= window or fixed + history + typed + RESERVE <= window:
        return None
    what = "instructions, tools and chat so far" if history else "instructions and tools"
    return f"With the {what}, this is over {over}"


def ask(text, window, *, input_fn, out, fixed=None, history=0):
    """SEND, HOLD or STEPS for one typed prompt. Asks only when the request is over a known window.
    `fixed` is prompt_fit.fixed_tokens for the session, `history` the tokens of the earlier turns."""
    warning = _warning(checkpoint.tokens(text), window, fixed, history)
    if warning is None:
        return SEND
    out(f"{INDENT}{warning}")
    try:
        answer = input_fn(f"{INDENT}Send anyway? [Y/n] (or type /steps) ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = None
    if answer in ("", "y", "yes"):
        return SEND
    if answer == "/steps":
        return STEPS
    out(f"{INDENT}Not sent. Nothing was cut, and the model was not changed.")
    return HOLD
