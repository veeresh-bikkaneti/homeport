"""Unit tests for #289: CPU-only model copies for the coding shell."""
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from agl.app import agent_code, uninstall_extras
from agl.core import flags
from agl.platform import ollama, setup_record


class TestCpuHelpers(unittest.TestCase):
    def test_cpu_copy_name(self):
        self.assertEqual(flags.cpu_copy_name("qwen2.5:14b"), "qwen2.5:14b-cpu")
        self.assertEqual(
            flags.cpu_copy_name("hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m"),
            "hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m-cpu",
        )
        self.assertEqual(flags.cpu_copy_name("qwen2.5:14b-cpu"), "qwen2.5:14b-cpu")
        self.assertEqual(flags.cpu_copy_name("qwen2.5:14b-cpu:latest"), "qwen2.5:14b-cpu")
        self.assertEqual(flags.cpu_copy_name(""), "")

    def test_has_num_gpu_zero(self):
        self.assertTrue(flags.has_num_gpu_zero({"parameters": {"num_gpu": 0}}))
        self.assertTrue(flags.has_num_gpu_zero({"parameters": {"num_gpu": "0"}}))
        self.assertTrue(flags.has_num_gpu_zero({"parameters": {"num_gpu": ["0"]}}))
        self.assertTrue(flags.has_num_gpu_zero({"parameters": "temperature 0.7\nnum_gpu 0\n"}))
        self.assertFalse(flags.has_num_gpu_zero({"parameters": {"num_gpu": 99}}))
        self.assertFalse(flags.has_num_gpu_zero({"parameters": "num_ctx 16384\n"}))
        self.assertFalse(flags.has_num_gpu_zero(None))


class TestCpuModelfile(unittest.TestCase):
    def test_build_modelfile_num_gpu_preserves_template_and_replaces_existing(self):
        shown = {
            "template": "{{ .Prompt }}",
            "parameters": "temperature 0.2\nnum_gpu 99\nnum_ctx 8192\n",
        }
        text = ollama.build_modelfile("qwen2.5:14b", num_gpu=0, shown=shown)
        self.assertIn("FROM qwen2.5:14b", text)
        self.assertIn('TEMPLATE """{{ .Prompt }}"""', text)
        self.assertIn("PARAMETER temperature 0.2", text)
        self.assertIn("PARAMETER num_ctx 8192", text)
        self.assertIn("PARAMETER num_gpu 0", text)
        self.assertNotIn("num_gpu 99", text)

    def test_build_modelfile_both_ctx_and_gpu(self):
        text = ollama.build_modelfile("m:7b", 16384, num_gpu=0, shown={"parameters": "num_ctx 4096\nnum_gpu 20"})
        self.assertEqual(text, "FROM m:7b\nPARAMETER num_ctx 16384\nPARAMETER num_gpu 0\n")

    def test_create_copy_records_only_new_cpu_copy(self):
        seen = {}

        def fake_run(cmd, **_kwargs):
            with open(cmd[4], encoding="utf-8") as f:
                seen["modelfile"] = f.read()
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as tmp:
            env = {setup_record.SWITCH: "1", "HOMEPORT_HOME": tmp}
            with patch.dict(os.environ, env, clear=False):
                err = ollama.create_copy(
                    "m:3b",
                    "m:3b-cpu",
                    num_gpu=0,
                    run=fake_run,
                    show_fn=lambda tag: {"template": "{{ .Prompt }}"} if tag == "m:3b" else None,
                )
            self.assertIsNone(err)
            self.assertIn("PARAMETER num_gpu 0", seen["modelfile"])
            self.assertEqual([e["target"] for e in setup_record.read_record(tmp)], ["m:3b-cpu"])


class TestOfferCpuCopy(unittest.TestCase):
    def test_returns_model_when_already_num_gpu_zero(self):
        made, lines = [], []
        out = agent_code.offer_cpu_copy(
            "m:3b",
            create=lambda *a, **kw: made.append((a, kw)),
            show_fn=lambda _t: {"parameters": "num_gpu 0"},
            input_fn=lambda _p: "y",
            out=lines.append,
        )
        self.assertEqual(out, "m:3b")
        self.assertEqual(made, [])

    def test_reuses_existing_cpu_copy_without_prompt_or_create(self):
        made, lines = [], []

        def show(tag):
            return {"parameters": "num_gpu 0"} if tag == "m:3b-cpu" else {"parameters": "temperature 0.2"}

        out = agent_code.offer_cpu_copy(
            "m:3b",
            create=lambda *a, **kw: made.append((a, kw)),
            show_fn=show,
            input_fn=lambda _p: (_ for _ in ()).throw(AssertionError("should not prompt")),
            out=lines.append,
        )
        self.assertEqual(out, "m:3b-cpu")
        self.assertEqual(made, [])
        self.assertEqual(lines, ["  Using existing CPU copy m:3b-cpu."])

    def test_yes_creates_cpu_copy(self):
        made, lines = [], []
        out = agent_code.offer_cpu_copy(
            "m:3b",
            create=lambda src, dst, **kw: (made.append((src, dst, kw)), None)[1],
            show_fn=lambda _t: None,
            input_fn=lambda _p: "y",
            out=lines.append,
        )
        self.assertEqual(out, "m:3b-cpu")
        self.assertEqual(made, [("m:3b", "m:3b-cpu", {"num_gpu": 0})])
        self.assertIn("  Made m:3b-cpu. It uses the weights you already have.", lines)

    def test_no_keeps_base_model(self):
        made, lines = [], []
        out = agent_code.offer_cpu_copy(
            "m:3b",
            create=lambda *a, **kw: made.append((a, kw)),
            show_fn=lambda _t: None,
            input_fn=lambda _p: "",
            out=lines.append,
        )
        self.assertEqual(out, "m:3b")
        self.assertEqual(made, [])
        self.assertIn("Keeping m:3b", lines[1])

    def test_failure_keeps_base_model_with_short_reason(self):
        lines = []
        out = agent_code.offer_cpu_copy(
            "m:3b",
            create=lambda *_a, **_kw: "Error: disk full",
            show_fn=lambda _t: None,
            input_fn=lambda _p: "yes",
            out=lines.append,
        )
        self.assertEqual(out, "m:3b")
        self.assertIn("  Could not make m:3b-cpu. Keeping m:3b.", lines)
        self.assertIn("  Reason: Error: disk full. Nothing was downloaded.", lines)


class TestUninstallListsCpuCopy(unittest.TestCase):
    def test_legacy_plan_lists_cpu_and_ctx_copies(self):
        p = uninstall_extras.plan(
            None,
            home="C:/Users/example",
            project_dir="C:/Users/example/homeport",
            tags=["m:3b", "m:3b-cpu", "m:3b-ctx16k", "mine:latest"],
        )
        self.assertEqual(p["listed_models"], ["m:3b-cpu", "m:3b-ctx16k"])


if __name__ == "__main__":
    unittest.main()


class RunAgentUsesCpuCopyTests(unittest.TestCase):
    """`run.bat --cpu` reaches the shell through agent.run_agent, so the -cpu copy must be chosen there too."""

    def _run(self, environ):
        import asyncio
        import types
        from unittest import mock
        from agl.app import agent, agent_code
        seen = {}
        ports = types.SimpleNamespace(ollama=object())

        async def fake_session(model, base_url, leave, **_kw):
            seen["model"] = model

        with mock.patch.dict(os.environ, environ, clear=True), \
             mock.patch.object(agent_code, "maybe_cpu_copy", return_value="tiny:q4-cpu") as pick, \
             mock.patch.object(agent, "_run_agent_session", fake_session), \
             mock.patch.object(agent, "_log_dir", return_value="logs"):
            ports.runlog = types.SimpleNamespace(file_logging=lambda _d: __import__("contextlib").nullcontext())
            asyncio.run(agent.run_agent("tiny:q4", "http://127.0.0.1:11434/v1", ports=ports, out=lambda *_: None,
                                        input_fn=lambda _p: "y"))
        return seen["model"], pick.called

    def test_cpu_mode_switches_the_shell_to_the_cpu_copy(self):
        model, called = self._run({"HOMEPORT_CPU_ONLY": "1"})
        self.assertTrue(called)
        self.assertEqual(model, "tiny:q4-cpu")

    def test_without_cpu_mode_the_model_is_untouched(self):
        model, called = self._run({})
        self.assertFalse(called)
        self.assertEqual(model, "tiny:q4")
