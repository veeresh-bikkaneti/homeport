"""The setup demo rewrites workspace/index.html on every run, so it must not be a tracked file."""
import contextlib
import io
import subprocess
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


@real_tool
class DemoArtifact(unittest.TestCase):
    def test_demo_output_is_not_tracked(self):
        self.assertEqual(git("ls-files", "workspace/index.html").stdout.strip(), "")

    def test_demo_output_is_ignored_but_gitkeep_is_not(self):
        self.assertEqual(git("check-ignore", "workspace/index.html").returncode, 0)


@real_tool
class GeneratedTooling(unittest.TestCase):
    """Files that ruflo and the session hooks generate must stay out of git; tracked tooling must not."""

    def test_generated_paths_are_ignored(self):
        for path in (".claude-flow/data/x", ".claude-flow/config.json", ".swarm/memory.db", ".mcp.json",
                     ".claude/settings.json", ".claude/helpers/hook-handler.cjs", "CLAUDE.md",
                     ".ai-context/SESSION_STATE.md", ".agents/skills/ruflo/SKILL.md"):
            self.assertEqual(git("check-ignore", path).returncode, 0, path)

    def test_tracked_tooling_is_not_ignored(self):
        for path in (".agents/rules/graphify.md", ".github/workflows/docker.yml",
                     "AGENTS.md", "scripts/check_docs.py"):
            self.assertEqual(git("check-ignore", path).returncode, 1, path)


class CiRunsEveryTest(unittest.TestCase):
    """CI lists test modules by hand. A new tests/test_*.py that is not listed never runs there (PR 26's
    test_run and test_model_wizard were missed this way, and so were four older files)."""

    def test_every_test_module_is_in_the_ci_unittest_command(self):
        import re
        workflow = (ROOT / ".github" / "workflows" / "docker.yml").read_text(encoding="utf-8")
        listed = set()
        for line in workflow.splitlines():
            if "python -m unittest discover -s tests" in line:
                return  # discover runs every tests/test_*.py, so no module can be left out
            if "python -m unittest" in line:
                listed |= set(re.findall(r"\btests\.(test_\w+)", line))
        on_disk = {p.stem for p in (ROOT / "tests").glob("test_*.py")}
        missing = sorted(on_disk - listed)
        self.assertEqual(missing, [], "add these to the `python -m unittest` line in "
                         ".github/workflows/docker.yml: " + ", ".join("tests." + m for m in missing))


@real_tool
class CommitTrailers(unittest.TestCase):
    """No AI co-author trailers. The commit-msg hook (sh) and scripts/check_commit_trailers.py (CI) read one
    pattern file, so both are tested against the same messages."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("check_commit_trailers", ROOT / "scripts" / "check_commit_trailers.py")
        cls.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.script)

    def hook_rejects(self, message):
        import shutil
        import tempfile
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no sh on PATH")
        with tempfile.TemporaryDirectory() as d:
            msg = Path(d, "COMMIT_EDITMSG")
            msg.write_text(message, encoding="utf-8")
            r = subprocess.run([sh, str(ROOT / ".githooks" / "commit-msg"), str(msg)], capture_output=True, text=True)
        return r.returncode != 0

    def check(self, message, bad):
        with self.subTest(message=message, side="script"):
            self.assertEqual(bool(self.script.bad_lines(message)), bad)
        with self.subTest(message=message, side="hook"):
            self.assertEqual(self.hook_rejects(message), bad)

    def test_ai_co_author_trailers_fail(self):
        for name in ("Claude <noreply@anthropic.com>", "Claude Sonnet 5.5 <noreply@anthropic.com>",
                     "GitHub Copilot <copilot@github.com>", "ChatGPT <x@openai.com>", "Gemini <g@example.com>",
                     "Cursor Agent <c@example.com>", "aider (gpt-5) <a@example.com>", "Codex <c@example.com>"):
            self.check("feat: x\n\nCo-Authored-By: " + name + "\n", True)
        self.check("feat: x\n\nco-authored-by: CLAUDE <a@b.c>\n", True)  # any case

    def test_a_human_co_author_passes(self):
        self.check("feat: x\n\nCo-Authored-By: Pat Lee <pat@example.com>\n", False)

    def test_a_commented_out_trailer_passes(self):
        self.check("feat: x\n\n# Co-Authored-By: Claude <noreply@anthropic.com>\n", False)

    def test_generated_with_an_ai_tool_fails(self):
        self.check("feat: x\n\nGenerated with Claude Code\n", True)
        self.check("feat: x\n\nGenerated with [Claude Code](https://claude.com/claude-code)\n", True)
        self.check("feat: x\n\nGenerated with the project script\n", False)

    def test_ordinary_messages_that_only_contain_a_vendor_substring_pass(self):
        self.check("feat: x\n\nCo-authored-by: Jo Raider <jo@example.com>\n", False)  # "aider" inside "Raider"
        self.check("feat: x\n\nThe HTML is generated with archify; the cursor-follow effect stays.\n", False)
        self.check("feat: x\n\nOutput generated with gpt-oss:20b on the local box.\n", False)
        self.check("feat: x\n\nConfig generated with --agent codex.\n", False)

    def test_real_ai_trailers_still_fail(self):
        self.check("feat: x\n\nCo-Authored-By: Claude Opus <noreply@anthropic.com>\n", True)
        self.check("feat: x\n\n\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)\n", True)
        self.check("feat: x\n\nCo-authored-by: Copilot <175728472+Copilot@users.noreply.github.com>\n", True)
        self.check("feat: x\n\nCo-authored-by: ChatGPT <x@example.com>\n", True)

    def test_a_subject_that_mentions_a_tool_is_allowed(self):
        self.check("feat(agents): set up Claude Code with --agent claude\n", False)

    def test_the_pattern_list_is_not_empty(self):
        names = self.script.vendor_patterns()
        for want in ("claude", "anthropic", "copilot", "openai", "gpt", "gemini", "cursor", "aider", "codex"):
            self.assertIn(want, names)

    def test_a_clean_range_passes_and_a_bad_commit_in_a_range_is_named(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def run(*a):
                return subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                                      capture_output=True, text=True)
            run("init", "-q")
            run("commit", "-q", "--allow-empty", "-m", "base")
            run("commit", "-q", "--allow-empty", "-m", "ok", "-m", "Co-Authored-By: Pat Lee <p@example.com>")
            run("commit", "-q", "--allow-empty", "-m", "bad", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
            repo = Path(d)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                clean = self.script.main(["HEAD~2..HEAD~1"], repo=repo)
                dirty = self.script.main(["HEAD~2..HEAD"], repo=repo)
        self.assertEqual(clean, 0)
        self.assertEqual(dirty, 1)
        self.assertIn("'bad'", out.getvalue())
        self.assertNotIn("'ok'", out.getvalue())


@real_tool
class CommitAuthors(unittest.TestCase):
    """PR commits must use an allowlisted author email. Catches the resume.qasdet / Claude / Muse
    authors that leave a PR BLOCKED under require_extra_approval_for_unattributed_changes.
    Lives in check_commit_trailers.py so the ruff baseline does not grow a new per-file ignore."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "check_commit_trailers", ROOT / "scripts" / "check_commit_trailers.py"
        )
        cls.script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.script)

    def test_the_allowlist_is_not_empty_and_holds_the_owner_pick(self):
        emails = self.script.allowed_emails()
        self.assertIn("veeresh.esh@gmail.com", emails)
        self.assertIn("57240576+veeresh-bikkaneti@users.noreply.github.com", emails)

    def test_past_mistake_emails_are_refused(self):
        """These exact emails blocked or delayed merge on PR #123 and PR #127."""
        allow = self.script.allowed_emails()
        for email in (
            "resume.qasdet@gmail.com",
            "noreply@anthropic.com",
            "chitti@muse.local",
            "veeresh.bikkaneti@gmail.com",
        ):
            self.assertNotIn(email.lower(), allow)

    def test_a_clean_range_passes_and_a_bad_author_is_named(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            def run(*a, email="veeresh.esh@gmail.com"):
                return subprocess.run(
                    ["git", "-C", d, "-c", "user.name=t", "-c", f"user.email={email}", *a],
                    capture_output=True,
                    text=True,
                )
            run("init", "-q")
            run("commit", "-q", "--allow-empty", "-m", "base")
            run("commit", "-q", "--allow-empty", "-m", "ok")
            run("commit", "-q", "--allow-empty", "-m", "bad", email="resume.qasdet@gmail.com")
            repo = Path(d)
            allow = self.script.allowed_emails()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                clean = 0 if not self.script.bad_authors(repo, "HEAD~2..HEAD~1", allow) else 1
                dirty_list = self.script.bad_authors(repo, "HEAD~2..HEAD", allow)
                dirty = 0 if not dirty_list else 1
                for sha, subject, email in dirty_list:
                    print(f"unallowed author email in commit: {sha[:7]} {subject!r}: {email}", file=out)
                via_main = self.script.main(["--authors", "HEAD~2..HEAD"], repo=repo)
        self.assertEqual(clean, 0)
        self.assertEqual(dirty, 1)
        self.assertEqual(via_main, 1)
        text = out.getvalue()
        self.assertIn("'bad'", text)
        self.assertIn("resume.qasdet@gmail.com", text)
        self.assertNotIn("'ok'", text)


class PrePushHook(unittest.TestCase):
    """The pre-push hook runs the four repo gates, and ruff skips scratch folders a clean CI checkout lacks."""

    GATES = ("check_arch", "check_root_imports", "check_agents_md", "check_docs")
    SCRATCH = ("./.skill-audit", "./.first-run-verify", "./security-investigation-readonly", "./security-triage-2026-12-05",
               "./sandbox-test", "./handover", "./tmp*")

    def test_pre_push_hook_runs_all_four_gates_with_lf_endings(self):
        raw = (ROOT / ".githooks" / "pre-push").read_bytes()
        self.assertTrue(raw.startswith(b"#!/bin/sh"))
        self.assertNotIn(b"\r", raw, "hook must use LF line endings or sh fails on Windows")
        text = raw.decode("utf-8")
        positions = [text.find(gate) for gate in self.GATES]
        for gate, pos in zip(self.GATES, positions):
            self.assertNotEqual(pos, -1, gate + " is not named in .githooks/pre-push")
        self.assertEqual(positions, sorted(positions), "gates must run in the documented order")

    def test_ruff_excludes_untracked_scratch_folders(self):
        import tomllib
        config = tomllib.loads((ROOT / "ruff.toml").read_text(encoding="utf-8"))
        for folder in self.SCRATCH:
            self.assertIn(folder, config["exclude"], folder)


@real_tool
class PrePushHookRuns(unittest.TestCase):
    """Run a copy of the hook the way git does, in a temp tree whose gate scripts are stubs."""

    PUSH = "refs/heads/x " + "2" * 40 + " refs/heads/x " + "1" * 40 + "\n"
    DELETE = "(delete) " + "0" * 40 + " refs/heads/gone " + "1" * 40 + "\n"
    FROM_GIT = ("origin", "https://example.invalid/repo.git")

    def run_hook(self, stdin, args=FROM_GIT, failing=None):
        return self._run_hook(stdin, args, failing, with_origin_main=True)

    def _run_hook(self, stdin, args, failing, with_origin_main):
        import shutil
        import tempfile
        sh = shutil.which("sh")
        if not sh or not (shutil.which("python") or shutil.which("python3")):
            self.skipTest("no sh or python on PATH")
        # Under an editor's workspace, its git watcher can hold the new repo's folder for a moment (WinError 32).
        # Every process this test starts has exited by then, so a folder it cannot remove is left behind.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            root = Path(d)
            (root / ".githooks").mkdir()
            (root / "scripts").mkdir()
            shutil.copy(ROOT / ".githooks" / "pre-push", root / ".githooks" / "pre-push")
            for gate in PrePushHook.GATES:
                code = 1 if gate == failing else 0
                (root / "scripts" / (gate + ".py")).write_text(
                    "import sys; print('stub ran " + gate + "'); sys.exit(" + str(code) + ")", encoding="utf-8")
            authors_code = 1 if failing == "check_commit_trailers" else 0
            (root / "scripts" / "check_commit_trailers.py").write_text(
                "import sys; print('authors stub ok'); sys.exit(" + str(authors_code) + ")", encoding="utf-8")
            # The author check needs a real git repo and origin/main (same as a clone that ran git fetch).
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(
                ["git", "-c", "user.name=veeresh", "-c", "user.email=veeresh.esh@gmail.com",
                 "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "base"],
                cwd=root, check=True)
            if with_origin_main:
                subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=root, check=True)
            r = subprocess.run([sh, str(root / ".githooks" / "pre-push"), *args], input=stdin.encode("utf-8"),
                               capture_output=True, timeout=60)
        return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")

    def test_delete_only_push_skips_the_gates(self):
        code, out, err = self.run_hook(self.DELETE)
        self.assertEqual(code, 0, err)
        self.assertIn("delete only", out)
        self.assertNotIn("stub ran", out)

    def test_a_real_push_runs_all_four_gates_in_order(self):
        code, out, err = self.run_hook(self.PUSH)
        self.assertEqual(code, 0, err)
        ran = [line for line in out.splitlines() if line.startswith("stub ran")]
        self.assertEqual(ran, ["stub ran " + gate for gate in PrePushHook.GATES])
        self.assertIn("all 4 gates passed", out)
        self.assertIn("authors stub ok", out)
        self.assertIn("commit authors ok", out)

    def test_a_delete_mixed_with_a_push_still_runs_the_gates(self):
        code, out, err = self.run_hook(self.DELETE + self.PUSH)
        self.assertEqual(code, 0, err)
        self.assertIn("all 4 gates passed", out)
        self.assertIn("authors stub ok", out)

    def test_a_manual_run_ignores_stdin_and_runs_the_gates(self):
        code, out, err = self.run_hook(self.DELETE, args=())
        self.assertEqual(code, 0, err)
        self.assertIn("all 4 gates passed", out)
        self.assertIn("authors stub ok", out)

    def test_a_failing_gate_stops_the_run_and_is_named(self):
        code, out, err = self.run_hook(self.PUSH, failing="check_root_imports")
        self.assertEqual(code, 1)
        self.assertIn("FAILED gate check_root_imports", err)
        self.assertIn("stub ran check_arch", out)
        self.assertNotIn("stub ran check_agents_md", out)
        self.assertNotIn("authors stub ok", out)

    def test_missing_origin_main_fails_the_author_check(self):
        code, out, err = self._run_hook(self.PUSH, self.FROM_GIT, None, with_origin_main=False)
        self.assertEqual(code, 1, out)
        self.assertIn("origin/main is missing", err)
        self.assertIn("git fetch origin", err)
        self.assertIn("stub ran check_docs", out)
        self.assertNotIn("authors stub ok", out)

    def test_a_failing_author_check_is_named(self):
        code, out, err = self.run_hook(self.PUSH, failing="check_commit_trailers")
        self.assertEqual(code, 1)
        self.assertIn("FAILED commit author check", err)
        self.assertIn("authors stub ok", out)


if __name__ == "__main__":
    unittest.main()


