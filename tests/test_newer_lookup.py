"""The live lookup, the installed-model reader and the delete call (issue #331). Every network piece is a fake."""
import json
import threading
import time
import unittest
from unittest import mock

from agl.core.newer_models import Model
from agl.platform import newer_lookup, ollama

DEAD = "http://127.0.0.1:9"  # never the real Ollama: a test that forgets its fake must not delete a model
BLOB = "c" * 64

PAGE = [{"name": "qwen3", "badges": ("tools",), "sizes": ("14b",), "note": ""}]
OLD = Model("qwen2.5:14b", params_b=14.8, caps=("tools",), size_gb=9.0)
OLD_HF = Model("hf.co/u/Gemma2-9B-GGUF:Q4_K_M", params_b=9, caps=(), size_gb=5.0)
HF_ROW = {"repo": "u/Gemma3-9B-GGUF", "badges": ()}


def run(installed=(OLD, OLD_HF), **kw):
    fakes = {
        "library": lambda: PAGE,
        "hf_search": lambda query: ([HF_ROW], "net"),
        "hf_files": lambda user, repo: [{"name": "gemma3-9b-Q4_K_M.gguf", "size": 5_500_000_000}],
        "size_of": lambda tag: 9_300_000_000,
        "env": {},
    }
    fakes.update(kw)
    return newer_lookup.lookup(list(installed), 16, 32, cache_dir=None, **fakes)


class Lookup(unittest.TestCase):
    def test_both_sources_give_confirmed_suggestions(self):
        got = run()
        self.assertEqual((), got.failed)
        self.assertEqual(["hf.co/u/Gemma3-9B-GGUF:Q4_K_M", "qwen3:14b"], sorted(s.model.name for s in got.suggestions))

    def test_an_unconfirmed_tag_is_never_offered(self):
        got = run([OLD], size_of=lambda tag: None)
        self.assertEqual(((), ("ollama",)), (got.suggestions, got.failed))
        got = run([OLD_HF], hf_files=lambda user, repo: [])
        self.assertEqual(((), ("huggingface",)), (got.suggestions, got.failed))

    def test_a_failing_source_is_named_and_nothing_raises(self):
        def boom():
            raise OSError("down")
        got = run(library=boom)
        self.assertEqual(("ollama",), got.failed)
        self.assertEqual(1, len(got.suggestions))
        self.assertEqual(("huggingface",), run(hf_search=lambda user: ([], "offline")).failed)
        self.assertEqual(("ollama",), run(library=lambda: []).failed)

    def test_one_total_deadline(self):
        release = threading.Event()
        self.addCleanup(release.set)
        started = time.monotonic()
        got = run(library=lambda: release.wait(30), deadline=0.3)
        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual(("ollama",), got.failed)
        self.assertEqual(["hf.co/u/Gemma3-9B-GGUF:Q4_K_M"], [s.model.name for s in got.suggestions])

    def test_a_slow_confirmation_shares_the_deadline(self):
        release = threading.Event()
        self.addCleanup(release.set)
        got = run([OLD], size_of=lambda tag: release.wait(30), deadline=0.3)
        self.assertEqual(((), ("ollama",)), (got.suggestions, got.failed))

    def test_each_publisher_and_family_is_searched_and_partial_results_are_kept(self):
        asked = []

        def search(query):
            asked.append(query)
            return ([HF_ROW], "net") if query == "u/gemma" else ([], "offline")
        got = run([OLD_HF, Model("hf.co/u/Qwen2.5-7B-GGUF:Q4_K_M", params_b=7)], hf_search=search)
        self.assertEqual(["u/gemma", "u/qwen"], sorted(asked))
        self.assertEqual((("huggingface",), 1), (got.failed, len(got.suggestions)))

    def test_offline_makes_no_request(self):
        calls = []
        got = run(env={"HOMEPORT_OFFLINE": "1"}, library=lambda: calls.append(1),
                  hf_search=lambda user: calls.append(2))
        self.assertEqual(([], ("ollama", "huggingface"), ()), (calls, got.failed, got.suggestions))

    def test_no_hugging_face_models_means_no_hugging_face_request(self):
        calls = []
        got = run([OLD], hf_search=lambda user: calls.append(user))
        self.assertEqual(([], ()), (calls, got.failed))


class Reply:
    status = 200

    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")

    def read(self, *a):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class InstalledReader(unittest.TestCase):
    def test_weight_blob_params_and_badges_come_from_show(self):
        def opener(request, timeout=None):
            if request.full_url.endswith("/api/tags"):
                return Reply({"models": [{"name": "qwen2.5:14b", "size": 9_000_000_000,
                                          "capabilities": ["completion", "tools"]}]})
            return Reply({"modelfile": f"# x\nFROM C:\\m\\blobs\\sha256-{BLOB}\nFROM /b/sha256-{'d' * 64}\n",
                          "model_info": {"general.parameter_count": 14_000_000_000}})
        got = newer_lookup.installed(DEAD, opener=opener)
        self.assertEqual([Model("qwen2.5:14b", params_b=14.0, caps=("tools",), size_gb=9.0, blob=BLOB)], got)

    def test_unreadable_show_leaves_the_blob_unknown(self):
        def opener(request, timeout=None):
            if request.full_url.endswith("/api/tags"):
                return Reply({"models": [{"name": "qwen2.5:14b"}]})
            raise OSError("no")
        got = newer_lookup.installed(DEAD, opener=opener)
        self.assertEqual((None, 14, None), (got[0].blob, got[0].params_b, got[0].caps))


class InstalledDeadline(unittest.TestCase):
    def test_stops_asking_show_once_the_time_is_up(self):
        rows = {name: {"name": name, "caps": [], "size_gb": 1.0} for name in ("a:1", "b:1", "c:1")}
        ticks = iter([0.0, 1.0, 9.0, 9.0])
        with mock.patch.object(newer_lookup.ollama, "installed_details", return_value=rows), \
                mock.patch.object(newer_lookup.ollama, "show", return_value={}) as show:
            got = newer_lookup.installed("http://x", clock=lambda: next(ticks))
        self.assertEqual((show.call_count, [m.name for m in got]), (1, ["a:1", "b:1", "c:1"]))


class Delete(unittest.TestCase):
    def test_one_delete_request_for_one_tag(self):
        seen = []

        def opener(request, timeout=None):
            seen.append((request.get_method(), request.full_url, json.loads(request.data)))
            return Reply({})
        self.assertIsNone(ollama.delete_model("qwen2.5:14b", DEAD, opener=opener))
        self.assertEqual([("DELETE", f"{DEAD}/api/delete", {"model": "qwen2.5:14b"})], seen)

    def test_failure_is_reported_not_raised(self):
        def opener(request, timeout=None):
            raise OSError("refused")
        self.assertIn("refused", ollama.delete_model("qwen2.5:14b", DEAD, opener=opener))

    def test_a_blank_tag_sends_nothing(self):
        seen = []
        self.assertTrue(ollama.delete_model("  ", DEAD, opener=lambda *a, **k: seen.append(1)))
        self.assertEqual([], seen)


if __name__ == "__main__":
    unittest.main()
