"""RC-10d: failed /api/show reads retry after FAILED_SHOW_RETRY_S; successes stay cached."""
import unittest
from types import SimpleNamespace

from agl.app import homeport_facts

QWEN = {"general.architecture": "qwen2", "qwen2.block_count": 48, "qwen2.attention.head_count": 40,
        "qwen2.attention.head_count_kv": 8, "qwen2.embedding_length": 5120, "qwen2.context_length": 131072}


class FailedShowRetry(unittest.TestCase):
    def setUp(self):
        homeport_facts._SHAPE_SEEN.clear()
        homeport_facts._KV_SEEN.clear()

    def tearDown(self):
        homeport_facts._SHAPE_SEEN.clear()
        homeport_facts._KV_SEEN.clear()

    def test_shape_failure_retries_after_window_then_caches_success(self):
        now = [100.0]
        outcomes = [OSError("ollama down"), {"model_info": QWEN}]
        calls = []

        def show(name):
            calls.append(name)
            item = outcomes.pop(0) if outcomes else {"model_info": QWEN}
            if isinstance(item, Exception):
                raise item
            return item

        ports = SimpleNamespace(ollama=SimpleNamespace(show=show))
        self.assertIsNone(homeport_facts._shape(ports, "qwen2.5:14b", clock=lambda: now[0]))
        self.assertEqual(len(calls), 1)

        # Within the retry window: cached failure, no extra /api/show call.
        now[0] += homeport_facts.FAILED_SHOW_RETRY_S - 1
        self.assertIsNone(homeport_facts._shape(ports, "qwen2.5:14b", clock=lambda: now[0]))
        self.assertEqual(len(calls), 1)

        # After the retry window: retries and caches the real shape.
        now[0] += 1
        shape = homeport_facts._shape(ports, "qwen2.5:14b", clock=lambda: now[0])
        self.assertIsNotNone(shape)
        self.assertEqual(len(calls), 2)

        # Success stays cached even far past the retry window.
        now[0] += homeport_facts.FAILED_SHOW_RETRY_S * 10
        self.assertEqual(homeport_facts._shape(ports, "qwen2.5:14b", clock=lambda: now[0]), shape)
        self.assertEqual(len(calls), 2)

    def test_kv_empty_shape_retries_after_window_then_caches_success(self):
        now = [200.0]
        outcomes = [{"model_info": {}}, {"model_info": QWEN, "parameters": "num_ctx 8192"}]
        calls = []

        def show(name):
            calls.append(name)
            return outcomes.pop(0)

        ports = SimpleNamespace(ollama=SimpleNamespace(show=show))
        self.assertIsNone(homeport_facts._kv_gib(ports, "qwen2.5:14b", 9.0, [3], clock=lambda: now[0]))
        self.assertEqual(len(calls), 1)

        now[0] += homeport_facts.FAILED_SHOW_RETRY_S - 1
        self.assertIsNone(homeport_facts._kv_gib(ports, "qwen2.5:14b", 9.0, [3], clock=lambda: now[0]))
        self.assertEqual(len(calls), 1)

        now[0] += 1
        found = homeport_facts._kv_gib(ports, "qwen2.5:14b", 9.0, [3], clock=lambda: now[0])
        self.assertIsNotNone(found)
        self.assertEqual(len(calls), 2)

        now[0] += homeport_facts.FAILED_SHOW_RETRY_S * 10
        self.assertEqual(homeport_facts._kv_gib(ports, "qwen2.5:14b", 9.0, [3], clock=lambda: now[0]), found)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
