"""A classic console window keeps its font and shows readable stand-ins for symbols it cannot draw."""

import io
import unittest
from unittest import mock

from agl.core import console_text
from agl.platform import hardware
from agl.ui import banner


class Symbols(unittest.TestCase):
    def test_symbols_get_ascii_stand_ins_and_emoji_are_dropped(self):
        self.assertEqual(console_text.plain_symbols("\u2705 done \u26a0\ufe0f \u274c \u25c6 \u2713"), "[ok] done [!] [x] * +")
        self.assertEqual(console_text.plain_symbols("\U0001f44b Goodbye \U0001f449 next"), "Goodbye -> next")

    def test_text_consolas_can_draw_stays(self):
        self.assertEqual(console_text.plain_symbols("\u25cf \u25cb \u2500 \u00b7"), "\u25cf \u25cb \u2500 \u00b7")

    def test_setup_console_translates_only_in_a_classic_console(self):
        for classic, want in ((True, "[ok] ready"), (False, "\u2705 ready")):
            stream = io.StringIO()
            with mock.patch("sys.stdout", stream), mock.patch("sys.stderr", io.StringIO()), \
                    mock.patch("sys.platform", "win32"):
                banner.setup_console(classic)
                print("\u2705 ready", end="")
            self.assertEqual(stream.getvalue(), want)


class HiddenPowerShell(unittest.TestCase):
    """powershell.exe switches a UTF-8 console to the raster font unless it gets no console of ours."""

    def test_both_ram_queries_stay_off_this_console(self):
        with mock.patch.object(hardware, "IS_WIN", True), \
                mock.patch.object(hardware, "_nvidia_rows", return_value=[]), \
                mock.patch.object(hardware.subprocess, "check_output", return_value="8") as run:
            hardware.get_hardware_profile()
            hardware.get_free_ram_gb()
        flag = getattr(hardware.subprocess, "CREATE_NO_WINDOW", 0)
        ours = [c for c in run.call_args_list if c.args[0][0] == "powershell"]
        self.assertEqual([c.kwargs.get("creationflags") for c in ours], [flag, flag])


if __name__ == "__main__":
    unittest.main()
