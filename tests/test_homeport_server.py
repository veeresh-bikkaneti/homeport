"""Tests for agl/platform/homeport_server.py. route() is pure; serve() gets a fake make_server. No sockets."""

import json
import os
import tempfile
import unittest

from agl.core import relay_trim
from agl.platform import homeport_server as hs

SECURITY = {
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
TOKEN = "tok-123"
HANDLERS = {"view": lambda: {"word": "Ready"}, "snapshot": lambda: {"state": "IDLE"}}
ASSETS = {"app.js": (b"console.log(1)", "text/javascript"),
          "style.css": (b"body{}", "text/css"),
          "mark.svg": (b"<svg></svg>", "image/svg+xml")}


def _call(method="GET", path="/", host="127.0.0.1:11436", assets=None):
    return hs.route(method, path, host, {"X-Homeport-Token": TOKEN}, None, handlers=HANDLERS,
                    assets=ASSETS if assets is None else assets, token=TOKEN,
                    loopback_host=relay_trim.loopback_host)


class FakeServer:
    def __init__(self):
        self.shut = False

    def serve_forever(self):
        return None

    def shutdown(self):
        self.shut = True


class TestTelemetryToken(unittest.TestCase):
    def _get(self, headers):
        handlers = dict(HANDLERS, telemetry=lambda: {"requests": 0})
        return hs.route("GET", "/api/telemetry", "127.0.0.1:11436", headers, None, handlers=handlers,
                        assets=ASSETS, token=TOKEN, loopback_host=relay_trim.loopback_host)[0]

    def test_needs_the_run_token(self):
        self.assertEqual(self._get({}), 403)
        self.assertEqual(self._get({"X-Homeport-Token": "wrong"}), 403)
        self.assertEqual(self._get({"X-Homeport-Token": TOKEN}), 200)


class TestHostAndMethods(unittest.TestCase):
    def test_foreign_host_is_403(self):
        status, _, _ = _call(host="evil.example")
        self.assertEqual(status, 403)

    def test_loopback_names_pass(self):
        for host in ("localhost:11436", "127.0.0.1:11436", "[::1]:11436"):
            with self.subTest(host=host):
                self.assertEqual(_call(path="/healthz", host=host)[0], 200)

    def test_other_method_is_405_with_allow(self):
        status, headers, _ = _call(method="PUT")
        self.assertEqual(status, 405)
        self.assertEqual(headers["Allow"], "GET, HEAD, POST")

    def test_post_is_404_until_the_run_seam_lands(self):
        self.assertEqual(_call(method="POST", path="/api/run")[0], 404)


class TestBodies(unittest.TestCase):
    def test_healthz(self):
        status, headers, body = _call(path="/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ok", "app": "homeport"})
        self.assertEqual(headers["Content-Type"], "application/json")

    def test_view_and_snapshot_come_from_handlers(self):
        self.assertEqual(json.loads(_call(path="/api/view")[2]), {"word": "Ready"})
        self.assertEqual(json.loads(_call(path="/api/snapshot")[2]), {"state": "IDLE"})

    def test_root_without_index_serves_placeholder_with_token_meta(self):
        status, headers, body = _call(path="/", assets={})
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertIn(b'<meta name="homeport-token" content="tok-123">', body)

    def test_root_with_index_injects_token_meta_after_head(self):
        assets = {"index.html": (b"<!DOCTYPE html><html><head><title>x</title></head></html>", "text/html; charset=utf-8")}
        body = _call(path="/", assets=assets)[2]
        self.assertIn(b'<head><meta name="homeport-token" content="tok-123"><title>x</title>', body)


class TestAssets(unittest.TestCase):
    def test_allowlisted_asset_has_its_type(self):
        status, headers, body = _call(path="/app.js")
        self.assertEqual((status, headers["Content-Type"], body), (200, "text/javascript", b"console.log(1)"))
        self.assertEqual(_call(path="/style.css")[1]["Content-Type"], "text/css")
        self.assertEqual(_call(path="/mark.svg")[1]["Content-Type"], "image/svg+xml")

    def test_traversal_source_and_missing_files_are_404(self):
        for path in ("/../run.py", "/agl/core/usage.py", "/missing.js", "/..%2Frun.py", "//app.js"):
            with self.subTest(path=path):
                self.assertEqual(_call(path=path)[0], 404)

    def test_query_string_is_ignored_for_routing(self):
        self.assertEqual(_call(path="/healthz?x=1")[0], 200)

    def test_load_assets_keeps_only_web_suffixes(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("index.html", "app.js", "style.css", "mark.svg", "run.py", "notes.txt"):
                with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                    fh.write("x")
            loaded = hs.load_assets(folder)
        self.assertEqual(sorted(loaded), ["app.js", "index.html", "mark.svg", "style.css"])
        self.assertEqual(loaded["app.js"][1], "text/javascript")

    def test_load_assets_serves_the_island_model(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "models"))
            blob = b"glTF" + b"\x00" * 8
            with open(os.path.join(folder, "models", "island.glb"), "wb") as fh:
                fh.write(blob)
            loaded = hs.load_assets(folder)
        self.assertEqual(loaded["models/island.glb"], (blob, "model/gltf-binary"))

    def test_load_assets_reads_subfolders_with_forward_slash_names(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("shell/main.js", "components/status.js", "styles/tokens.css", "ui/notes.txt"):
                os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
                with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
                    fh.write("x")
            loaded = hs.load_assets(folder)
        self.assertEqual(sorted(loaded), ["components/status.js", "shell/main.js", "styles/tokens.css"])
        status, headers, body = _call(path="/shell/main.js", assets=loaded)
        self.assertEqual((status, headers["Content-Type"], body), (200, "text/javascript", b"x"))

    def test_load_assets_missing_folder_is_empty(self):
        self.assertEqual(hs.load_assets(os.path.join(tempfile.gettempdir(), "no-such-homeport-folder")), {})


class TestHeaders(unittest.TestCase):
    def test_every_reply_has_the_four_security_headers_and_no_cors(self):
        cases = [("GET", "/healthz", "127.0.0.1"), ("GET", "/missing", "127.0.0.1"),
                 ("PUT", "/", "127.0.0.1"), ("GET", "/", "evil.example"), ("POST", "/", "127.0.0.1")]
        for method, path, host in cases:
            with self.subTest(method=method, path=path, host=host):
                _, headers, _ = _call(method=method, path=path, host=host)
                for key, value in SECURITY.items():
                    self.assertEqual(headers[key], value)
                self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_head_has_headers_and_no_body(self):
        get_status, get_headers, get_body = _call(path="/healthz")
        status, headers, body = _call(method="HEAD", path="/healthz")
        self.assertEqual(status, get_status)
        self.assertEqual(body, b"")
        self.assertEqual(headers["Content-Length"], str(len(get_body)))


class TestServe(unittest.TestCase):
    def test_skips_a_taken_port(self):
        seen = []

        def make(address, handler):
            seen.append(address[1])
            if address[1] == 11436:
                raise OSError("in use")
            return FakeServer()

        server, port = hs.serve(11436, scan=19, handler=object(), make_server=make)
        self.assertEqual(port, 11437)
        self.assertEqual(seen, [11436, 11437])
        self.assertIsInstance(server, FakeServer)

    def test_raises_when_every_port_is_taken(self):
        def make(address, handler):
            raise OSError("taken")

        with self.assertRaises(OSError):
            hs.serve(11436, scan=2, handler=object(), make_server=make)

    def test_binds_loopback_only(self):
        hosts = []

        def make(address, handler):
            hosts.append(address[0])
            return FakeServer()

        hs.serve(11436, scan=0, handler=object(), make_server=make)
        self.assertEqual(hosts, ["127.0.0.1"])


class TestSnapshotCache(unittest.TestCase):
    def test_reads_once_per_second(self):
        calls = []
        clock = {"now": 0.0}
        get = hs.cached(lambda: calls.append(1) or len(calls), clock=lambda: clock["now"])
        self.assertEqual(get(), 1)
        clock["now"] = 0.5
        self.assertEqual(get(), 1)
        clock["now"] = 0.99
        get()
        self.assertEqual(len(calls), 1)
        clock["now"] = 1.0
        self.assertEqual(get(), 2)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
