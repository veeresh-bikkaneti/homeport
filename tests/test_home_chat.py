"""Track C Home Chat: personas, siloed memory, hard reset, no-tools chat, network gate, default-on."""
import importlib.util
from unittest import mock
import http.client
import inspect
import json
import os
import tempfile
import unittest
from pathlib import Path

from agl.app import home_chat as chat_app
from agl.app import home_chat_http as http_layer
from agl.core import home_chat as core
from agl.core import relay_trim
from agl.platform import homeport_server as hs
from agl.platform import chat_db
from agl.platform.home_chat_store import PersonaStore

def _snapshot_tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(Path(root).rglob("*")) if p.is_file()}


class TestPersonas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = PersonaStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_edit_switch_delete(self):
        a = self.store.create("Mum", system_prompt="Be kind", model="m1")
        b = self.store.create("Dad", system_prompt="Be brief", model="m2")
        self.assertNotEqual(a["id"], b["id"])
        self.store.update(a["id"], name="Mother", system_prompt="Be warm", model="m3")
        got = self.store.get(a["id"])
        self.assertEqual((got["name"], got["system_prompt"], got["model"]), ("Mother", "Be warm", "m3"))
        self.assertEqual({p["id"] for p in self.store.list()}, {a["id"], b["id"]})
        self.store.delete(a["id"])
        self.assertEqual([p["id"] for p in self.store.list()], [b["id"]])
        with self.assertRaises(KeyError):
            self.store.get(a["id"])

    def test_create_requires_name(self):
        with self.assertRaises(ValueError):
            self.store.create("  ")

    def test_traversal_id_refused(self):
        with self.assertRaises(ValueError):
            self.store.get("../evil")


class TestWindowsReservedIds(unittest.TestCase):
    """Windows reads these as devices, even with an extension (CON.txt), so they can never be a persona folder."""

    CLASSES = ("con", "prn", "aux", "nul", "com1", "com5", "com9", "lpt1", "lpt5", "lpt9")

    def test_store_refuses_each_reserved_class_in_any_case_or_with_a_dot(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            for name in self.CLASSES + tuple(n.upper() for n in self.CLASSES) + ("con.txt", "nul.json", "Aux.x"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    store.get(name)

    def test_names_that_only_look_like_devices_are_not_refused(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            for name in ("com0", "com10", "lpt10", "console", "nullify", "auxiliary"):
                with self.subTest(name=name), self.assertRaises(core.NoSuchPersona):
                    store.get(name)

    def test_generated_ids_never_land_on_a_reserved_name(self):
        for name in self.CLASSES + ("CON", "Nul", "COM1.log"):
            pid = core.persona_id(name, [])
            with self.subTest(name=name):
                self.assertFalse(core.is_reserved_name(pid), pid)
        self.assertEqual(core.persona_id("CON", []), "con-2")
        self.assertEqual(core.persona_id("nul", ["nul-2"]), "nul-3")
        self.assertEqual(core.persona_id("Lpt1", []), "lpt1-2")

    def test_creating_a_persona_called_nul_gets_a_safe_folder(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            persona = store.create("NUL")
            self.assertEqual(persona["id"], "nul-2")
            self.assertTrue((Path(d) / "nul-2" / "persona.json").is_file())


class TestIdCollisionWithUnreadableFolders(unittest.TestCase):
    def test_a_folder_whose_persona_file_is_corrupt_still_counts_as_taken(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("Gran")
            store.append_history(a["id"], "user", "precious")
            store.add_fact(a["id"], "likes tea")
            (Path(d) / a["id"] / "persona.json").write_text("{not json", encoding="utf-8")
            self.assertEqual(store.list(), [])  # the corrupt persona is not listed
            again = store.create("Gran")
            self.assertEqual(again["id"], "gran-2")
            self.assertEqual([row["content"] for row in chat_db.rows(Path(d) / "gran")], ["precious"])
            self.assertEqual(json.loads((Path(d) / "gran" / "facts.json").read_text(encoding="utf-8")), ["likes tea"])

    def test_a_folder_with_no_persona_file_at_all_is_taken_too(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "kit").mkdir()
            (Path(d) / "kit" / "history.json").write_text('[{"role": "user", "content": "keep"}]', encoding="utf-8")
            self.assertEqual(PersonaStore(d).create("Kit")["id"], "kit-2")
            self.assertIn("keep", (Path(d) / "kit" / "history.json").read_text(encoding="utf-8"))


class TestSiloAndRestart(unittest.TestCase):
    def test_persona_b_store_byte_identical_and_cannot_read_a(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            b = store.create("B")
            before = _snapshot_tree(Path(d) / b["id"])
            store.append_history(a["id"], "user", "secret-for-a")
            store.add_fact(a["id"], "A likes tea")
            after = _snapshot_tree(Path(d) / b["id"])
            self.assertEqual(before, after)
            self.assertEqual(store.history(b["id"]), [])
            self.assertEqual(store.facts(b["id"]), [])
            self.assertEqual(store.history(a["id"])[0]["content"], "secret-for-a")

    def test_history_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            store.append_history(a["id"], "user", "hello")
            store.add_fact(a["id"], "fact-1")
            again = PersonaStore(d)
            self.assertEqual(again.history(a["id"])[0]["content"], "hello")
            self.assertEqual(again.facts(a["id"]), ["fact-1"])
            self.assertEqual(again.get(a["id"])["name"], "A")


class TestHardReset(unittest.TestCase):
    def test_reset_requires_confirmation_and_only_touches_one_persona(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a, b = store.create("A"), store.create("B")
            for pid, text in ((a["id"], "a-msg"), (b["id"], "b-msg")):
                store.append_history(pid, "user", text)
                store.add_fact(pid, text + "-fact")
            with self.assertRaises(ValueError):
                store.hard_reset(a["id"], confirm=False)
            self.assertEqual(len(store.history(a["id"])), 1)
            b_before = _snapshot_tree(Path(d) / b["id"])
            store.hard_reset(a["id"], confirm=True)
            self.assertEqual(store.history(a["id"]), [])
            self.assertEqual(store.facts(a["id"]), [])
            self.assertEqual(store.get(a["id"])["name"], "A")  # persona itself survives (spec 1.4 F-4)
            self.assertEqual(_snapshot_tree(Path(d) / b["id"]), b_before)


class TestChatHandler(unittest.TestCase):
    def test_chat_goes_through_injected_port_with_no_tools(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A", system_prompt="Be kind", model="fake-model")
            seen = {}

            def fake_model(request):
                seen.update(request)
                return "hi there"

            reply = chat_app.chat(store, fake_model, a["id"], "hello")
            self.assertEqual(reply, "hi there")
            self.assertNotIn("tools", seen)
            self.assertNotIn("tool_choice", seen)
            self.assertEqual(seen["model"], "fake-model")
            self.assertEqual(seen["messages"][0], {"role": "system", "content": "Be kind"})
            self.assertEqual([m["role"] for m in store.history(a["id"])], ["user", "assistant"])

    def test_stream_chat_joins_chunks_and_records(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            chunks = list(chat_app.stream_chat(store, lambda req: iter(["he", "llo"]), a["id"], "hi"))
            self.assertEqual(chunks, ["he", "llo"])
            self.assertEqual(store.history(a["id"])[-1]["content"], "hello")

    def test_http_chat_route(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A", model="m")
            status, payload = http_layer.handle(
                "POST", "/api/chat", json.dumps({"persona_id": a["id"], "message": "hey"}).encode(),
                store=store, model_call=lambda req: "yo")
            self.assertEqual(status, 200)
            self.assertEqual(payload["reply"], "yo")


class TestHttpPersonaRoutes(unittest.TestCase):
    """Reset, delete, update and detail through the HTTP layer, each touching one persona only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = PersonaStore(self.tmp.name)
        self.a = self.store.create("A", system_prompt="a-prompt", model="m1")
        self.b = self.store.create("B", system_prompt="b-prompt", model="m2")
        for pid, text in ((self.a["id"], "a"), (self.b["id"], "b")):
            self.store.append_history(pid, "user", text + "-msg")
            self.store.add_fact(pid, text + "-fact")

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, method, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        return http_layer.handle(method, path, body, store=self.store, model_call=lambda r: "")

    def test_reset_without_confirm_is_refused_and_changes_nothing(self):
        before = _snapshot_tree(Path(self.tmp.name))
        status, _ = self._call("POST", "/api/chat/reset", {"persona_id": self.a["id"]})
        self.assertEqual(status, 400)
        self.assertEqual(_snapshot_tree(Path(self.tmp.name)), before)

    def test_reset_with_confirm_clears_only_that_personas_history_and_facts(self):
        b_before = _snapshot_tree(Path(self.tmp.name) / self.b["id"])
        status, payload = self._call("POST", "/api/chat/reset", {"persona_id": self.a["id"], "confirm": True})
        self.assertEqual((status, payload), (200, {"reset": self.a["id"]}))
        self.assertEqual(self.store.history(self.a["id"]), [])
        self.assertEqual(self.store.facts(self.a["id"]), [])
        self.assertEqual(self.store.get(self.a["id"])["system_prompt"], "a-prompt")  # the persona itself survives
        self.assertEqual(_snapshot_tree(Path(self.tmp.name) / self.b["id"]), b_before)

    def test_reset_with_confirm_as_a_truthy_string_is_refused(self):
        status, _ = self._call("POST", "/api/chat/reset", {"persona_id": self.a["id"], "confirm": "yes"})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.store.history(self.a["id"])), 1)

    def test_get_detail_returns_persona_history_and_facts(self):
        status, payload = self._call("GET", f"/api/chat/personas/{self.a['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(payload["persona"]["name"], "A")
        self.assertEqual([r["content"] for r in payload["history"]], ["a-msg"])
        self.assertEqual(payload["facts"], ["a-fact"])

    def test_update_changes_name_prompt_and_model_and_nothing_else(self):
        status, payload = self._call("POST", f"/api/chat/personas/{self.a['id']}",
                                     {"name": "Mother", "system_prompt": "Be warm", "model": "m3"})
        self.assertEqual(status, 200)
        self.assertEqual((payload["persona"]["name"], payload["persona"]["system_prompt"], payload["persona"]["model"]),
                         ("Mother", "Be warm", "m3"))
        self.assertEqual(self.store.get(self.a["id"])["model"], "m3")
        self.assertEqual(self.store.get(self.b["id"])["name"], "B")

    def test_delete_removes_only_that_persona(self):
        b_before = _snapshot_tree(Path(self.tmp.name) / self.b["id"])
        status, payload = self._call("POST", f"/api/chat/personas/{self.a['id']}", {"action": "delete"})
        self.assertEqual((status, payload), (200, {"deleted": self.a["id"]}))
        self.assertEqual([p["id"] for p in self.store.list()], [self.b["id"]])
        self.assertEqual(self._call("GET", f"/api/chat/personas/{self.a['id']}")[0], 404)
        self.assertEqual(_snapshot_tree(Path(self.tmp.name) / self.b["id"]), b_before)

    def test_update_or_delete_of_a_missing_persona_is_404(self):
        self.assertEqual(self._call("POST", "/api/chat/personas/no-such", {"name": "x"})[0], 404)
        self.assertEqual(self._call("POST", "/api/chat/personas/no-such", {"action": "delete"})[0], 404)


class TestChatResponseShape(unittest.TestCase):
    def test_chat_reply_is_one_field_the_ui_reads(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            status, payload = http_layer.handle(
                "POST", "/api/chat", json.dumps({"persona_id": a["id"], "message": "hey"}).encode(),
                store=store, model_call=lambda req: iter(["y", "o"]))
            # The reply also names the chat, who answered and what was carried (contract section 4 and 5).
            self.assertEqual((status, payload["reply"]), (200, "yo"))


FAKE_STORAGE_PATH = "/fake-test-root/persona-x/history.json"  # fake fixture path, never a real one


class _BrokenStore:
    """A stand-in store whose history read fails with an error that carries a file path."""

    def __init__(self, exc):
        self.exc = exc

    def get(self, persona_id):
        return {"id": persona_id, "name": "A", "system_prompt": "", "model": "m"}

    def generation(self, persona_id):
        raise self.exc

    def history(self, persona_id):
        raise self.exc


class TestHttpErrorMapping(unittest.TestCase):
    """Only a missing persona is a 404. Bad stored data and disk errors are not, and never echo a path."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = PersonaStore(self.tmp.name)
        self.a = self.store.create("A", model="m")

    def tearDown(self):
        self.tmp.cleanup()

    def _chat(self, store, persona_id):
        body = json.dumps({"persona_id": persona_id, "message": "hi"}).encode()
        return http_layer.handle("POST", "/api/chat", body, store=store, model_call=lambda r: "yo")

    def test_missing_persona_is_a_404(self):
        self.assertEqual(self._chat(self.store, "no-such")[0], 404)
        status, payload = http_layer.handle("GET", "/api/chat/personas/no-such", None,
                                            store=self.store, model_call=lambda r: "")
        self.assertEqual((status, payload), (404, {"error": "no such persona"}))

    def test_no_such_persona_is_a_key_error_subclass_from_core(self):
        self.assertTrue(issubclass(core.NoSuchPersona, KeyError))
        with self.assertRaises(core.NoSuchPersona):
            self.store.get("no-such")

    def test_malformed_history_rows_are_skipped_not_a_500(self):
        history = Path(self.tmp.name) / self.a["id"] / "history.json"
        seen = []
        body = json.dumps({"persona_id": self.a["id"], "message": "hi"}).encode()
        for bad in ('[1]', '[{"x": 1}]'):
            self.store.hard_reset(self.a["id"], confirm=True)
            history.write_text(bad, encoding="utf-8")
            status, payload = http_layer.handle("POST", "/api/chat", body, store=self.store,
                                                model_call=lambda r: seen.append(r) or "yo")
            self.assertEqual((status, payload["reply"]), (200, "yo"), bad)  # extra keys: chat id, answering, carried
        for request in seen:  # the model only ever saw the new message, never the hand-edited rows
            self.assertEqual([m["role"] for m in request["messages"]], ["user"])

    def test_a_hidden_500_is_logged_by_type_and_route_only(self):
        heard = []
        broken = _BrokenStore(OSError(13, "denied", FAKE_STORAGE_PATH))
        body = json.dumps({"persona_id": "a", "message": "hi"}).encode()
        status, payload = http_layer.handle("POST", "/api/chat", body, store=broken,
                                            model_call=lambda r: "yo", log=heard.append)
        self.assertEqual((status, payload), (500, {"error": "chat storage failed"}))
        self.assertEqual(heard, ["Home Chat POST /api/chat failed: PermissionError"])  # errno 13 maps to this subclass
        self.assertNotIn("fake-test-root", json.dumps(heard))

    def test_disk_error_is_a_generic_500_with_no_path_in_it(self):
        for exc in (OSError(13, "denied", FAKE_STORAGE_PATH), TypeError(f"bad row in {FAKE_STORAGE_PATH}")):
            broken = _BrokenStore(exc)
            for status, payload in (self._chat(broken, "a"),
                                    http_layer.handle("GET", "/api/chat/personas/a", None,
                                                      store=broken, model_call=lambda r: "")):
                self.assertEqual((status, payload), (500, {"error": "chat storage failed"}))
                self.assertNotIn("fake-test-root", json.dumps(payload))


class TestUnexpectedFailuresAndHistoryRows(unittest.TestCase):
    """A surprise from the store or the model is a generic 500 (never a dropped connection), and the page never gets a bad history row."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = PersonaStore(self.tmp.name)
        self.a = self.store.create("A", model="m")

    def tearDown(self):
        self.tmp.cleanup()

    def test_any_unexpected_exception_is_a_generic_500_that_does_not_leak_its_text(self):
        for exc in (RuntimeError(f"boom {FAKE_STORAGE_PATH}"), AttributeError("no attr"),
                    KeyError("role")):
            heard = []
            broken = _BrokenStore(exc)
            body = json.dumps({"persona_id": "a", "message": "hi"}).encode()
            status, payload = http_layer.handle("POST", "/api/chat", body, store=broken,
                                                model_call=lambda r: "yo", log=heard.append)
            self.assertEqual((status, payload), (500, {"error": "chat storage failed"}), repr(exc))
            self.assertEqual(heard, [f"Home Chat POST /api/chat failed: {type(exc).__name__}"])
            self.assertNotIn("fake-test-root", json.dumps(heard))

    def test_a_disk_full_error_while_saving_is_a_500_not_a_traceback(self):
        import errno
        from unittest import mock
        body = json.dumps({"persona_id": self.a["id"], "message": "hi"}).encode()
        with mock.patch.object(chat_db, "append", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            status, payload = http_layer.handle("POST", "/api/chat", body, store=self.store, model_call=lambda r: "yo")
        self.assertEqual((status, payload), (500, {"error": "chat storage failed"}))

    def test_get_persona_never_hands_the_page_a_malformed_history_row(self):
        history = Path(self.tmp.name) / self.a["id"] / "history.json"
        history.write_text(json.dumps([
            {"role": "user", "content": "kept"}, {"content": "no role"}, 5, None, {"role": "system", "content": "x"},
            {"role": "assistant", "content": 7}, {"role": "assistant", "content": "also kept"}]), encoding="utf-8")
        status, payload = http_layer.handle("GET", f"/api/chat/personas/{self.a['id']}", None,
                                            store=self.store, model_call=lambda r: "")
        self.assertEqual(status, 200)
        self.assertEqual(payload["history"], [{"role": "user", "content": "kept"},
                                              {"role": "assistant", "content": "also kept"}])

    def test_a_row_with_no_role_is_never_a_404_no_such_persona(self):
        history = Path(self.tmp.name) / self.a["id"] / "history.json"
        history.write_text('[{"content": "no role"}]', encoding="utf-8")
        for method, path, body in (("GET", f"/api/chat/personas/{self.a['id']}", None),
                                   ("POST", "/api/chat", json.dumps({"persona_id": self.a["id"], "message": "hi"}).encode())):
            status, _ = http_layer.handle(method, path, body, store=self.store, model_call=lambda r: "yo")
            self.assertEqual(status, 200)


class TestForeignHostRefused(unittest.TestCase):
    """Homeport answers only on this PC. The page hands its token to whoever loads it, so a request
    from another device must never reach any route, with or without Home Chat wired."""

    ROUTES = (("GET", "/"), ("GET", "/api/view"), ("GET", "/api/snapshot"), ("POST", "/api/run"),
              ("GET", "/api/chat/personas"), ("POST", "/api/chat"))

    def _handlers(self, ran, store):
        return {"view": lambda: {}, "snapshot": lambda: {},
                "run": lambda line, confirm: ran.append(line) or {"msg": "ran"},
                "chat": lambda m, p, h, b: http_layer.handle(m, p, b, store=store, model_call=lambda r: "x")}

    def test_every_route_refuses_a_foreign_host_even_with_the_token(self):
        with tempfile.TemporaryDirectory() as d:
            ran = []
            handlers = self._handlers(ran, PersonaStore(d))
            assets = {"index.html": (b"<head></head>", "text/html")}
            for host in ("100.64.0.9:11436", "evil.example", "", None):
                headers = {"Content-Type": "application/json", "X-Homeport-Token": "tok", "Origin": f"http://{host}"}
                for method, path in self.ROUTES:
                    status, _, body = hs.route(method, path, host, headers, b'{"line": "stop"}',
                                               handlers=handlers, assets=assets, token="tok",
                                               loopback_host=relay_trim.loopback_host)
                    self.assertEqual(status, 403, f"{method} {path} Host={host!r} answered {status}")
                    self.assertNotIn(b"tok", body)
            self.assertEqual(ran, [], "a foreign Host reached the run handler")

    def test_no_optional_knob_can_relax_the_host_check(self):
        # A keyword-only parameter with a default is a knob someone could set to let a foreign Host in.
        for fn in (hs.route, hs.make_handler):
            knobs = [name for name, p in inspect.signature(fn).parameters.items()
                     if p.kind is p.KEYWORD_ONLY and p.default is not p.empty]
            self.assertEqual(knobs, [], fn.__name__)

    def test_real_socket_with_a_forged_host_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            ran = []
            handler = hs.make_handler(handlers=self._handlers(ran, PersonaStore(d)),
                                      assets={"index.html": (b"<head></head>", "text/html")}, token="tok",
                                      loopback_host=relay_trim.loopback_host)
            self.assertNotIn("host", inspect.signature(hs.serve).parameters)  # the bind address is not a setting
            server, _ = hs.serve(0, scan=0, handler=handler)
            try:
                self.assertEqual(server.server_address[0], "127.0.0.1")
                for method, path in self.ROUTES:
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
                    conn.putrequest(method, path, skip_host=True)
                    for key, value in (("Host", "100.64.0.9:11436"), ("Content-Type", "application/json"),
                                       ("X-Homeport-Token", "tok"), ("Content-Length", "0")):
                        conn.putheader(key, value)
                    conn.endheaders()
                    self.assertEqual(conn.getresponse().status, 403, f"{method} {path}")
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()
            self.assertEqual(ran, [])


class TestDefaultOff(unittest.TestCase):
    def test_chat_routes_absent_by_default_in_homeport_server(self):
        status, _, _ = hs.route("POST", "/api/chat", "127.0.0.1:11436",
                                {"Content-Type": "application/json"}, b"{}",
                                handlers={"view": lambda: {}}, assets={}, token="t",
                                loopback_host=relay_trim.loopback_host)
        self.assertEqual(status, 404)

    def test_chat_enabled_flag(self):
        self.assertTrue(core.chat_enabled(flag=False, env={}))  # on by default
        self.assertFalse(core.chat_enabled(flag=False, env={"AGL_HOME_CHAT": "0"}))
        self.assertTrue(core.chat_enabled(flag=True, env={}))
        self.assertTrue(core.chat_enabled(flag=False, env={"AGL_HOME_CHAT": "1"}))

    def test_http_layer_disabled_is_404(self):
        with tempfile.TemporaryDirectory() as d:
            status, _ = http_layer.handle("GET", "/api/chat/personas", None,
                                          store=PersonaStore(d), model_call=lambda r: "", enabled=False)
            self.assertEqual(status, 404)


class TestServerWiring(unittest.TestCase):
    def _chat_route(self, headers):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            handlers = {"view": lambda: {},
                        "chat": lambda m, p, h, b: http_layer.handle(m, p, b, store=store, model_call=lambda r: "x")}
            return hs.route("GET", "/api/chat/personas", "127.0.0.1:11436", headers, None,
                            handlers=handlers, assets={}, token="tok-xyz",
                            loopback_host=relay_trim.loopback_host)

    def test_chat_route_via_homeport_server_with_token(self):
        status, _, body = self._chat_route({"X-Homeport-Token": "tok-xyz"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"personas": []})

    def test_chat_route_via_homeport_server_without_token_is_403(self):
        self.assertEqual(self._chat_route({})[0], 403)

    def test_chat_route_wrong_token_is_403(self):
        self.assertEqual(self._chat_route({"X-Homeport-Token": "nope"})[0], 403)


class TestHomeportServeWiring(unittest.TestCase):
    """`homeport.py --home-chat` (or AGL_HOME_CHAT=1) wires the chat handler into the page server. Without it, none."""

    def _serve(self, argv, env, personas_dir, env_file=None, seen=None):
        import homeport
        from unittest import mock
        from agl.platform import home_chat_store
        from tests.test_homeport_life import FakeServer, _fake_module, _ports
        fake, _, _ = _fake_module()
        log, lines, handlers = [], [], {}
        real_make_handler = homeport.homeport_server.make_handler

        def spy(**kwargs):
            handlers.update(kwargs["handlers"])
            return real_make_handler(**kwargs)

        with mock.patch.dict("os.environ", env), \
                mock.patch.object(homeport, "life", fake), \
                mock.patch.object(homeport, "_ports", return_value=_ports()), \
                mock.patch.object(homeport, "_history", return_value=[]), \
                mock.patch.object(homeport, "_start_relay", return_value=(FakeServer("relay", log), 11435)), \
                mock.patch.object(homeport.homeport_server, "make_handler", spy), \
                mock.patch.object(homeport.homeport_server, "serve", return_value=(FakeServer("page", log), 11436)), \
                mock.patch.object(home_chat_store, "default_dir", return_value=Path(personas_dir)):
            code = homeport.main(argv, out=lines.append, wait=lambda: seen.update(os.environ) if seen is not None else None, env_file=env_file)
        return code, handlers, lines

    def test_the_flag_wires_chat_to_the_personas_folder(self):
        with tempfile.TemporaryDirectory() as d:
            code, handlers, lines = self._serve(["--home-chat"], {"AGL_HOME_CHAT": ""}, d)
            self.assertEqual(code, 0)
            self.assertIn("chat", handlers)
            self.assertTrue(any("Home Chat is on" in line for line in lines))
            status, _ = handlers["chat"]("POST", "/api/chat/personas", {}, b'{"name": "Mum"}')
            self.assertEqual(status, 201)
            self.assertTrue((Path(d) / "mum" / "persona.json").is_file())  # the store points at the real folder

    def test_the_env_switch_wires_chat_too(self):
        with tempfile.TemporaryDirectory() as d:
            _, handlers, _ = self._serve([], {"AGL_HOME_CHAT": "1"}, d)
            self.assertIn("chat", handlers)

    def test_chat_is_on_when_nothing_says_otherwise(self):
        with tempfile.TemporaryDirectory() as d:
            _, handlers, _ = self._serve([], {"AGL_HOME_CHAT": ""}, d)
            self.assertIn("chat", handlers)

    @unittest.skipUnless(importlib.util.find_spec("dotenv"), "python-dotenv not installed")
    def test_env_file_is_read_and_never_overrides_the_environment(self):
        with tempfile.TemporaryDirectory() as d:
            env_file = Path(d) / ".env"
            env_file.write_text("AGL_HOME_CHAT=0\nLOCAL_LLM_MODEL=from-file\n", encoding="utf-8")
            seen = {}
            with mock.patch.dict("os.environ", {}):
                os.environ.pop("AGL_HOME_CHAT", None)
                os.environ.pop("LOCAL_LLM_MODEL", None)
                _, handlers, _ = self._serve([], {}, d, env_file=str(env_file), seen=seen)
            self.assertNotIn("chat", handlers)
            self.assertEqual(seen.get("LOCAL_LLM_MODEL"), "from-file")
            with mock.patch.dict("os.environ", {}):
                _, handlers, _ = self._serve([], {"AGL_HOME_CHAT": "1"}, d, env_file=str(env_file))
            self.assertIn("chat", handlers)

    def test_the_off_switch_is_read_without_python_dotenv(self):
        from agl.platform import state
        with tempfile.TemporaryDirectory() as d:
            env_file = Path(d) / ".env"
            env_file.write_text('AGL_HOME_CHAT=1\nexport AGL_HOME_CHAT="0"  # off\n', encoding="utf-8-sig")
            with mock.patch.dict("sys.modules", {"dotenv": None}), mock.patch.dict("os.environ", {}):
                os.environ.pop("AGL_HOME_CHAT", None)
                state.load_env(str(env_file))
                self.assertEqual(os.environ.get("AGL_HOME_CHAT"), "0")
                os.environ["AGL_HOME_CHAT"] = "1"
                state.load_env(str(env_file))
                self.assertEqual(os.environ.get("AGL_HOME_CHAT"), "1")

    def test_a_failed_create_shows_the_server_message(self):
        js = Path("agl/ui/homeport_web/components/home-chat.js").read_text(encoding="utf-8")
        self.assertIn('why === "chat storage failed"', js)
        self.assertIn("Homeport can't save to its data folder", js)

    def test_without_the_flag_or_env_there_is_no_chat_handler(self):
        with tempfile.TemporaryDirectory() as d:
            _, handlers, lines = self._serve([], {"AGL_HOME_CHAT": "0"}, d)
            self.assertNotIn("chat", handlers)
            self.assertFalse(any("Home Chat is on" in line for line in lines))


class TestOwaspWeb(unittest.TestCase):
    """OWASP Top 10 (web): access control, CSRF, injection, resource limits, safe errors."""

    def _post(self, headers, body=b"{}", path="/api/chat/personas", extra_len=None):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            handlers = {"chat": lambda m, p, h, b: http_layer.handle(m, p, b, store=store, model_call=lambda r: "x")}
            hdr = {"Content-Length": str(len(body) if extra_len is None else extra_len), **headers}
            return hs.route("POST", path, "127.0.0.1:11436", hdr, body, handlers=handlers, assets={},
                            token="tok", loopback_host=relay_trim.loopback_host)

    GOOD = {"X-Homeport-Token": "tok", "Content-Type": "application/json", "Origin": "http://127.0.0.1:11436"}

    def test_post_needs_same_origin_json_and_token(self):
        body = json.dumps({"name": "Mum"}).encode()
        self.assertEqual(self._post(self.GOOD, body)[0], 201)
        for bad in ({**self.GOOD, "Origin": "http://evil.example"},
                    {k: v for k, v in self.GOOD.items() if k != "Origin"},
                    {**self.GOOD, "Content-Type": "text/plain"},
                    {k: v for k, v in self.GOOD.items() if k != "X-Homeport-Token"}):
            self.assertEqual(self._post(bad, body)[0], 403, bad)

    def test_big_body_is_413_not_silently_cut(self):
        self.assertEqual(self._post(self.GOOD, b"{}", extra_len=hs.CHAT_MAX_BODY + 1)[0], 413)

    def test_limits_refuse_oversize_and_non_text_input(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            for bad in (lambda: store.create("x" * (core.MAX_NAME + 1)),
                        lambda: store.create("ok", system_prompt="x" * (core.MAX_SYSTEM_PROMPT + 1)),
                        lambda: store.create(["not", "text"]),
                        lambda: chat_app.chat(store, lambda r: "hi", a["id"], "x" * (core.MAX_MESSAGE + 1)),
                        lambda: chat_app.chat(store, lambda r: "hi", a["id"], "   "),
                        lambda: store.get(["a"]),
                        lambda: store.get("a" + chr(10))):  # a trailing newline must not pass the id check
                with self.assertRaises(ValueError):
                    bad()
            self.assertEqual(store.history(a["id"]), [])

    def test_persona_count_is_capped(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            for i in range(core.MAX_PERSONAS):
                store.create(f"p{i}")
            with self.assertRaises(ValueError):
                store.create("one too many")

    def test_stored_history_is_capped_and_concurrent_writes_are_not_lost(self):
        import threading
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            threads = [threading.Thread(target=store.append_history, args=(a["id"], "user", str(i))) for i in range(40)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(store.history(a["id"])), 40)
            for i in range(core.STORED_HISTORY + 10):
                store.append_history(a["id"], "user", str(i))
            self.assertEqual(len(store.history(a["id"])), core.STORED_HISTORY)

    def test_model_failure_is_a_generic_502_that_leaks_nothing(self):
        import urllib.error
        from agl.platform import home_chat_model

        def boom(url, body, **kw):
            raise urllib.error.URLError("connection refused http://internal-host:11434 secret-detail")

        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            from unittest import mock
            with mock.patch.object(home_chat_model.ollama, "chat_json", boom):
                status, payload = http_layer.handle(
                    "POST", "/api/chat", json.dumps({"persona_id": a["id"], "message": "hi"}).encode(),
                    store=store, model_call=home_chat_model.ollama_model_call)
            self.assertEqual(status, 502)
            self.assertNotIn("internal-host", json.dumps(payload))
            self.assertNotIn("secret-detail", json.dumps(payload))
            self.assertEqual(store.history(a["id"]), [])

    def test_ui_never_writes_model_text_as_html(self):
        web = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"
        comp = (web / "components" / "home-chat.js").read_text(encoding="utf-8")
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
            self.assertNotIn(sink, comp)


class TestModelAdapter(unittest.TestCase):
    def test_blank_model_uses_the_env_default_or_says_what_to_do(self):
        from unittest import mock
        from agl.platform import home_chat_model
        sent = {}

        def fake(url, body, **kw):
            sent.update(body)
            return {"message": {"content": "hi"}}

        with mock.patch.object(home_chat_model.ollama, "chat_json", fake):
            req = {"model": "", "messages": [], "max_tokens": 5}
            self.assertEqual(home_chat_model.ollama_model_call(req, "http://127.0.0.1:11434", environ={"LOCAL_LLM_MODEL": " m1 "}), "hi")
            self.assertEqual(sent["model"], "m1")
            self.assertEqual(home_chat_model.ollama_model_call({**req, "model": "own"}, "http://127.0.0.1:11434", environ={}), "hi")
            self.assertEqual(sent["model"], "own")
            self.assertNotIn("tools", sent)
            with self.assertRaises(core.ModelError):
                home_chat_model.ollama_model_call(req, "http://127.0.0.1:11434", environ={})

    def test_a_cut_off_reply_is_a_502_not_a_dropped_connection(self):
        import http.client
        from unittest import mock
        from agl.platform import home_chat_model
        with mock.patch.object(home_chat_model.ollama, "chat_json", side_effect=http.client.IncompleteRead(b"x")):
            with self.assertRaises(core.ModelError):
                home_chat_model.ollama_model_call({"model": "m", "messages": []}, "http://127.0.0.1:11434", environ={})

    def test_a_loopback_model_base_is_used(self):
        from unittest import mock
        from agl.platform import home_chat_model
        for base in ("http://localhost:11434", "http://127.0.0.1:11434", "http://127.9.9.9:1", "http://[::1]:11434",
                     "http://LocalHost:11434/", "http://[::ffff:127.0.0.1]:11434"):
            with self.subTest(base=base), mock.patch.object(home_chat_model.ollama, "chat_json",
                                                            return_value={"message": {"content": "ok"}}) as call:
                self.assertEqual(home_chat_model.ollama_model_call({"model": "m", "messages": []}, base, environ={}), "ok")
                self.assertEqual(call.call_count, 1)

    def test_a_remote_model_base_is_refused_before_any_fact_leaves_the_pc(self):
        from unittest import mock
        from agl.platform import home_chat_model
        request = {"model": "m", "messages": [{"role": "system", "content": "SECRET-FACT"}]}
        for base in ("http://ollama.example.com:11434", "http://192.168.1.20:11434", "http://10.0.0.5", "http://[2001:db8::1]:1",
                     "http://localhost.evil.example:11434", "http://127.0.0.1.evil.example", "http://evil.example/@127.0.0.1",
                     "https://user@evil.example:11434", "not a url", "http://"):
            with self.subTest(base=base), mock.patch.object(home_chat_model.ollama, "chat_json") as call:
                with self.assertLogs(home_chat_model.log, level="WARNING") as logged, self.assertRaises(core.ModelError) as ctx:
                    home_chat_model.ollama_model_call(request, base, environ={})
                call.assert_not_called()
                self.assertNotIn("SECRET-FACT", "".join(logged.output))
                self.assertNotIn("example.com", str(ctx.exception))  # the client text never carries the address

    def test_a_malformed_base_is_the_generic_refusal_not_a_crash(self):
        from unittest import mock
        from agl.platform import home_chat_model
        for base in ("http://[::1", "http://[::1]x:1"):
            with self.subTest(base=base), mock.patch.object(home_chat_model.ollama, "chat_json") as call:
                with self.assertLogs(home_chat_model.log, level="WARNING"), self.assertRaises(core.ModelError) as ctx:
                    home_chat_model.ollama_model_call({"model": "m", "messages": []}, base, environ={})
                call.assert_not_called()
                self.assertIn("not local", str(ctx.exception))
        with mock.patch.object(home_chat_model.ollama, "chat_json",
                               return_value={"message": {"content": "ok"}}) as call:
            self.assertEqual(home_chat_model.ollama_model_call(
                {"model": "m", "messages": []}, "http://[::1]:11434", environ={}), "ok")
            call.assert_called_once()

    def test_loopback_base_refuses_junk_after_ipv6_even_when_urlsplit_returns_host(self):
        from urllib.parse import SplitResult
        from unittest import mock
        from agl.platform import home_chat_model
        fake_split = SplitResult("http", "[::1]x:1", "", "", "")
        with mock.patch.object(home_chat_model, "urlsplit", return_value=fake_split), \
                mock.patch.object(home_chat_model.ollama, "chat_json") as call:
            with self.assertLogs(home_chat_model.log, level="WARNING"), self.assertRaises(core.ModelError):
                home_chat_model.ollama_model_call({"model": "m", "messages": []}, "http://[::1]x:1", environ={})
            call.assert_not_called()

    def test_the_model_call_never_goes_through_a_proxy(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from unittest import mock
        from agl.platform import home_chat_model

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                body = json.dumps({"message": {"content": "direct"}}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = {"HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}
            with mock.patch.dict("os.environ", env), mock.patch.dict("os.environ", clear=False):
                for key in ("NO_PROXY", "no_proxy"):
                    os.environ.pop(key, None)
                reply = home_chat_model.ollama_model_call(
                    {"model": "m", "messages": []}, f"http://127.0.0.1:{server.server_address[1]}", environ={})
            self.assertEqual(reply, "direct")  # a proxy at port 9 would have refused it
        finally:
            server.shutdown()
            server.server_close()

    def test_a_remote_base_is_a_generic_502_over_http(self):
        from unittest import mock
        from agl.platform import home_chat_model
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A", model="m")
            body = json.dumps({"persona_id": a["id"], "message": "hi"}).encode()
            with mock.patch.object(home_chat_model.ollama, "chat_json") as call, self.assertLogs(home_chat_model.log, "WARNING"):
                status, payload = http_layer.handle(
                    "POST", "/api/chat", body, store=store,
                    model_call=lambda r: home_chat_model.ollama_model_call(r, "http://ollama.example.com:11434", environ={}))
            self.assertEqual(status, 502)
            self.assertNotIn("example.com", json.dumps(payload))
            call.assert_not_called()

    def test_a_persona_file_of_the_wrong_shape_reads_as_empty(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A")
            (Path(d) / a["id"] / "persona.json").write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(store.list(), [])


class TestOwaspLlm(unittest.TestCase):
    """OWASP Top 10 for LLM apps: no agency, no cross-persona leak, bounded consumption, safe output."""

    def test_request_has_only_the_allowed_keys(self):
        req = core.build_chat_request({"system_prompt": "s", "model": "m"}, [], "hi")
        self.assertEqual(set(req), {"model", "messages", "max_tokens"})  # no tools, no functions, no tool_choice
        self.assertEqual(req["max_tokens"], core.MAX_REPLY_TOKENS)

    def test_only_recent_history_is_sent(self):
        rows = [{"role": "user", "content": str(i)} for i in range(core.HISTORY_WINDOW + 25)]
        req = core.build_chat_request({"system_prompt": "s"}, rows, "now")
        self.assertEqual(len(req["messages"]), 1 + core.HISTORY_WINDOW + 1)
        self.assertEqual(req["messages"][-1]["content"], "now")
        self.assertEqual(req["messages"][1]["content"], "25")

    def test_one_persona_text_never_reaches_another_personas_request(self):
        with tempfile.TemporaryDirectory() as d:
            store = PersonaStore(d)
            a = store.create("A", system_prompt="a-secret-prompt")
            b = store.create("B", system_prompt="b-prompt")
            chat_app.chat(store, lambda r: "a-secret-reply", a["id"], "a-secret-message")
            seen = []
            chat_app.chat(store, lambda r: seen.append(json.dumps(r)) or "ok", b["id"], "hello")
            self.assertNotIn("a-secret", seen[0])


WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"


class TestChatUi(unittest.TestCase):
    """The page code, read as text (no browser here). Each assertion names the exact line it guards."""

    def _read(self, *parts):
        return (WEB.joinpath(*parts)).read_text(encoding="utf-8")

    def test_model_text_is_written_as_text_never_as_markup(self):
        comp = self._read("components", "home-chat.js")
        self.assertIn('querySelector(".chat-line").textContent += data.text;', comp)
        self.assertIn('el("p", "chat-line", text)', comp)
        self.assertIn("node.textContent = String(text);", self._read("ui", "dom.js"))
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
            self.assertNotIn(bad, comp)

    def test_stop_aborts_the_request_and_says_how_far_the_reply_got(self):
        comp = self._read("components", "home-chat.js")
        self.assertIn('stopBtn.addEventListener("click", () => { if (controller) controller.abort(); });', comp)
        self.assertIn('if (ours()) showStats(bubble(), ["stopped", count(tokens, "tokens")]);', comp)

    def test_send_and_hard_reset_call_the_api_with_the_right_fields(self):
        comp = self._read("components", "home-chat.js")
        self.assertIn('const body = { persona_id: who, message: text };', comp)
        self.assertIn('body.chat_id', comp)
        self.assertIn('call("POST", "/api/chat/stream", body, mine.signal);', comp)
        self.assertIn('call("POST", "/api/chat/reset", { persona_id: who, confirm: true });', comp)
        self.assertNotIn("window.confirm(", comp)  # the question is asked on the page now, not in a browser popup
        self.assertIn('el("button", "act chat-danger-ghost", "Hard reset")', comp)
        self.assertIn('resetBtn.addEventListener("click", askReset);', comp)
        self.assertIn('yesBtn.addEventListener("click", hardReset);', comp)
        ask = comp.split("function askReset() {", 1)[1].split("\nasync function hardReset", 1)[0]
        self.assertNotIn("call(", ask)  # asking deletes nothing; only Yes calls the API

    def test_the_panel_is_mounted_in_the_page_and_the_shell(self):
        self.assertIn('data-slot="home-chat"', self._read("index.html"))
        self.assertIn('import * as homeChat from "../components/home-chat.js";', self._read("shell", "main.js"))
        self.assertIn('["home-chat", homeChat],', self._read("shell", "main.js"))


if __name__ == "__main__":
    unittest.main()
