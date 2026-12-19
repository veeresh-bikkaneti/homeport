"""The offline switch: with it on, only this PC is contacted."""
import argparse
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from agl.platform import http, hub, ollama
from agl.ui import cli_help

ROOT = Path(__file__).resolve().parents[1]
ON = {"HOMEPORT_OFFLINE": "1"}


class Fake:
    def __init__(self):
        self.calls = []

    def __call__(self, request, timeout=None):
        self.calls.append(request)
        return "reply"

    def open(self, url, timeout=None):
        return self(url, timeout)


class Offline(unittest.TestCase):
    def test_other_hosts_are_refused_before_the_opener(self):
        for url in ("https://registry.ollama.ai/v2/", "https://huggingface.co/api/models",
                    "http://127.0.0.1.evil.example/"):
            fake = Fake()
            with mock.patch.dict(os.environ, ON), self.assertRaises(http.OfflineBlocked):
                http.open_url(url, timeout=1, opener=fake)
            self.assertEqual(fake.calls, [])

    def test_loopback_still_goes_through(self):
        for url in ("http://127.0.0.1:11434/api/tags", "http://localhost:11434/", "http://[::1]:11434/"):
            with mock.patch.dict(os.environ, ON):
                self.assertEqual(http.open_url(url, timeout=1, opener=Fake()), "reply")

    def test_switch_off_changes_nothing(self):
        with mock.patch.dict(os.environ, {"HOMEPORT_OFFLINE": ""}):
            self.assertEqual(http.open_url("https://huggingface.co/", timeout=1, opener=Fake()), "reply")

    def test_callers_see_it_as_could_not_reach(self):
        self.assertTrue(issubclass(http.OfflineBlocked, http.NETWORK_ERRORS))

    def test_hub_and_ollama_go_through_the_choke_point(self):
        fake = Fake()
        with mock.patch.dict(os.environ, ON):
            self.assertEqual(hub._hf_api_model("a", "b", opener=fake), ("unknown", None))
            self.assertEqual(hub.hf_tree_files("a", "b", opener=fake, state={"offline": False}), [])
            self.assertIsNone(ollama.library_page(opener=fake))
            with self.assertRaises(http.OfflineBlocked):
                ollama.chat_json("https://example.com/v1", {}, opener=fake)
        self.assertEqual(fake.calls, [])

    def test_the_flag_turns_it_on(self):
        parser = argparse.ArgumentParser()
        for names, kwargs in cli_help.FLAGS:
            parser.add_argument(*names, **kwargs)
        with mock.patch.dict(os.environ, {"HOMEPORT_OFFLINE": ""}):
            self.assertTrue(parser.parse_args(["--offline"]).offline)
            self.assertEqual(os.environ["HOMEPORT_OFFLINE"], "1")


class OneChokePoint(unittest.TestCase):
    ALLOWED = {
        "agl/platform/http.py": "the choke point",
        "agl/platform/hub.py": "_capped wraps an opener that open_url calls after its check",
        "agl/platform/port_probe.py": "TCP connect to see whether Homeport's own port is taken",
    }
    OPENS = re.compile(r"opener\.open\(|urlopen\(|\bopener\(request|create_connection\(|HTTPS?Connection\(|\brequests\.(get|post)\(")

    def test_no_other_module_opens_a_url(self):
        found = {p.relative_to(ROOT).as_posix() for p in [*ROOT.glob("*.py"), *(ROOT / "agl").rglob("*.py")]
                 if self.OPENS.search(p.read_text(encoding="utf-8"))}
        self.assertEqual(found - set(self.ALLOWED), set())


if __name__ == "__main__":
    unittest.main()
