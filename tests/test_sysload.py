"""agl/platform/sysload.py: CPU load and RAM in use from stdlib reads, with cached deltas (contract section 7)."""

import unittest

from agl.platform import sysload


class ParseTests(unittest.TestCase):
    def test_proc_stat_counts_idle_and_iowait_as_idle(self):
        text = "cpu  100 0 50 800 100 0 0 0 0 0\ncpu0 1 2 3 4\n"
        self.assertEqual(sysload.parse_proc_stat(text), (900, 1050))

    def test_meminfo_is_total_minus_available_in_bytes(self):
        text = "MemTotal:       16000 kB\nMemFree:  100 kB\nMemAvailable:    6000 kB\n"
        self.assertEqual(sysload.parse_meminfo(text), (10000 * 1024, 16000 * 1024))

    def test_meminfo_without_available_is_not_reported(self):
        self.assertIsNone(sysload.parse_meminfo("MemTotal: 16000 kB\n"))


class CpuPercentTests(unittest.TestCase):
    def test_busy_share_between_two_samples(self):
        self.assertEqual(sysload.cpu_percent((100, 1000), (150, 1200)), 75.0)

    def test_no_previous_sample_or_no_time_passed_is_not_reported(self):
        self.assertIsNone(sysload.cpu_percent(None, (1, 2)))
        self.assertIsNone(sysload.cpu_percent((1, 2), (1, 2)))


class SamplerTests(unittest.TestCase):
    def test_first_reading_has_no_cpu_and_later_ones_use_the_cached_window(self):
        times = iter([(100, 1000), (150, 1200)])
        clock = iter([0.0, 2.0])
        sampler = sysload.Sampler(read_cpu=lambda: next(times), read_mem=lambda: (2_000, 8_000),
                                  clock=lambda: next(clock), ttl=1.0)
        first = sampler.sample()
        self.assertIsNone(first["cpu_pct"])
        self.assertEqual(first["ram_used"], 2_000)
        self.assertEqual(sampler.sample()["cpu_pct"], 75.0)

    def test_inside_the_ttl_the_reader_is_not_called_again(self):
        calls = []

        def cpu():
            calls.append(1)
            return (1, 2)

        sampler = sysload.Sampler(read_cpu=cpu, read_mem=lambda: None, clock=lambda: 0.0, ttl=5.0)
        sampler.sample()
        sampler.sample()
        self.assertEqual(len(calls), 1)

    def test_a_failing_reader_gives_none_not_an_error(self):
        def broken():
            raise OSError("no counter")

        sampler = sysload.Sampler(read_cpu=broken, read_mem=broken, clock=lambda: 0.0, ttl=1.0)
        self.assertEqual(sampler.sample(), {"cpu_pct": None, "ram_used": None, "ram_total": None})


if __name__ == "__main__":
    unittest.main()
