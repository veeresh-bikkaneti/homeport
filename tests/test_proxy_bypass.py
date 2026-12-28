"""The Windows proxy bypass list carried into NO_PROXY (#347)."""
import unittest

from agl.platform import http


def settings(**values):
    return lambda: values


def env(environ, override="", enable=1):
    read = settings(ProxyEnable=enable, ProxyOverride=override)
    return http.loopback_no_proxy(environ, system=lambda: {"http": "http://p:80"} if enable else {},
                                  bypass=lambda: http.windows_bypass(read))


class Bypass(unittest.TestCase):
    def test_hosts_and_suffix_wildcards_are_translated_and_the_rest_left_out(self):
        got = env({}, "intranet; *.corp;10.*;<local>;http://wiki.lan;a*b;10.1.2.3:8080")["NO_PROXY"].split(",")
        self.assertEqual(got, ["intranet", ".corp", "wiki.lan", "10.1.2.3:8080", *http.LOOPBACK_NO_PROXY])

    def test_an_existing_no_proxy_is_added_to_not_replaced(self):
        got = env({"NO_PROXY": "mine"}, "*.corp")["NO_PROXY"].split(",")
        self.assertEqual(got, ["mine", ".corp", *http.LOOPBACK_NO_PROXY])

    def test_a_switched_off_proxy_brings_no_bypass_list(self):
        self.assertEqual(env({}, "*.corp", enable=0)["NO_PROXY"], ",".join(http.LOOPBACK_NO_PROXY))

    def test_a_proxy_set_in_the_environment_keeps_its_own_rules(self):
        got = env({"HTTP_PROXY": "http://mine:1"}, "*.corp")["NO_PROXY"]
        self.assertEqual(got, ",".join(http.LOOPBACK_NO_PROXY))

    def test_unreadable_settings_add_nothing(self):
        def broken():
            raise OSError("no key")
        self.assertEqual(http.windows_bypass(broken), [])


if __name__ == "__main__":
    unittest.main()
