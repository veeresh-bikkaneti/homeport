import unittest
from types import SimpleNamespace as NS
from unittest import mock

from agl.app import agent, agent_code, probe
from agl.core import capabilities, ranking

PASS = {"verdict": "pass", "reason": "ok"}
FAIL = {"verdict": "fail", "reason": "no structured tool call"}


def run(result=PASS, entries=(), env=None, vram=16.0, raises=False):
    ports, lines = mock.MagicMock(), []
    ports.environ_get.side_effect = (env or {}).get
    ports.get_ledger_entries.return_value = list(entries)
    ports.get_hardware_profile.return_value = {"vram_gb": vram, "ram_gb": 32.0}
    ports._printable_tag.side_effect = str
    ports.ledger.append.return_value = (True, "")
    ports.probe.run_probe.return_value = result
    if raises:
        ports.probe.run_probe.side_effect = OSError("disk full")
    probe.check_on_pick("m1", "http://h/v1", "ollama", ports=ports, out=lines.append)
    return ports, "\n".join(lines)


class CheckOnPickTests(unittest.TestCase):
    def test_unproven_model_is_checked_once_and_recorded(self):
        ports, text = run()
        ports.probe.run_probe.assert_called_once_with("http://h/v1", "m1")
        ports.ledger.append.assert_called_once_with("m1", "pass", "ok", runtime="ollama", harness="probe")
        self.assertIn("up to 2 minutes", text)
        self.assertIn("Works with Homeport (checked on this PC).", text)

    def test_model_with_an_entry_is_not_checked(self):
        ports, _ = run(entries=[{"model": "m1", "verdict": "fail", "at": "2026-01-01T00:00:00Z"}])
        ports.probe.run_probe.assert_not_called()

    def test_fail_names_the_recommended_model_when_it_fits(self):
        _, text = run(FAIL)
        self.assertIn("This model failed Homeport's quick check on this PC: no structured tool call. "
                      "Edits may not work.", text)
        self.assertIn(ranking.MEASURED_PICK, text)

    def test_fail_does_not_name_it_when_it_does_not_fit(self):
        _, text = run(FAIL, vram=8.0)
        self.assertIn("Edits may not work.", text)
        self.assertNotIn(ranking.MEASURED_PICK, text)

    def test_off_switch_skips_the_check(self):
        ports = NS(environ_get={"AGL_CHECK_ON_PICK": "0"}.get, check_on_pick=print)
        self.assertIsNone(probe.pick_check("ollama", ports))

    def test_only_an_ollama_pick_with_a_wired_check_runs_it(self):
        wired = NS(environ_get={}.get, check_on_pick=print)
        self.assertIs(probe.pick_check("ollama", wired), print)
        self.assertIsNone(probe.pick_check("openai", wired))
        self.assertIsNone(probe.pick_check("ollama", NS()))

    def test_no_answer_from_ollama_records_nothing(self):
        ports = mock.MagicMock()
        ports.environ_get.return_value = None
        ports.get_ledger_entries.return_value = []
        ports.ollama.show.return_value = None
        probe.check_on_pick("m1", "http://h/v1", "ollama", ports=ports, out=print)
        ports.probe.run_probe.assert_not_called()
        ports.ledger.append.assert_not_called()

    def test_a_probe_that_raises_is_a_fail_not_a_crash(self):
        ports, text = run(raises=True)
        self.assertEqual(ports.ledger.append.call_args[0][1], "fail")
        self.assertIn("disk full", text)


class ToolsOffTests(unittest.TestCase):
    def test_rule(self):
        for model, caps, off in [("gemma2:27b", None, True), ("x", ["completion"], True),
                                 ("gemma2:x", ["completion", "tools"], False), ("gemma4:12b", None, False),
                                 ("gemma-4-26B-A4B-it", None, False), ("qwen2.5:14b", None, False)]:
            with self.subTest(model=model, caps=caps):
                self.assertEqual(capabilities.tools_off(model, caps), off)

    def test_coding_agent_config_keeps_gemma4_tools_and_drops_gemma2(self):
        sdk = NS(CapabilitiesConfig=lambda enabled_tools: "on" if enabled_tools else "off", LocalOpenAIAgentConfig=lambda **kw: kw, policy=mock.MagicMock())
        with mock.patch.object(agent_code.agent_policy, "policies_for", return_value=[]):
            self.assertEqual(agent_code.agent_config(sdk, "u", "gemma4:12b", "ws")["capabilities"], "on")
            self.assertEqual(agent_code.agent_config(sdk, "u", "gemma2:9b", "ws")["capabilities"], "off")
            sdk.capabilities_of = lambda model, url: ["completion"]
            self.assertEqual(agent_code.agent_config(sdk, "u", "m1", "ws")["capabilities"], "off")

    def test_shell_asks_ollama_for_capabilities(self):
        ports = mock.MagicMock()
        ports.ollama.show.return_value = {"capabilities": ["completion", "tools"]}
        self.assertEqual(agent._capabilities_of("g", "http://h:1/v1", ports), ["completion", "tools"])
        ports.ollama.show.assert_called_once_with("g", "http://h:1")


if __name__ == "__main__":
    unittest.main()
