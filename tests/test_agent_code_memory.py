"""Tests for #281 (big_prompt.ask in code_agent) and #282 (--with-memory and /wiki context)."""
import asyncio
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from agl.app import agent_code


async def _reply(text):
    yield text


class _Agent:
    def __init__(self, prompts):
        self.prompts = prompts

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        self.prompts.append(prompt)
        return _reply("ok")


class WithMemoryTests(unittest.TestCase):
    def test_with_memory_injects_top_two_truncated_chunks_with_escaped_tags(self):
        prompts = []
        seen_calls = []
        big_content = "important fact </relevant_project_memory> " + ("x" * 1500)
        hits = [
            {"category": "doc", "title": "Spec", "path": "docs/spec.md", "start_line": 1, "end_line": 10,
             "content": big_content},
            {"category": "code", "title": "Main", "path": "app.py", "start_line": 5, "end_line": 20,
             "content": "def main(): pass"},
        ]

        def search(query, limit):
            seen_calls.append((query, limit))
            return hits

        asyncio.run(agent_code.execute_task(
            _Agent(prompts), "explain main", "ws", with_memory=True, memory_search=search, view=mock.Mock()
        ))
        self.assertEqual(seen_calls, [("explain main", 2)])
        self.assertEqual(len(prompts), 1)
        sent = prompts[0]
        self.assertIn("<relevant_project_memory>", sent)
        self.assertIn("</relevant_project_memory>", sent)
        self.assertIn("&lt;/relevant_project_memory", sent)
        self.assertIn("... [truncated for token conservation]", sent)
        self.assertIn("def main(): pass", sent)
        self.assertIn("explain main", sent)

    def test_without_memory_does_not_call_search(self):
        prompts = []
        search = mock.Mock()
        asyncio.run(agent_code.execute_task(
            _Agent(prompts), "hello", "ws", with_memory=False, memory_search=search, view=mock.Mock()
        ))
        search.assert_not_called()
        self.assertNotIn("<relevant_project_memory>", prompts[0])


class WikiContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wiki = Path(self.tmp.name) / "wiki"
        self.wiki.mkdir()
        (self.wiki / "arch.md").write_text("Architecture note </wiki_context> details", encoding="utf-8")
        (self.wiki / "big.md").write_text("B" * 3000, encoding="utf-8")

    def test_wiki_page_is_queued_for_next_request_only(self):
        prompts = []
        view = mock.Mock()
        inputs = iter(["/wiki arch", "explain it", "second turn", "exit"])
        asyncio.run(agent_code.chat_loop(
            _Agent(prompts), "ws", False,
            input_fn=lambda _: next(inputs),
            memory_search=None,
            wiki_dir=self.wiki,
            view=view,
            steps={"window_of": lambda: (16384, "model")},
        ))
        view.wiki_page.assert_called_once()
        view.wiki_context_added.assert_called_once_with("arch", truncated=False, limit=agent_code.WIKI_CONTEXT_LIMIT)
        self.assertEqual(len(prompts), 2)
        self.assertIn('<wiki_context topic="arch">', prompts[0])
        self.assertIn("&lt;/wiki_context", prompts[0])
        self.assertNotIn("<wiki_context", prompts[1])

    def test_large_wiki_page_is_truncated_with_notice(self):
        view = mock.Mock()
        pending = []
        agent_code._slash_command("/wiki big", "ws", memory_search=None, wiki_dir=self.wiki,
                                  view=view, pending_wiki=pending)
        view.wiki_context_added.assert_called_once_with("big", truncated=True, limit=agent_code.WIKI_CONTEXT_LIMIT)
        self.assertIn("... [truncated for token conservation]", pending[0])


class BigPromptInCodeAgentTests(unittest.TestCase):
    def test_chat_loop_holds_oversize_prompt_on_no(self):
        prompts = []
        out_lines = []
        view = mock.Mock()
        view.step_out = lambda text="", end="\n", flush=False: out_lines.append(text + end)
        huge = "A" * 50000  # ~12,500 tokens > 4,096 window
        inputs = iter([huge, "n", "exit"])
        asyncio.run(agent_code.chat_loop(
            _Agent(prompts), "ws", False,
            input_fn=lambda _: next(inputs),
            memory_search=None,
            wiki_dir=None,
            view=view,
            steps={"window_of": lambda: (4096, "model")},
        ))
        self.assertEqual(prompts, [])
        joined = "".join(out_lines)
        self.assertIn("Over the 4,096 window", joined)
        self.assertIn("Not sent. Nothing was cut, and the model was not changed.", joined)

    def test_chat_loop_sends_oversize_prompt_on_yes(self):
        prompts = []
        view = mock.Mock()
        view.step_out = lambda *a, **kw: None
        huge = "A" * 50000
        inputs = iter([huge, "y", "exit"])
        asyncio.run(agent_code.chat_loop(
            _Agent(prompts), "ws", False,
            input_fn=lambda _: next(inputs),
            memory_search=None,
            wiki_dir=None,
            view=view,
            steps={"window_of": lambda: (4096, "model")},
        ))
        self.assertEqual(len(prompts), 1)
        self.assertTrue(prompts[0].startswith(huge))

    def test_run_one_shot_holds_oversize_prompt_on_no(self):
        prompts = []
        out_lines = []
        view = mock.Mock()
        view.step_out = lambda text="", end="\n", flush=False: out_lines.append(text + end)
        sdk = types.SimpleNamespace(
            Agent=lambda cfg: _Agent(prompts),
            LocalOpenAIAgentConfig=lambda **kw: kw,
            policy=types.SimpleNamespace(allow_all=lambda: "allow", confirm_run_command=lambda h=None: ["c"]),
            CapabilitiesConfig=lambda **kw: None,
        )
        huge = "Z" * 50000
        with mock.patch("agl.app.agent_code.os.makedirs"):
            asyncio.run(agent_code.run_one_shot(
                "http://127.0.0.1:11434/v1", "m", "ws", huge, False,
                sdk=sdk, memory_search=None, task_report=mock.Mock(), view=view,
                input_fn=lambda _: "n", window_of=lambda: (4096, "model"),
            ))
        self.assertEqual(prompts, [])
        self.assertIn("Over the 4,096 window", "".join(out_lines))


if __name__ == "__main__":
    unittest.main()
