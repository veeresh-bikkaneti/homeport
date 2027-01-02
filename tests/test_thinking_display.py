"""Tests for #285: showing model thinking in Home Chat and the shell without sending it back in history."""
import asyncio
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from agl.app import agent as shell_agent
from agl.app import agent_code, home_chat as chat_app, home_chat_http, step_shell
from agl.core import home_chat as core

WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"


class _FakeStore:
    def __init__(self):
        self.saved = []
        self.history_rows = []

    def get(self, pid):
        return {"id": pid, "name": "Test", "system_prompt": "", "model": "nanbeige"}

    def generation(self, pid):
        return 1

    def answering(self, persona):
        return persona

    def active_chat(self, pid, chat_id=None, make=False):
        return 1

    def recall_rows(self, persona_id, message, floor, chat_id=None):
        return self.history(persona_id)

    def history(self, pid, chat_id=None):
        return list(self.history_rows)

    def facts(self, pid):
        return []

    def append_exchange(self, pid, user, reply, gen, chat_id=None):
        self.saved.append((pid, user, reply, gen))
        self.history_rows.append({"role": "user", "content": user})
        self.history_rows.append({"role": "assistant", "content": reply})


class HomeChatThinkingTests(unittest.TestCase):
    def test_extract_reply_reads_thinking_reasoning_and_reasoning_content(self):
        # Real recorded Ollama /v1/chat/completions shape from nanbeige4.1-3b-gguf:q4_k_m
        sample = {"choices": [{"message": {"role": "assistant", "content": "42", "reasoning": "17+25 = 42."}}]}
        self.assertEqual(core.extract_reply(sample), ("42", "17+25 = 42."))
        sample2 = {"choices": [{"message": {"role": "assistant", "content": "ok", "thinking": "step 1"}}]}
        self.assertEqual(core.extract_reply(sample2), ("ok", "step 1"))
        sample3 = {"choices": [{"message": {"role": "assistant", "content": "ok", "reasoning_content": "hmm"}}]}
        self.assertEqual(core.extract_reply(sample3), ("ok", "hmm"))

    def test_http_returns_thinking_and_history_never_stores_or_replays_it(self):
        store = _FakeStore()
        seen_requests = []

        def model_call(req):
            seen_requests.append(req)
            return core.ModelReply("42", "We compute 17+25=42.")

        status, body = home_chat_http.handle(
            "POST", "/api/chat",
            json.dumps({"persona_id": "p1", "message": "17+25?"}).encode("utf-8"),
            store=store, model_call=model_call,
        )
        self.assertEqual(status, 200)
        self.assertEqual((body["reply"], body["thinking"]), ("42", "We compute 17+25=42."))
        self.assertLessEqual(set(body), {"reply", "thinking", "answering", "carried", "chat_id", "request_id"})
        self.assertEqual(store.saved[0][2], "42")
        # Second turn: history sent back must NOT contain thinking text
        chat_app.chat(store, model_call, "p1", "thanks")
        self.assertNotIn("We compute", json.dumps(seen_requests[1]))

    def test_home_chat_ui_renders_folded_details_as_plain_text(self):
        js = (WEB / "components" / "home-chat.js").read_text(encoding="utf-8")
        self.assertIn('el("details", "chat-thought")', js)
        self.assertIn('el("pre", "chat-thought-text", thought)', js)
        self.assertIn('data.thinking || ""', js)
        self.assertNotIn("innerHTML", js)


class ShellThinkingTests(unittest.TestCase):
    def test_show_thinking_env_toggle(self):
        self.assertTrue(step_shell.show_thinking_enabled({}))
        self.assertTrue(step_shell.show_thinking_enabled({"AGL_SHOW_THINKING": "1"}))
        for val in ("0", "false", "no", "off", "FALSE"):
            self.assertFalse(step_shell.show_thinking_enabled({"AGL_SHOW_THINKING": val}))

    def test_format_thinking_block_caps_and_respects_no_color(self):
        long_text = "\n".join(f"line {i}" for i in range(20))
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            block = step_shell.format_thinking_block(long_text)
        self.assertTrue(block.startswith("Thinking:\n"))
        self.assertNotIn("\x1b[2m", block)
        self.assertIn("  ...", block)
        self.assertNotIn("line 19", block)

    def test_think_stream_splitter_handles_split_tags(self):
        splitter = step_shell.ThinkStreamSplitter()
        out_t, out_a = [], []
        for piece in ["<thi", "nk>plan", " step</th", "ink>42"]:
            t, a = splitter.feed(piece)
            out_t.append(t)
            out_a.append(a)
        t, a = splitter.flush()
        out_t.append(t)
        out_a.append(a)
        self.assertEqual("".join(out_t), "plan step")
        self.assertEqual("".join(out_a), "42")

    def test_agent_stream_reply_shows_thinking_and_excludes_from_history(self):
        async def stream():
            yield "<think>17+25=42</think>42"

        class _A:
            async def chat(self, prompt):
                return stream()

        out_parts = []
        with mock.patch.dict(os.environ, {"NO_COLOR": "1", "AGL_SHOW_THINKING": "1"}):
            reply = asyncio.run(shell_agent._stream_reply(
                _A(), "17+25?", "m",
                out=lambda text="", end="\n", flush=False: out_parts.append(text + end),
            ))
        self.assertEqual(reply, "42")
        self.assertIn("Thinking:\n  17+25=42", "".join(out_parts))

        out_hidden = []
        with mock.patch.dict(os.environ, {"AGL_SHOW_THINKING": "0"}):
            reply2 = asyncio.run(shell_agent._stream_reply(
                _A(), "17+25?", "m",
                out=lambda text="", end="\n", flush=False: out_hidden.append(text + end),
            ))
        self.assertEqual(reply2, "42")
        self.assertNotIn("Thinking:", "".join(out_hidden))

    def test_agent_code_execute_task_shows_thinking_block(self):
        async def stream():
            yield "<think>checking</think>done"

        class _A:
            async def chat(self, prompt):
                return stream()

        view = mock.Mock()
        with mock.patch.dict(os.environ, {"NO_COLOR": "1", "AGL_SHOW_THINKING": "1"}):
            reply = asyncio.run(agent_code.execute_task(
                _A(), "hi", "ws", with_memory=False, memory_search=None, view=view,
            ))
        self.assertEqual(reply, "done")
        view.thinking_block.assert_called_once()
        self.assertIn("checking", view.thinking_block.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
