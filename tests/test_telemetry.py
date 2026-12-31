import json
import unittest

from agl.core import telemetry
from agl.platform import homeport_server as server

HOST = "127.0.0.1:8765"


def call(path, headers=None, handlers=None, method="GET"):
    return server.route(method, path, HOST, headers or {}, None, assets={}, token="tok", loopback_host=lambda h: True,
                        handlers=handlers or {"view": lambda: {"refresh_s": 2, "n": 1},
                                              "telemetry": lambda: telemetry.build({"state": "IDLE"})})


class TestTelemetry(unittest.TestCase):
    def test_only_numbers_leave_and_missing_ones_are_null(self):
        out = telemetry.build({"state": "IDLE", "model": {"name": "m"}, "requests": [
            {"model": "m", "answer": 50, "write_s": 2.0, "text": "secret"}, {"model": "m", "answer": 5}]})
        self.assertEqual([r["tok_s"] for r in out["requests"]], [25.0, None])
        self.assertNotIn("secret", json.dumps(out))
        self.assertIsNone(out["gpu"])

    def test_the_route_serves_json_to_this_page_only(self):
        status, _, body = call("/api/telemetry", {"X-Homeport-Token": "tok"})
        self.assertEqual((status, json.loads(body)["state"]), (200, "IDLE"))
        self.assertEqual(call("/api/telemetry", {"X-Homeport-Token": "tok", "Origin": "https://evil.example"})[0], 403)


class TestEvents(unittest.TestCase):
    def test_needs_the_run_token(self):
        self.assertEqual(call("/api/events")[0], 403)
        self.assertEqual(call("/api/events", {"X-Homeport-Token": "tok", "Origin": "https://evil.example"})[0], 403)

    def test_pushes_the_view_as_server_sent_events(self):
        status, headers, stream = call("/api/events", {"X-Homeport-Token": "tok"})
        self.assertEqual((status, headers["Content-Type"]), (200, "text/event-stream"))
        self.assertNotIn("Content-Length", headers)
        self.assertEqual(next(stream), 'data: {"refresh_s": 2, "n": 1}\n\n')
        stream.close()

    def test_a_view_that_fails_ends_the_stream_so_the_page_polls(self):
        def broken():
            raise OSError("no reading")
        stream = call("/api/events", {"X-Homeport-Token": "tok"}, {"view": broken})[2]
        self.assertEqual(list(stream), [])


if __name__ == "__main__":
    unittest.main()
