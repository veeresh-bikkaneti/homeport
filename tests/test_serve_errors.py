"""RC-22: serve.py reuses homeport_server.safe_handler for the 30s timeout and short 500 catch-all."""
import contextlib
import email.message
import io
import unittest
from unittest import mock

import serve
from agl.platform import homeport_server, memory_server


def _fake_handler(cls):
    h = cls.__new__(cls)
    h.command = "GET"
    h.path = "/api/search?q=hi"
    h.request_version = "HTTP/1.1"
    h.requestline = "GET /api/search?q=hi HTTP/1.1"
    h.client_address = ("127.0.0.1", 1)
    h.headers = email.message.Message()
    h.headers["Host"] = "127.0.0.1"
    h.rfile = io.BytesIO(b"")
    h.wfile = io.BytesIO()
    return h


class ServeSafeHandler(unittest.TestCase):
    def test_wrapped_memory_handler_has_30s_timeout_and_hides_tracebacks(self):
        site = memory_server.Site(
            health=lambda: {"status": "ok"},
            search=lambda q, limit: (_ for _ in ()).throw(RuntimeError("secret stack C:/oops")),
            diagram=lambda name: None,
            index=lambda: "<h1>ok</h1>",
            max_limit=5,
        )
        cls = homeport_server.safe_handler(memory_server.make_handler(site), label="serve")
        self.assertEqual(cls.timeout, 30)
        h = _fake_handler(cls)
        console = io.StringIO()
        with contextlib.redirect_stderr(console):
            h._dispatch()
        raw = h.wfile.getvalue()
        self.assertIn("secret stack", console.getvalue())
        self.assertIn(b" 500 ", raw.split(b"\r\n")[0])
        self.assertNotIn(b"secret stack", raw)
        self.assertNotIn(b"Traceback", raw)
        self.assertIn(homeport_server.SAFE_ERROR_BODY, raw)

    def test_build_server_wraps_handler_with_safe_handler(self):
        fake_server = mock.MagicMock()
        fake_server.RequestHandlerClass = memory_server.make_handler(
            memory_server.Site(health=lambda: {}, search=lambda q, l: [], diagram=lambda n: None,
                               index=lambda: "", max_limit=5)
        )
        with mock.patch.object(serve, "MemoryDatabase"), \
                mock.patch.object(serve, "EmbeddingProvider"), \
                mock.patch.object(serve.memory, "MemoryIndexer"), \
                mock.patch.object(serve.memory, "MemorySearcher"), \
                mock.patch.object(serve.memory_server, "bind", return_value=fake_server):
            got = serve.build_server("127.0.0.1", 0)
        self.assertEqual(got.RequestHandlerClass.timeout, homeport_server.REQUEST_TIMEOUT)


if __name__ == "__main__":
    unittest.main()
