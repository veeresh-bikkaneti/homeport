"""The demo page opener: Windows asks the shell, everywhere else gets a file:// address."""
import os
import unittest
from unittest import mock

from agl.platform import homeport_life


class OpenFile(unittest.TestCase):
    def test_windows_asks_the_shell_to_open_the_file(self):
        page = os.path.abspath("index.html")
        with mock.patch.object(homeport_life.os, "startfile", create=True) as startfile:
            homeport_life.open_file(page, is_windows=True)
        startfile.assert_called_once_with(page)

    def test_elsewhere_the_browser_gets_a_file_address(self):
        page = os.path.abspath("index.html")
        with mock.patch.object(homeport_life.webbrowser, "open") as browser:
            homeport_life.open_file(page, is_windows=False)
        browser.assert_called_once()
        self.assertTrue(browser.call_args[0][0].startswith("file://"))


if __name__ == "__main__":
    unittest.main()
