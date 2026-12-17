"""The agent SDK's files go to agent-state/ in the data folder, and uninstall takes that folder (sandbox run C5)."""
import os
import tempfile
import types
import unittest

from agl.app import agent, agent_state, uninstall


def _sdk_class():
    """A stand-in that says it is the SDK's own class, so with_state wraps it."""
    class Config:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
    Config.__module__ = "google.antigravity.connections.local.local_openai_connection_config"
    return Config


class AgentStateTests(unittest.TestCase):
    def test_sdk_config_gets_both_folders_inside_the_data_folder(self):
        with tempfile.TemporaryDirectory() as data:
            config = agent_state.with_state(_sdk_class(), lambda: data)(model="m")
            root = os.path.join(os.path.abspath(data), "agent-state")
            self.assertEqual(config.kwargs["app_data_dir"], os.path.join(root, "app-data"))
            self.assertTrue(config.kwargs["save_dir"].startswith(os.path.join(root, "sessions") + os.sep))
            self.assertTrue(os.path.isdir(config.kwargs["save_dir"]))
            self.assertEqual(config.kwargs["model"], "m")

    def test_each_config_gets_its_own_session_folder(self):
        with tempfile.TemporaryDirectory() as data:
            make = agent_state.with_state(_sdk_class(), lambda: data)
            self.assertNotEqual(make().kwargs["save_dir"], make().kwargs["save_dir"])

    def test_folders_the_caller_named_win(self):
        with tempfile.TemporaryDirectory() as data:
            config = agent_state.with_state(_sdk_class(), lambda: data)(save_dir="/s", app_data_dir="/a")
            self.assertEqual((config.kwargs["save_dir"], config.kwargs["app_data_dir"]), ("/s", "/a"))

    def test_a_test_stand_in_class_is_left_alone(self):
        class Fake:
            pass
        self.assertIs(agent_state.with_state(Fake, lambda: "/nowhere"), Fake)
        self.assertIsNone(agent_state.with_state(None, lambda: "/nowhere"))

    def test_a_folder_that_cannot_be_made_keeps_the_sdk_defaults(self):
        with tempfile.TemporaryDirectory() as data:
            blocked = os.path.join(data, "file")
            open(blocked, "w").close()
            config = agent_state.with_state(_sdk_class(), lambda: blocked)(model="m")
            self.assertEqual(config.kwargs, {"model": "m"})

    def test_uninstall_folder_name_matches(self):
        self.assertEqual(uninstall.AGENT_STATE_NAMES, (agent_state.FOLDER,))

    def test_uninstall_removes_agent_state_from_a_custom_data_folder_too(self):
        data = os.path.join(os.sep, "custom", "hp-data")
        targets = uninstall.uninstall_targets(os.path.join(os.sep, "srv", "code", "homeport"), data_dir=data,
                                              home=os.path.join(os.sep, "home", "u"))
        self.assertIn(os.path.join(data, "agent-state"), targets)


class ShellFilesTests(unittest.TestCase):
    """5.1b: /files in run.bat's shell lists the workspace instead of going to the model."""

    def test_files_lists_the_workspace(self):
        with tempfile.TemporaryDirectory() as ws:
            open(os.path.join(ws, "index.html"), "w").close()
            lines = []
            self.assertTrue(agent._local_command("/files", ws, lambda *a, **k: lines.append(a[0] if a else "")))
            text = "\n".join(lines)
            self.assertIn("(1 total)", text)
            self.assertIn("   - index.html", text)

    def test_other_words_go_to_the_model(self):
        self.assertFalse(agent._local_command("what files are here?", "/ws", lambda *a, **k: None))

    def test_sdk_parts_wraps_the_config_with_the_data_folder(self):
        cls = _sdk_class()
        sdk = types.SimpleNamespace(LocalOpenAIAgentConfig=cls)
        with tempfile.TemporaryDirectory() as data:
            ports = types.SimpleNamespace(userdata=types.SimpleNamespace(data_dir=lambda: data),
                                          sys=types.SimpleNamespace(modules={}))
            orig = agent._get_sdk
            agent._get_sdk = lambda p: sdk
            try:
                made = agent._sdk_parts(ports)[1](model="m")
            finally:
                agent._get_sdk = orig
            self.assertTrue(made.kwargs["save_dir"].startswith(os.path.abspath(data)))


if __name__ == "__main__":
    unittest.main()
