"""The one-time link: the page carries no token, and a single-use code trades for it."""

import json
import threading
import unittest

from agl.platform import homeport_life, homeport_server as server
from agl.platform.page_codes import Codes

HOST = "127.0.0.1:11436"


def call(path, codes, method="POST", body=None, **headers):
    sent = {"Content-Type": "application/json", "Origin": f"http://{HOST}", **headers}
    raw = None if body is None else json.dumps(body).encode()
    return server.route(method, path, HOST, sent, raw, handlers={"codes": codes}, assets={}, token="tok-123",
                        loopback_host=lambda h: h == HOST)


class TestOneTimeLink(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.codes = Codes(clock=lambda: self.now)

    def mint(self):
        status, _, body = call("/api/code", self.codes, body={}, **{"X-Homeport-Token": "tok-123"})
        self.assertEqual(status, 200)
        return json.loads(body)["code"]

    def trade(self, code, **headers):
        return call("/api/token", self.codes, body={"code": code}, **headers)

    def test_the_page_holds_no_token(self):
        for path in ("/", "/index.html", "/?code=x"):
            status, _, body = call(path, self.codes, method="GET")
            self.assertEqual(status, 200)
            self.assertNotIn(b"tok-123", body)

    def test_a_code_works_once(self):
        code = self.mint()
        status, headers, body = self.trade(code)
        self.assertEqual((status, json.loads(body)["token"], headers["Cache-Control"]), (200, "tok-123", "no-store"))
        self.assertEqual(self.trade(code)[0], 403)

    def test_an_expired_or_wrong_code_fails(self):
        code = self.mint()
        self.now = 121.0
        self.assertEqual(self.trade(code)[0], 403)
        self.assertEqual(self.trade("nope")[0], 403)
        self.assertEqual(self.trade(None)[0], 403)

    def test_minting_needs_the_token(self):
        self.assertEqual(call("/api/code", self.codes, body={})[0], 403)
        self.assertEqual(call("/api/code", self.codes, body={}, **{"X-Homeport-Token": "wrong"})[0], 403)

    def test_a_foreign_origin_or_a_form_cannot_trade(self):
        code = self.mint()
        self.assertEqual(self.trade(code, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.trade(code, **{"Content-Type": "text/plain"})[0], 403)
        self.assertEqual(call("/api/token", self.codes, method="GET")[0], 405)
        self.assertEqual(self.trade(code)[0], 200)

    def test_two_trades_at_once_give_one_winner(self):
        code, won = self.codes.mint(), []
        threads = [threading.Thread(target=lambda: won.append(self.codes.take(code))) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(won.count(True), 1)

    def test_the_launcher_link_carries_the_code_in_the_fragment(self):
        seen = []

        def get_json(url, **kw):
            seen.append((url, kw["headers"]["X-Homeport-Token"]))
            return {"code": "abc"}

        saved = {"page_port": 11436, "token": "tok-123"}
        self.assertEqual(homeport_life.page_url(saved, get_json), f"http://{HOST}/#code=abc")
        self.assertEqual(seen, [(f"http://{HOST}/api/code", "tok-123")])
        self.assertEqual(homeport_life.page_url(saved, lambda url, **kw: {}), f"http://{HOST}")

    def test_the_page_script_clears_the_fragment_before_it_trades(self):
        text = (homeport_life.ROOT / "agl/ui/homeport_web/shell/session.js").read_text(encoding="utf-8")
        self.assertLess(text.index("replaceState"), text.index('fetch("/api/token"'))
        self.assertIn("sessionStorage", text)
