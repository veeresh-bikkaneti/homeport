"""Regression tests for opencode-ai installation under npm 12+.

npm 12 blocks lifecycle scripts unless --allow-scripts=<pkg> is passed.
opencode-ai ships a tiny placeholder opencode.exe and relies on postinstall.mjs
to install the real Windows binary; without --allow-scripts=opencode-ai, Windows
fails with "This version of ...\\opencode.exe is not compatible with the version
of Windows you're running."
"""
import contextlib
import io
import unittest

from agl.app import agent_install


class _FakeProc:
    def __init__(self, npm_ver="12.2.1"):
        self._npm_ver = npm_ver
        self.calls = []
        self.recorded = []
        self.have = {"npm": "/bin/npm", "node": "/bin/node"}

    def which(self, name):
        return self.have.get(name)

    def node_version(self):
        return "v26.13.0"

    def npm_version(self):
        return self._npm_ver

    def call(self, argv, **kwargs):
        self.calls.append(argv)
        self.have["opencode"] = "/bin/opencode"
        return 0

    def record_setup(self, kind, target, backup=None):
        self.recorded.append((kind, target, backup))


class TestOpencodeNpmInstall(unittest.TestCase):
    def test_opencode_on_npm_12_passes_allow_scripts_for_opencode_only(self):
        proc = _FakeProc(npm_ver="12.2.1")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            path = agent_install.ensure_agent("opencode", proc=proc, input_fn=lambda _="": "y")
        self.assertEqual(path, "/bin/opencode")
        self.assertEqual(proc.calls, [["/bin/npm", "install", "-g", "--allow-scripts=opencode-ai", "opencode-ai"]])
        self.assertIn("--allow-scripts=opencode-ai", out.getvalue())
        self.assertEqual(proc.recorded, [("npm", "opencode-ai", None)])

    def test_opencode_on_npm_11_uses_plain_install_command(self):
        proc = _FakeProc(npm_ver="11.6.0")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            path = agent_install.ensure_agent("opencode", proc=proc, input_fn=lambda _="": "y")
        self.assertEqual(path, "/bin/opencode")
        self.assertEqual(proc.calls, [["/bin/npm", "install", "-g", "opencode-ai"]])
        self.assertNotIn("--allow-scripts", out.getvalue())

    def test_other_packages_do_not_get_allow_scripts_on_npm_12(self):
        proc = _FakeProc(npm_ver="12.2.1")
        proc.have["codex"] = None

        def call(argv, **kwargs):
            proc.calls.append(argv)
            proc.have["codex"] = "/bin/codex"
            return 0

        proc.call = call
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            agent_install.ensure_agent("codex", proc=proc, input_fn=lambda _="": "y")
        self.assertEqual(proc.calls, [["/bin/npm", "install", "-g", "@openai/codex"]])


if __name__ == "__main__":
    unittest.main()
