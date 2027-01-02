""""Show everything": the exact request and the real error are held in memory and go nowhere else."""

import contextlib
import io
import json
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agl.app import homeport_serve
from agl.core import homeport_view, redesign_seams, relay_trim, telemetry
from agl.platform import homeport_log, homeport_server, relay_server

PROMPT, FAULT = "canary-prompt-7f3a", "canary-error-91bd"
HOST = "127.0.0.1:11436"


class Stub(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        Stub.seen.append(body)
        fail = b"explode" in body
        reply = json.dumps({"error": FAULT} if fail else {"done": True, "eval_count": 3}).encode()
        self.send_response(400 if fail else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


class Captured(unittest.TestCase):
    def setUp(self):
        session = redesign_seams.Session()
        patch = mock.patch.object(redesign_seams, "SESSION", session)
        patch.start()
        self.addCleanup(patch.stop)
        self.session = session
        Stub.seen = []
        stub = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        self.addCleanup(stub.server_close)
        self.addCleanup(stub.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.rows, self.printed = [], []
        done = threading.Semaphore(0)

        def append(row):
            self.rows.append(homeport_log.append(row, self.folder / "log"))
            return self.rows[-1]

        tracker = types.SimpleNamespace(started=lambda meta: None, finished=lambda meta, row: done.release())
        on_request, on_done = homeport_serve.hooks(tracker, append)
        self.done = done
        server, port = relay_server.serve(
            0, f"http://127.0.0.1:{stub.server_address[1]}", 0, trim=lambda body, window: (body, 0),
            patch_show=relay_trim.patch_show, chat_paths=relay_trim.CHAT_PATHS, loopback_host=relay_trim.loopback_host,
            log=self.printed.append, on_request=on_request, on_done=on_done, on_sent=homeport_serve.capture)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{port}/api/chat"

    def send(self, text, agent="aider/1.0"):
        body = json.dumps({"model": "m:1", "messages": [{"role": "user", "content": text}]}).encode()
        request = urllib.request.Request(self.url, data=body, headers={"User-Agent": agent, "Content-Type": "application/json"})
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.suppress(urllib.error.HTTPError):
            urllib.request.urlopen(request, timeout=10).read()
        self.assertTrue(self.done.acquire(timeout=10))
        self.printed.append(err.getvalue())

    def test_home_chat_is_held_exactly_as_sent(self):
        self.send(PROMPT, "homeport-home-chat")
        row = self.rows[-1]
        self.assertEqual(row["agent"], "home-chat")
        self.assertEqual((row["notes_tokens"], row["chat_tokens"]), (0, len(PROMPT) // 4))
        self.assertEqual(self.session.exact(row["id"])["request"], Stub.seen[-1])

    def test_agent_requests_are_not_held_until_asked_and_are_dropped_when_switched_off(self):
        self.send(PROMPT)
        self.assertEqual(self.session.held_ids(), [])
        self.session.set_agent_capture(True)
        self.send(PROMPT)
        self.assertEqual(len(self.session.held_ids()), 1)
        self.session.set_agent_capture(False)
        self.assertEqual(self.session.held_ids(), [])

    def test_neither_the_prompt_nor_the_error_text_leaks(self):
        self.session.set_agent_capture(True)
        self.send(PROMPT + " explode")
        row = self.rows[-1]
        self.assertEqual(row["status"], "Error")
        self.assertEqual(self.session.error(row["id"]), FAULT)
        snap = {"state": "IDLE", "requests": self.rows, "held": self.session.held_ids(),
                "errored": self.session.error_ids(), "record_text": True}
        view = homeport_view.build(snap)
        written = "".join(p.read_text(encoding="utf-8") for p in self.folder.rglob("*") if p.is_file())
        everything = json.dumps([view, snap, telemetry.build(snap), self.printed]) + written
        self.assertNotIn(PROMPT, everything)
        self.assertNotIn(FAULT, everything)
        self.assertTrue(view["screens"]["monitor"]["requests"][0]["has_exact"])
        self.assertTrue(view["screens"]["monitor"]["requests"][0]["has_error_text"])
        new = {key: view["screens"]["monitor"]["requests"][0][key]
               for key in ("first_word", "load", "settings", "split", "speed_note", "context_note")}
        self.assertEqual(set(new), {"first_word", "load", "settings", "split", "speed_note", "context_note"})
        spilled = json.dumps([new, view["screens"]["monitor"]["spill"], view["live"]["note"]])
        self.assertNotIn(PROMPT, spilled)
        self.assertNotIn(FAULT, spilled)

    def test_the_settings_the_request_sent_are_kept_as_numbers_and_the_row_has_no_text(self):
        body = json.dumps({"model": "m:1", "messages": [{"role": "user", "content": PROMPT}],
                           "options": {"temperature": 0.3, "num_ctx": 4096, "stop": ["x"]}}).encode()
        request = urllib.request.Request(self.url, data=body, headers={"User-Agent": "aider/1.0",
                                                                       "Content-Type": "application/json"})
        urllib.request.urlopen(request, timeout=10).read()
        self.assertTrue(self.done.acquire(timeout=10))
        row = self.rows[-1]
        self.assertEqual(row["temperature"], 0.3)
        self.assertEqual(row["num_ctx"], 4096)
        self.assertNotIn("top_p", row)
        self.assertGreaterEqual(row["first_word_s"], 0)
        self.assertNotIn(PROMPT, json.dumps(row))

    def test_rows_from_an_earlier_run_offer_nothing_to_show(self):
        view = homeport_view.build({"requests": [{"model": "m:1", "status": "Done", "id": "old"}]})
        self.assertFalse(view["screens"]["monitor"]["requests"][0]["has_exact"])

    def test_only_the_last_twenty_are_kept(self):
        for number in range(25):
            self.session.record(str(number), redesign_seams.HOME_CHAT, b"{}")
        self.assertEqual(self.session.held_ids(), [str(n) for n in range(5, 25)])


class Limits(unittest.TestCase):
    def test_a_big_request_keeps_its_first_megabyte_and_says_it_was_cut(self):
        session = redesign_seams.Session()
        session.record("big", redesign_seams.HOME_CHAT, b"a" * redesign_seams.ENTRY_LIMIT + b"tail")
        held = session.exact("big")["request"]
        self.assertEqual(held, b"a" * redesign_seams.ENTRY_LIMIT + redesign_seams.CUT_MARKER)
        self.assertIn(b"cut at 1 MB", held)

    def test_a_request_of_exactly_one_megabyte_is_not_marked(self):
        session = redesign_seams.Session()
        session.record("fits", redesign_seams.HOME_CHAT, b"a" * redesign_seams.ENTRY_LIMIT)
        self.assertEqual(len(session.exact("fits")["request"]), 1024 * 1024)

    def test_all_requests_together_stay_under_eight_megabytes_and_the_oldest_go_first(self):
        session = redesign_seams.Session()
        for number in range(12):
            session.record(str(number), redesign_seams.HOME_CHAT, b"a" * redesign_seams.ENTRY_LIMIT)
        self.assertEqual(session.held_ids(), [str(n) for n in range(4, 12)])
        session.record("big", redesign_seams.HOME_CHAT, b"b" * (redesign_seams.ENTRY_LIMIT + 1))
        total = sum(len(session.exact(i)["request"]) for i in session.held_ids())
        self.assertLessEqual(total, 8 * 1024 * 1024)
        self.assertEqual(session.held_ids()[-1], "big")


class AgentErrors(unittest.TestCase):
    def setUp(self):
        self.session = redesign_seams.Session()
        patch = mock.patch.object(redesign_seams, "SESSION", self.session)
        patch.start()
        self.addCleanup(patch.stop)

    def upstream_error(self, request_id, agent="aider"):
        homeport_serve._keep_error({"id": request_id, "agent": agent, "http_status": 400}, {"error": FAULT})

    def test_with_capture_off_only_the_status_is_held_for_an_agent(self):
        self.upstream_error("a")
        self.assertEqual(self.session.error("a"), "The model service answered HTTP 400.")

    def test_with_capture_on_the_real_error_is_held_until_it_is_switched_off(self):
        self.session.set_agent_capture(True)
        self.upstream_error("a")
        self.upstream_error("h", agent="home-chat")
        self.assertEqual(self.session.error("a"), FAULT)
        self.session.set_agent_capture(False)
        self.assertEqual(self.session.error("a"), "The model service answered HTTP 400.")
        self.assertEqual(self.session.error("h"), FAULT)


class Routes(unittest.TestCase):
    def setUp(self):
        session = redesign_seams.Session()
        patch = mock.patch.object(redesign_seams, "SESSION", session)
        patch.start()
        self.addCleanup(patch.stop)
        self.session = session
        session.record("a1", redesign_seams.HOME_CHAT, b'{"q": 1}')

    def call(self, method, path, body=b"", **headers):
        status, _, payload = homeport_server.route(
            method, path, HOST, headers, body, handlers={"exact": homeport_serve.exact}, assets={}, token="t",
            loopback_host=relay_trim.loopback_host)
        return status, payload

    def test_reading_needs_the_token_and_this_origin(self):
        self.assertEqual(self.call("GET", "/api/exact/a1")[0], 403)
        self.assertEqual(self.call("GET", "/api/exact/a1", **{"X-Homeport-Token": "t", "Origin": "http://x.test"})[0], 403)
        status, payload = self.call("GET", "/api/exact/a1", **{"X-Homeport-Token": "t"})
        self.assertEqual((status, json.loads(payload)["request"]), (200, '{"q": 1}'))
        self.assertEqual(self.call("GET", "/api/exact/zz", **{"X-Homeport-Token": "t"})[0], 404)

    def test_the_switch_needs_a_json_post_from_this_page_and_a_real_boolean(self):
        good = {"X-Homeport-Token": "t", "Origin": f"http://{HOST}", "Content-Type": "application/json"}
        self.assertEqual(self.call("POST", "/api/exact", b'{"agents": true}', **{"X-Homeport-Token": "t"})[0], 403)
        self.assertEqual(self.call("POST", "/api/exact", b'{"agents": "yes"}', **good)[0], 400)
        self.assertEqual(self.call("POST", "/api/exact", b'{"agents": true}', **good)[0], 200)
        self.assertTrue(self.session.agent_capture())


if __name__ == "__main__":
    unittest.main()
