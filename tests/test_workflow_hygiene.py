"""Workflow hygiene: every action is pinned to a full commit SHA, and no workflow
grants a write permission at the top level.

Stdlib only, no subprocess, no network. The workflows are read as plain text
and checked with regular expressions, so no YAML parser is needed.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)")
PINNED = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
WRITE_GRANT = re.compile(r"(^|:\s*)write(-all)?\b")


def top_level_grants(text):
    """Return the grant lines under the top-level `permissions:` key, or None if absent."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("permissions:")), None)
    if start is None:
        return None
    inline = lines[start].split(":", 1)[1].strip()
    if inline:
        return [inline]
    grants = []
    for line in lines[start + 1:]:
        if line.strip() and not line[0].isspace():
            break
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            grants.append(stripped)
    return grants


class WorkflowHygieneTests(unittest.TestCase):

    def test_workflows_exist(self):
        self.assertTrue(WORKFLOWS, "no workflow files found under .github/workflows")

    def test_every_uses_line_is_pinned_to_a_full_commit_sha(self):
        offenders = []
        for path in WORKFLOWS:
            text = path.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), start=1):
                match = USES.match(line)
                if match and not PINNED.match(match.group(1)):
                    offenders.append(f"{path.name}:{number}: {line.strip()}")
        self.assertEqual([], offenders, "actions must be pinned to a 40-hex commit SHA")

    def test_every_workflow_sets_top_level_permissions(self):
        missing = [p.name for p in WORKFLOWS if top_level_grants(p.read_text(encoding="utf-8")) is None]
        self.assertEqual([], missing, "each workflow needs a top-level permissions: block")

    def test_no_workflow_grants_write_at_top_level(self):
        offenders = []
        for path in WORKFLOWS:
            grants = top_level_grants(path.read_text(encoding="utf-8")) or []
            for grant in grants:
                if WRITE_GRANT.search(grant):
                    offenders.append(f"{path.name}: top-level '{grant}'")
        self.assertEqual([], offenders, "grant write per job, not for the whole workflow")


if __name__ == "__main__":
    unittest.main()
