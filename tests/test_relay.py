"""C2 relay: the trim and /api/show decisions, and one real round trip through the relay to a fake Ollama.

The fake Ollama is a local ThreadingHTTPServer on 127.0.0.1 with port 0, so nothing leaves this machine.
"""
import json
import random
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import relay  # noqa: E402
from agl.core import relay_trim  # noqa: E402
from agl.platform import http, relay_server  # noqa: E402


def msg(role, n, **extra):
    return {"role": role, "content": "x" * n, **extra}


def chat(*middle, tail=6):
    return {"model": "m", "stream": True, "tools": [{"type": "function", "function": {"name": "read"}}],
            "messages": [msg("system", 400), msg("user", 40)] + list(middle) + [msg("user", 40)] * tail}


class Trim(unittest.TestCase):
    def test_small_request_is_unchanged(self):
        body = chat(msg("assistant", 40))
        self.assertEqual(relay_trim.trim(body, 8192), (body, 0))

    def test_big_request_keeps_system_goal_tools_and_latest(self):
        body = chat(*[msg("assistant", 4000) for _ in range(10)])
        new, dropped = relay_trim.trim(body, 8192)
        self.assertGreater(dropped, 0)
        self.assertLessEqual(relay_trim.tokens(new), 8192 - relay_trim.RESERVE)
        self.assertEqual(new["messages"][:2], body["messages"][:2])
        self.assertEqual(new["messages"][-6:], body["messages"][-6:])
        self.assertEqual(new["tools"], body["tools"])
        self.assertIn(f"{dropped} earlier messages", new["messages"][2]["content"])

    def test_a_tool_result_goes_with_its_call(self):
        call = msg("assistant", 4000, tool_calls=[{"function": {"name": "read"}}])
        body = chat(call, msg("tool", 4000), call, msg("tool", 4000), msg("assistant", 10))
        new, dropped = relay_trim.trim(body, 6000)
        self.assertEqual(dropped % 2, 0)
        roles = [m["role"] for m in new["messages"]]
        for i, role in enumerate(roles):
            if role == "tool":
                self.assertIn(roles[i - 1], ("assistant", "tool"))

    def test_tail_never_starts_on_a_tool_result(self):
        body = {"messages": [msg("system", 10), msg("user", 10)] + [msg("assistant", 4000)] * 5
                + [msg("assistant", 10, tool_calls=[{}])] + [msg("tool", 10)] * 6}
        new, _ = relay_trim.trim(body, 4096)
        first_kept = new["messages"][3]
        self.assertNotEqual(first_kept["role"], "tool")

    def test_no_messages_is_left_alone(self):
        self.assertEqual(relay_trim.trim({"prompt": "x" * 90000}, 8192), ({"prompt": "x" * 90000}, 0))

    def test_a_tool_result_right_after_the_goal_stays_with_it(self):
        call = msg("assistant", 10, tool_calls=[{"function": {"name": "read"}}])
        body = {"messages": [msg("system", 10), call, msg("tool", 10)] + [msg("assistant", 4000)] * 5
                + [msg("user", 10)] * 6}
        new, dropped = relay_trim.trim(body, 4096)
        self.assertGreater(dropped, 0)
        self.assertEqual(new["messages"][:3], body["messages"][:3])

    def fits(self, new, window=8192):
        self.assertLessEqual(relay_trim.tokens(new), window - relay_trim.RESERVE)

    def test_head_plus_tail_over_the_limit_still_comes_out_under_it(self):
        body = chat(msg("assistant", 4000), tail=0)
        body["messages"] += [msg("user", 30000)] + [msg("assistant", 9000), msg("tool", 9000)] * 3
        new, dropped = relay_trim.trim(body, 8192)
        self.fits(new)
        self.assertGreater(dropped, 0)
        self.assertEqual(new["messages"][:2], body["messages"][:2])
        self.assertEqual(new["tools"], body["tools"])

    def test_no_middle_turns_and_too_big_is_shortened_not_passed_through(self):
        body = {"model": "m", "messages": [msg("system", 400), msg("user", 40000)]}
        new, dropped = relay_trim.trim(body, 8192)
        self.assertIsNot(new, body)
        self.assertEqual(dropped, 0)
        self.assertEqual(dropped.shortened, 1)
        self.fits(new)
        self.assertEqual([m["role"] for m in new["messages"]], ["system", "user", "system"])
        self.assertIn("shortened 1 long message", new["messages"][2]["content"])

    def test_the_goal_and_the_latest_user_message_survive_a_cut(self):
        goal = {"role": "user", "content": "GOAL " + "g" * 20000 + " GOAL-END"}
        last = {"role": "user", "content": "LAST " + "l" * 20000 + " LAST-END"}
        body = {"messages": [msg("system", 100), goal, msg("tool", 30000), last, msg("assistant", 30000)]}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        texts = [m["content"] for m in new["messages"] if m["role"] == "user"]
        self.assertEqual(len(texts), 2)
        self.assertTrue(texts[0].startswith("GOAL ") and texts[0].endswith("GOAL-END"))
        self.assertTrue(texts[1].startswith("LAST ") and texts[1].endswith("LAST-END"))

    def test_a_tool_result_is_cut_before_the_goal_and_the_latest_user_message(self):
        goal, last = msg("user", 3000), msg("user", 3000)
        call = msg("assistant", 10, tool_calls=[{"function": {"name": "read"}}])
        body = {"messages": [msg("system", 100), goal, call, msg("tool", 40000), last]}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        self.assertEqual(new["messages"][1], goal)
        self.assertEqual(new["messages"][-1], last)

    def test_the_latest_user_message_stays_when_it_sits_in_the_middle(self):
        last = {"role": "user", "content": "ask " + "q" * 50}
        turns = [msg("assistant", 5000)] * 12
        body = {"messages": [msg("system", 100), msg("user", 40), msg("assistant", 5000), last] + turns}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        self.assertIn(last, new["messages"])

    def test_a_cut_tool_result_keeps_its_call(self):
        call = msg("assistant", 10, tool_calls=[{"function": {"name": "read"}}])
        body = {"messages": [msg("system", 100), msg("user", 40), msg("assistant", 40),
                             msg("user", 40), call, msg("tool", 60000)]}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        roles = [m["role"] for m in new["messages"]]
        self.assertEqual(roles[-2:], ["assistant", "tool"])
        self.assertEqual(new["messages"][-2], call)

    def test_dropped_tail_turns_take_their_tool_results_along(self):
        call = msg("assistant", 9000, tool_calls=[{"function": {"name": "read"}}])
        body = {"messages": [msg("system", 100), msg("user", 40), call, msg("tool", 9000), call, msg("tool", 9000),
                             msg("user", 3000)]}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        roles = [m["role"] for m in new["messages"]]
        for i, role in enumerate(roles):
            if role == "tool":
                self.assertIn(roles[i - 1], ("assistant", "tool"))

    def test_parts_content_is_shortened_in_its_text_parts_only(self):
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
        body = {"messages": [msg("system", 100), msg("user", 40),
                             {"role": "user", "content": [{"type": "text", "text": "t" * 40000}, image]}]}
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        parts = new["messages"][-1]["content"]
        self.assertEqual(parts[1], image)
        self.assertLess(len(parts[0]["text"]), 40000)
        self.assertEqual(parts[0]["type"], "text")

    def test_code_and_json_count_more_tokens_than_four_characters_each(self):
        code = '{"a": [1, 2, 3], "b": {"c": "d"}}\n' * 100
        self.assertGreater(relay_trim.tokens(code), len(json.dumps(code)) // 4)

    def test_system_messages_and_tools_alone_over_the_limit_is_sent_cut_as_far_as_it_goes(self):
        body = chat(tail=0)
        body["messages"][0] = msg("system", 60000)
        new, _ = relay_trim.trim(body, 8192)
        self.assertEqual(new["messages"][0], body["messages"][0])
        self.assertEqual(new["tools"], body["tools"])
        self.assertIn("user", [m["role"] for m in new["messages"]])

    def test_random_requests_always_fit_and_keep_their_calls_the_goal_and_the_latest_user_message(self):
        rnd = random.Random(7)
        for trial in range(120):
            body = self.random_chat(rnd)
            window = rnd.choice((4096, 8192, 16384))
            new, _ = relay_trim.trim(body, window)
            if relay_trim.tokens(body) <= window - relay_trim.RESERVE:
                self.assertIs(new, body)
                continue
            self.fits(new, window)
            roles = [m["role"] for m in new["messages"]]
            self.assertTrue(all(roles[i - 1] in ("assistant", "tool") for i, r in enumerate(roles) if r == "tool"), trial)
            for wanted in (body["messages"][1], [m for m in body["messages"] if m["role"] == "user"][-1]):
                self.assertTrue(any(m["role"] == "user" and m["content"][:3] == wanted["content"][:3]
                                    for m in new["messages"]), trial)

    @staticmethod
    def random_chat(rnd):
        messages = [msg("system", rnd.randint(10, 600)), msg("user", rnd.randint(5, 30000))]
        for _ in range(rnd.randint(0, 25)):
            role = rnd.choice(("user", "assistant", "assistant", "tool"))
            if role == "tool" and messages[-1]["role"] not in ("assistant", "tool"):
                messages.append(msg("assistant", 5, tool_calls=[{}]))
            messages.append(msg(role, rnd.randint(1, 40000)))
        return {"messages": messages, "tools": [{"type": "function"}]}

    def test_a_big_tool_call_argument_after_the_latest_user_message_is_cut_keeping_name_and_id(self):
        args = "S" * 100 + "m" * 50000 + "E" * 100
        call = msg("assistant", 5, tool_calls=[{"id": "c1", "function": {"name": "write_file", "arguments": args}}])
        body = chat(msg("user", 40), call, msg("tool", 20), tail=0)
        new, cut = relay_trim.trim(body, 8192)
        self.fits(new)
        sent = next(m for m in new["messages"] if m.get("tool_calls"))
        self.assertEqual(sent["tool_calls"][0]["id"], "c1")
        self.assertEqual(sent["tool_calls"][0]["function"]["name"], "write_file")
        got = sent["tool_calls"][0]["function"]["arguments"]
        self.assertTrue(got.startswith("S" * 100) and got.endswith("E" * 100))
        self.assertIn("cut by the relay", got)
        self.assertEqual(new["messages"][new["messages"].index(sent) + 1]["role"], "tool")
        self.assertGreater(cut.shortened, 0)

    def test_cut_json_arguments_are_still_json_so_ollama_accepts_them(self):
        # Ollama answers 400 "invalid tool call arguments" to anything it cannot parse (issue 385)
        args = json.dumps({"path": "index.html", "content": "<p>\n" * 20000, "edits": [{"new": "y" * 20000}], "n": 3})
        call = msg("assistant", 5, tool_calls=[{"id": "c1", "function": {"name": "write_to_file", "arguments": args}}])
        for window in (4096, 8192, 16384):
            new, cut = relay_trim.trim(chat(msg("user", 40), call, msg("tool", 20), tail=0), window)
            self.fits(new, window)
            got = json.loads(next(m for m in new["messages"] if m.get("tool_calls"))["tool_calls"][0]["function"]["arguments"])
            self.assertEqual((got["path"], got["n"]), ("index.html", 3))
            self.assertIn("cut by the relay", got["content"])
            self.assertGreater(cut.shortened, 0)

    def test_an_ollama_object_argument_is_cut_and_stays_an_object(self):
        args = {"path": "a.py", "content": "c" * 50000}
        call = msg("assistant", 5, tool_calls=[{"function": {"name": "write_file", "arguments": args}}])
        small = msg("assistant", 5, tool_calls=[{"function": {"name": "read", "arguments": {"path": "a.py"}}}])
        body = chat(msg("user", 40), small, msg("tool", 20), call, msg("tool", 20), tail=0)
        new, _ = relay_trim.trim(body, 8192)
        self.fits(new)
        calls = [m["tool_calls"][0]["function"] for m in new["messages"] if m.get("tool_calls")]
        big = next(f for f in calls if f["name"] == "write_file")
        self.assertEqual(big["arguments"]["path"], "a.py")  # /api/chat refuses a string here (issue 385)
        self.assertIn("cut by the relay", big["arguments"]["content"])
        self.assertEqual(next(f for f in calls if f["name"] == "read")["arguments"], {"path": "a.py"})

    def test_old_images_become_a_marker_and_the_latest_user_message_keeps_its_images(self):
        old = {"role": "user", "content": "look", "images": ["A" * 30000]}
        listed = {"role": "user", "content": [{"type": "text", "text": "see"},
                                              {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "B" * 30000}}]}
        latest = {"role": "user", "content": "now", "images": ["tiny"]}
        body = {"messages": [msg("system", 100), old, listed, msg("assistant", 20), latest]}
        new, cut = relay_trim.trim(body, 8192)
        self.fits(new)
        text = json.dumps(new)
        self.assertNotIn("AAAA", text)
        self.assertNotIn("BBBB", text)
        self.assertIn(relay_trim.IMAGE_MARK, new["messages"][1]["content"])
        self.assertNotIn("images", new["messages"][1])
        self.assertIn({"type": "text", "text": relay_trim.IMAGE_MARK}, new["messages"][3]["content"])  # [2] is the relay note
        self.assertEqual(new["messages"][-1], latest)
        self.assertGreater(cut.shortened, 0)

    def test_the_latest_user_message_alone_over_the_limit_is_cut_last_and_the_log_says_so(self):
        body = {"messages": [msg("system", 100), msg("user", 40), msg("assistant", 20), msg("user", 60000)]}
        new, cut = relay_trim.trim(body, 8192)
        self.fits(new)
        self.assertTrue(cut.last)
        self.assertIn("latest user message", relay_trim.describe(cut, cut.shortened, cut.last))
        self.assertIn("latest user message", new["messages"][2]["content"])
        self.assertIn("cut by the relay", new["messages"][-1]["content"])
        self.assertEqual(new["messages"][1], body["messages"][1])
        self.assertFalse(relay_trim.trim(chat(msg("assistant", 9000)), 8192)[1].last)

    def test_never_refuses_for_size_and_an_odd_role_does_not_crash(self):
        huge = {"role": ["odd"], "content": "o" * 50000}
        call = msg("assistant", 5, tool_calls=[{"function": {"name": "w", "arguments": "a" * 50000}}])
        images = {"role": "user", "content": "see", "images": ["I" * 50000] * 3}
        body = {"tools": [{"type": "function"}], "messages": [msg("system", 300), msg("user", 60000), huge, call,
                                                              msg("tool", 50000), images]}
        for window in (4096, 8192, 32768):
            new, cut = relay_trim.trim(body, window)
            self.fits(new, window)
            self.assertIsNot(new, body)
            self.assertEqual(new["messages"][-1]["role"], "user")

    def test_loopback_host_names(self):
        for ok in ("localhost", "LOCALHOST:11435", "127.0.0.1:11435", "[::1]:11435", "::1"):
            self.assertTrue(relay_trim.loopback_host(ok), ok)
        for bad in ("evil.example:11435", "127.0.0.1.evil.example", "", None, "[::2]:1"):
            self.assertFalse(relay_trim.loopback_host(bad), bad)

    def test_patch_show_caps_context_length(self):
        reply = {"model_info": {"qwen2.context_length": 32768, "qwen2.embedding_length": 5120}}
        got = relay_trim.patch_show(reply, 8192)["model_info"]
        self.assertEqual(got, {"qwen2.context_length": 8192, "qwen2.embedding_length": 5120})
        self.assertEqual(relay_trim.patch_show({"x": 1}, 8192), {"x": 1})


class FakeOllama(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.seen.append((self.path, body))
        if self.path == "/api/show":
            payload = json.dumps({"model_info": {"llama.context_length": 131072}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for part in ({"message": {"content": "he"}}, {"message": {"tool_calls": [{"function": {"name": "read"}}]}},
                     {"done": True}):
            self.wfile.write((json.dumps(part) + "\n").encode())
            self.wfile.flush()


class RoundTrip(unittest.TestCase):
    def setUp(self):
        FakeOllama.seen = []
        self.ollama = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.ollama.serve_forever, daemon=True).start()
        self.addCleanup(self.ollama.server_close)
        self.addCleanup(self.ollama.shutdown)
        self.logs = []
        self.relay, _ = relay_server.serve(0, f"http://127.0.0.1:{self.ollama.server_port}", 8192,
                                        trim=relay_trim.trim, patch_show=relay_trim.patch_show,
                                        chat_paths=relay_trim.CHAT_PATHS, loopback_host=relay_trim.loopback_host,
                                        log=self.logs.append)
        self.addCleanup(self.relay.server_close)
        self.addCleanup(self.relay.shutdown)
        self.base = f"http://127.0.0.1:{self.relay.server_port}"

    def post(self, path, body):
        with http.open_url(self.base + path, timeout=10, method="POST", data=json.dumps(body).encode(),
                           headers={"Content-Type": "application/json"}) as resp:
            return resp.status, resp.read().decode()

    def test_binds_loopback_only(self):
        self.assertEqual(self.relay.server_address[0], "127.0.0.1")

    def test_big_chat_is_trimmed_and_the_stream_passes_through(self):
        status, text = self.post("/api/chat", chat(*[msg("assistant", 4000) for _ in range(10)]))
        self.assertEqual(status, 200)
        lines = [json.loads(x) for x in text.splitlines()]
        self.assertEqual(lines[1]["message"]["tool_calls"][0]["function"]["name"], "read")
        self.assertTrue(lines[-1]["done"])
        sent = FakeOllama.seen[-1][1]
        self.assertLessEqual(relay_trim.tokens(sent), 8192 - relay_trim.RESERVE)
        self.assertTrue(any("trimmed" in line for line in self.logs))

    def test_a_chat_that_was_only_shortened_is_forwarded_shortened(self):
        body = {"model": "m", "messages": [msg("system", 400), msg("user", 60000)]}
        self.post("/api/chat", body)
        sent = FakeOllama.seen[-1][1]
        self.assertNotEqual(sent, body)
        self.assertLessEqual(relay_trim.tokens(sent), 8192 - relay_trim.RESERVE)
        self.assertTrue(any("trimmed" in line and "shortened 1 long message" in line for line in self.logs))

    def test_small_chat_reaches_ollama_byte_for_byte(self):
        body = chat(msg("assistant", 40))
        self.post("/api/chat", body)
        self.assertEqual(FakeOllama.seen[-1][1], body)

    def test_a_chunked_request_is_refused_not_emptied(self):
        conn = HTTPConnection("127.0.0.1", self.relay.server_port, timeout=10)
        self.addCleanup(conn.close)
        conn.putrequest("POST", "/api/chat")
        conn.putheader("Transfer-Encoding", "chunked")
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 411)
        self.assertEqual(FakeOllama.seen, [])

    def test_a_request_for_another_host_is_refused(self):
        conn = HTTPConnection("127.0.0.1", self.relay.server_port, timeout=10)
        self.addCleanup(conn.close)
        conn.request("GET", "/api/tags", headers={"Host": "rebind.example:11435"})
        self.assertEqual(conn.getresponse().status, 403)
        self.assertEqual(FakeOllama.seen, [])

    def test_show_reports_the_real_window(self):
        status, text = self.post("/api/show", {"model": "m"})
        self.assertEqual((status, json.loads(text)["model_info"]["llama.context_length"]), (200, 8192))


class Cli(unittest.TestCase):
    def test_tiny_window_is_refused(self):
        lines = []
        self.assertEqual(relay.main(["--window", "512"], out=lines.append), 2)

    def test_starts_says_nothing_changed_and_stops(self):
        lines = []
        self.assertEqual(relay.main(["--port", "0", "--upstream", "http://127.0.0.1:9"], out=lines.append,
                                    wait=lambda: None), 0)
        self.assertIn("Nothing was changed", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
