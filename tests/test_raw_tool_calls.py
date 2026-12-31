"""Raw tool-call text in three shapes (bare JSON, fenced JSON, <tool_call> JSON) and the demo hint.

The detector stays strict on purpose: a reply counts only when it is exactly one tool call and nothing else.
"""
import asyncio
import asyncio
import json
import os
import unittest
from types import SimpleNamespace

from agl.app import agent

WRITE = {"name": "write_to_file", "arguments": {"TargetFile": "index.html", "Overwrite": True}}
WRITE_JSON = json.dumps(WRITE)


def _fence(body, lang=""):
    return f"```{lang}\n{body}\n```"


def _tag(body):
    return f"<tool_call>{body}</tool_call>"


class RawCallPositiveForms(unittest.TestCase):
    def test_bare_json_with_surrounding_whitespace(self):
        self.assertEqual(agent.raw_tool_call_name(f"\n  {WRITE_JSON}\n\t"), "write_to_file")

    def test_bare_fence_is_detected(self):
        self.assertEqual(agent.raw_tool_call_name(_fence(WRITE_JSON)), "write_to_file")

    def test_json_fence_is_detected(self):
        self.assertEqual(agent.raw_tool_call_name(_fence(WRITE_JSON, "json")), "write_to_file")

    def test_fence_with_surrounding_whitespace_is_detected(self):
        self.assertEqual(agent.raw_tool_call_name(f"  \n\n{_fence(WRITE_JSON, 'json')}\n\n  "), "write_to_file")

    def test_fence_whose_json_body_contains_backticks_is_detected(self):
        # A realistic HTML write: the page itself has a code fence inside a JSON string.
        call = {"name": "write_to_file", "arguments": {"CodeContent": "<pre>```js\nlet x = 1;\n```</pre>"}}
        self.assertEqual(agent.raw_tool_call_name(_fence(json.dumps(call), "json")), "write_to_file")

    def test_tool_call_tags_are_detected(self):
        self.assertEqual(agent.raw_tool_call_name(_tag(WRITE_JSON)), "write_to_file")

    def test_tool_call_tags_with_whitespace_inside_and_out(self):
        text = f"\n  <tool_call>\n{WRITE_JSON}\n</tool_call>  \n"
        self.assertEqual(agent.raw_tool_call_name(text), "write_to_file")

    def test_send_message_in_a_fence_is_detected(self):
        text = _fence('{"name": "send_message", "arguments": {}}', "json")
        self.assertEqual(agent.raw_tool_call_name(text), "send_message")


class RawCallNegatives(unittest.TestCase):
    def test_prose_then_json_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"Sure, here you go: {WRITE_JSON}"))

    def test_json_then_sentence_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"{WRITE_JSON}\nLet me know if you need more."))

    def test_fence_with_prose_before_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"I will write it now.\n{_fence(WRITE_JSON, 'json')}"))

    def test_fence_with_prose_after_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"{_fence(WRITE_JSON, 'json')}\nDone!"))

    def test_fence_with_prose_inside_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(_fence(f"Here: {WRITE_JSON}", "json")))

    def test_tags_with_prose_inside_are_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(_tag(f"Sure {WRITE_JSON}")))

    def test_tags_with_prose_outside_are_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"Calling now. {_tag(WRITE_JSON)}"))

    def test_two_bare_tool_calls_are_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(WRITE_JSON + WRITE_JSON))

    def test_two_fenced_tool_calls_are_not_detected(self):
        text = _fence(WRITE_JSON, "json") + "\n" + _fence(WRITE_JSON, "json")
        self.assertIsNone(agent.raw_tool_call_name(text))

    def test_two_tagged_tool_calls_are_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(_tag(WRITE_JSON) + _tag(WRITE_JSON)))

    def test_unknown_tool_name_is_not_detected_in_any_form(self):
        call = '{"name": "banana", "arguments": {}}'
        for text in (call, _fence(call, "json"), _tag(call)):
            self.assertIsNone(agent.raw_tool_call_name(text), text)

    def test_malformed_json_is_not_detected_in_any_form(self):
        broken = '{"name": "write_to_file", "arguments": {'
        for text in (broken, _fence(broken, "json"), _tag(broken)):
            self.assertIsNone(agent.raw_tool_call_name(text), text)

    def test_json_array_is_not_detected(self):
        self.assertIsNone(agent.raw_tool_call_name(f"[{WRITE_JSON}]"))

    def test_non_string_name_is_not_detected_and_does_not_raise(self):
        for name in ([], ["write_to_file"], {"x": 1}, None, 3):
            text = json.dumps({"name": name, "arguments": {}})
            self.assertIsNone(agent.raw_tool_call_name(text), text)

    def test_empty_and_none_input_return_none(self):
        for text in ("", "   \n", None):
            self.assertIsNone(agent.raw_tool_call_name(text), repr(text))


class _FakeTaskReport:
    """Stands in for the task report: `written` decides whether the demo page counts as written."""

    def __init__(self, written):
        self.written = written

    def set_aside(self, path):
        pass

    def snapshot(self, workspace_dir):
        return {}

    def summarize(self, before, after):
        return (["index.html"], []) if self.written else ([], [])

    def demo_page_ok(self, path):
        return self.written


class _FakeAgent:
    """agent.chat(prompt) returns an async iterable of the given chunks, like the SDK does."""

    def __init__(self, chunks):
        self.chunks = chunks

    async def chat(self, prompt):
        async def stream():
            for chunk in self.chunks:
                yield chunk
        return stream()


def _run_fake_demo(chunks, *, written, model):
    buf = []

    def out(text="", end="\n", flush=False):
        buf.append(str(text) + end)

    ports = SimpleNamespace(path_join=os.path.join, task_report=_FakeTaskReport(written))
    asyncio.run(agent._run_demo(_FakeAgent(chunks), "ws", ports=ports, out=out, model=model))
    return "".join(buf)


class RawCallDemoHint(unittest.TestCase):
    MODEL = "qwen2.5-coder:14b-ctx32k"

    def test_fenced_raw_call_without_a_written_page_prints_the_probe_hint(self):
        output = _run_fake_demo([_fence(WRITE_JSON, "json")], written=False, model=self.MODEL)
        self.assertIn("--probe", output)
        self.assertIn(f"--probe {self.MODEL}", output)
        self.assertLess(output.index("did not write"), output.index("--probe"))

    def test_raw_call_split_across_chunks_still_prints_the_hint(self):
        chunks = ["```json\n", WRITE_JSON[:20], WRITE_JSON[20:], "\n```"]
        output = _run_fake_demo(chunks, written=False, model=self.MODEL)
        self.assertIn("--probe", output)

    def test_successful_demo_prints_no_hint_even_if_the_reply_was_raw_text(self):
        output = _run_fake_demo([_fence(WRITE_JSON, "json")], written=True, model=self.MODEL)
        self.assertIn("Demonstration complete", output)
        self.assertNotIn("--probe", output)

    def test_plain_prose_non_writing_demo_prints_no_hint(self):
        output = _run_fake_demo(["I cannot write files right now."], written=False, model=self.MODEL)
        self.assertIn("did not write", output)
        self.assertNotIn("--probe", output)


# The five replies seen in gate #316 (#407): a tool's bare arguments plus the two fields the SDK adds, and no name.
def _bare(**args):
    return json.dumps({**args, "toolAction": "Working", "toolSummary": "Work"})


BARE_RUN = _bare(CommandLine="dir", Cwd="C:\\w")
BARE_VIEW = _bare(AbsolutePath="C:\\w\\a.py", StartLine=1, EndLine=200)
BARE_WRITE = _bare(TargetFile="C:\\w\\a.py", CodeContent="x", Overwrite=True)


class BareArgumentCalls(unittest.TestCase):
    def test_each_observed_shape_is_detected(self):
        for text, name in ((BARE_RUN, "run_command"), (BARE_VIEW, "view_file"), (BARE_WRITE, "write_to_file")):
            self.assertEqual(agent.raw_tool_call_name(text), name)

    def test_prose_around_it_or_one_marker_alone_stays_silent(self):
        self.assertIsNone(agent.raw_tool_call_name(f"Like this: {BARE_RUN}"))
        self.assertIsNone(agent.raw_tool_call_name('{"toolAction": "x", "CommandLine": "dir"}'))


class _Replies:
    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    async def chat(self, prompt):
        self.prompts.append(prompt)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]

        async def chunks():
            yield reply

        return chunks()


class ReAskTests(unittest.TestCase):
    def turn(self, *replies):
        model, said, failed = _Replies(*replies), [], []

        def typed(prompt=""):
            return ""

        typed.failed = lambda: failed.append(1)
        steps_kw = {"out": lambda *a, **k: said.append(" ".join(map(str, a))), "input_fn": typed}
        asyncio.run(agent._send_turn(model, "rename it", "m", steps_kw, window=None, fixed=None, history=0))
        return model.prompts, "\n".join(said), failed

    def test_a_call_written_as_text_is_asked_for_again(self):
        prompts, said, failed = self.turn(BARE_VIEW, "Done.")
        self.assertEqual(len(prompts), 2)
        self.assertIn("nothing ran", prompts[1])
        self.assertIn("Asking again (1 of 2)", said)
        self.assertNotIn("--probe", said)
        self.assertEqual(failed, [])

    def test_after_two_re_asks_it_says_nothing_ran_and_counts_a_failed_turn(self):
        prompts, said, failed = self.turn(BARE_WRITE)
        self.assertEqual(len(prompts), 3)
        self.assertIn("plain-text write_to_file call, so nothing ran", said)
        self.assertEqual(failed, [1])

    def test_an_ordinary_reply_is_sent_once(self):
        prompts, said, failed = self.turn("Done.")
        self.assertEqual((len(prompts), failed), (1, []))


if __name__ == "__main__":
    unittest.main()
