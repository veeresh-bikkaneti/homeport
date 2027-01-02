"""The uninstall preview names the Start at login entry when there is one."""
import os
import tempfile
import types
import unittest
from unittest import mock

from agl.app import uninstall
from agl.platform import homeport_life, uninstall_ops


class StartupInThePreview(unittest.TestCase):
    def _preview(self, entry):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"APPDATA": tmp}):
            path = os.path.join(tmp, *homeport_life.STARTUP_PARTS, homeport_life.LOGIN_FILE)
            if entry:
                os.makedirs(os.path.dirname(path))
                open(path, "w").close()
            system = types.SimpleNamespace(
                read_record=lambda data: None, ollama_tags=lambda: [], has_local_work=lambda p: True,
                is_git_checkout=lambda p: True,
                startup_entry=lambda: homeport_life.login_entry(is_windows=True),
                stop_server=lambda: None, remove_startup=lambda: None, after_exit=None)
            said = []
            uninstall.run_uninstall(project_dir=os.path.join(tmp, "repo"), system=system, home=tmp,
                                    input_fn=lambda _: "n", out=said.append)
            return path, "\n".join(said)

    def test_listed_when_it_exists(self):
        path, text = self._preview(entry=True)
        self.assertIn(f"Start at login entry: {path}", text)

    def test_not_mentioned_when_it_does_not(self):
        self.assertNotIn("Start at login", self._preview(entry=False)[1])

    def test_uninstall_uses_the_real_lookup(self):
        self.assertIs(uninstall_ops.startup_entry, homeport_life.login_entry)


if __name__ == "__main__":
    unittest.main()
