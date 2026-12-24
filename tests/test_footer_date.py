"""With live lookups on, the built-in list's date is noise. It shows only when that list is the fallback."""
import types
import unittest

from agl.app import newer
from agl.ui import model_menu

MENU = [{"tag": "qwen2.5:14b", "installed": True, "size_gb": 9.0, "fit": "fits GPU"}]


def footer_text(env, installed):
    def lookup(*a, **k):
        raise OSError("no network")
    io = types.SimpleNamespace(installed=lambda url: installed, lookup=lookup, data_dir=lambda: None)
    ports = types.SimpleNamespace(os=types.SimpleNamespace(environ=env), newer_io=io)
    session = newer.open_session("u", 0, 8, [], ports=ports, out=lambda *a: None)  # a first run: nothing installed
    return "\n".join(model_menu.render(MENU, "qwen2.5:14b", live_list=session.live))


class FooterDate(unittest.TestCase):
    def test_no_date_on_a_first_run_with_lookups_on(self):
        self.assertNotIn("List checked", footer_text({}, []))

    def test_date_when_offline(self):
        self.assertIn("List checked", footer_text({"HOMEPORT_OFFLINE": "1", "AGL_OFFLINE": "1"}, []))

    def test_date_when_the_lookup_failed(self):
        self.assertIn("List checked", footer_text({}, [object()]))


if __name__ == "__main__":
    unittest.main()
