"""Fail a PR body that names no issue: a merge only closes what the body lists."""

import os
import re
import sys

HINT = "Add a line 'Closes #N' for each issue this PR finishes, or 'No issue: <reason>'."

# Template comments and code blocks are not claims. An unclosed one runs to the end.
_HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|^ {0,3}(```|~~~).*?(?:^ {0,3}\1|\Z)", re.S | re.M)
_LINK = re.compile(
    r"^ {0,3}(?:[-*] )?(?:(?:closes|fixes|resolves):? +#\d+|no issue:[ \t]*\S)",
    re.I | re.M,
)


def problem(body):
    """The line to show the author, or None when the body is fine."""
    visible = _HIDDEN.sub("", (body or "").replace("\r", ""))
    return None if _LINK.search(visible) else HINT


def main():
    message = problem(os.environ.get("PR_BODY", ""))
    sys.stdout.write((message or "pr links ok") + "\n")
    return 1 if message else 0


if __name__ == "__main__":
    sys.exit(main())
