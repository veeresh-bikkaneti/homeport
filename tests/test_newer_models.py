"""The pure rule behind "a newer model is out, remove the old one?" (issue #331)."""
import unittest

from agl.core import newer_models as nm
from agl.core.newer_models import Model

A, B = "a" * 64, "b" * 64


def m(name, params=14.0, caps=(), size=9.0, blob=None):
    return Model(name, params_b=params, caps=caps, size_gb=size, blob=blob)


class Lineage(unittest.TestCase):
    def test_names(self):
        cases = {
            "qwen2.5:14b": ("", "qwen", (2, 5)),
            "qwen3:8b": ("", "qwen", (3,)),
            "qwen2.5:14b-ctx16k": ("", "qwen", (2, 5)),
            "qwen2.5-coder:7b": ("", "qwen-coder", (2, 5)),
            "qwen2.5vl": ("", "qwen-vl", (2, 5)),
            "llama3.2-vision": ("", "llama-vision", (3, 2)),
            "deepseek-r1:8b": ("", "deepseek-r", (1,)),
            "deepseek-v3": ("", "deepseek-v", (3,)),
            "mistral-small3.2": ("", "mistral-small", (3, 2)),
            "glm-4.7-flash:q4_k_m": ("", "glm-flash", (4, 7)),
            "phi4-mini": ("", "phi-mini", (4,)),
            "devstral-small-2:24b": ("", "devstral-small", (2,)),
            "magistral-small-2507": None,
            "gpt-oss:20b": None,
            "nomic-embed-text": None,
            "acme/qwen3:8b": ("acme", "qwen", (3,)),
            "hf.co/Bart/Qwen2.5-7B-Instruct-GGUF:Q4_K_M": ("hf.co/bart", "qwen", (2, 5)),
        }
        for name, want in cases.items():
            with self.subTest(name):
                got = nm.lineage(name)
                self.assertEqual(want, None if got is None else (got.publisher, got.family, got.version))

    def test_params_from_name(self):
        for name, want in {"llama3.1:8b": 8, "smollm2:135m": 0.135, "mixtral:8x7b": 56, "gemma3n:e4b": 4,
                           "hf.co/u/Nanbeige4.1-3B-GGUF:Q4_K_M": 3, "llama3": None}.items():
            with self.subTest(name):
                self.assertEqual(want, nm.params_from_name(name))


class Replaces(unittest.TestCase):
    def check(self, new, old, vram=16, ram=32):
        return nm.replaces(new, old, vram, ram)

    def test_higher_version_of_the_same_family(self):
        self.assertTrue(self.check(m("qwen3:14b"), m("qwen2.5:14b")))
        self.assertTrue(self.check(m("llama3.2:14b"), m("llama3.1:14b")))
        self.assertFalse(self.check(m("qwen2.5:14b"), m("qwen3:14b")))
        self.assertFalse(self.check(m("qwen3.0:14b"), m("qwen3:14b")))

    def test_other_family_publisher_or_unknown_lineage(self):
        self.assertFalse(self.check(m("qwen3-coder:14b"), m("qwen2.5:14b")))
        self.assertFalse(self.check(m("gpt-oss2:20b"), m("gpt-oss:20b")))
        self.assertFalse(self.check(m("hf.co/x/Qwen3-14B-GGUF"), m("hf.co/y/Qwen2.5-14B-GGUF")))
        self.assertTrue(self.check(m("hf.co/x/Qwen3-14B-GGUF"), m("hf.co/x/Qwen2.5-14B-GGUF")))
        self.assertFalse(self.check(m("hf.co/x/Qwen3-14B-GGUF"), m("qwen2.5:14b")))

    def test_a_small_new_model_never_outdates_a_big_one(self):
        self.assertFalse(self.check(m("qwen3:8b", 8), m("qwen2.5:14b", 14)))
        self.assertTrue(self.check(m("qwen3:12b", 11.2), m("qwen2.5:14b", 14)))
        self.assertFalse(self.check(m("qwen3", None), m("qwen2.5:14b")))
        self.assertFalse(self.check(m("qwen3:14b"), m("qwen2.5", None)))

    def test_no_known_capability_is_lost(self):
        old = m("qwen2.5:14b", caps=("tools",))
        self.assertFalse(self.check(m("qwen3:14b", caps=()), old))
        self.assertFalse(self.check(m("qwen3:14b", caps=None), old))
        self.assertTrue(self.check(m("qwen3:14b", caps=("tools", "thinking")), old))
        self.assertTrue(self.check(m("qwen3:14b", caps=("tools?",)), old))
        self.assertTrue(self.check(m("qwen3:14b", caps=None), m("qwen2.5:14b", caps=None)))

    def test_must_fit_this_pc(self):
        self.assertFalse(self.check(m("qwen3:14b", size=40), m("qwen2.5:14b"), vram=8, ram=8))
        self.assertFalse(self.check(m("qwen3:14b", size=None), m("qwen2.5:14b")))


class Suggestions(unittest.TestCase):
    ROWS = [{"name": "qwen3", "badges": ("tools",), "sizes": ("8b", "14b", "32b"), "note": ""},
            {"name": "qwen3-coder", "badges": ("tools",), "sizes": ("30b",), "note": ""},
            {"name": "gpt-oss", "badges": (), "sizes": ("20b",), "note": ""}]

    def test_library_candidates_pick_the_smallest_size_big_enough(self):
        got = nm.library_candidates(self.ROWS, [m("qwen2.5:14b")])
        self.assertEqual(["qwen3:14b"], [c.name for c in got])
        self.assertEqual((14, ("tools",)), (got[0].params_b, got[0].caps))

    def test_the_newest_comes_first_however_late_the_page_lists_it(self):
        rows = [{"name": f"qwen3.{i}", "badges": (), "sizes": ("14b",)} for i in range(1, 11)]
        self.assertEqual("qwen3.10:14b", nm.library_candidates(rows, [m("qwen2.5:14b")])[0].name)

    def test_each_installed_model_gets_a_turn_and_lost_capabilities_are_dropped(self):
        found = [m("aa3:14b"), m("aa4:14b"), m("bb2:14b"), m("cc2:14b", caps=())]
        got = nm.shortlist(found, [m("aa1:14b"), m("bb1:14b"), m("cc1:14b", caps=("tools",))])
        self.assertEqual(["aa4:14b", "bb2:14b", "aa3:14b"], [c.name for c in got])

    def test_suggest_names_what_it_replaces(self):
        got = nm.suggestions([m("qwen3:14b")], [m("qwen2.5:14b"), m("gemma2:27b", 27)], 16, 32)
        self.assertEqual([("qwen3:14b", ("qwen2.5:14b",))], [(s.model.name, s.replaces) for s in got])

    def test_nothing_when_already_installed_or_already_replaced(self):
        self.assertEqual([], nm.suggestions([m("qwen3:14b")], [m("qwen2.5:14b"), m("qwen3:14b")], 16, 32))
        self.assertEqual([], nm.suggestions([m("qwen3.5:14b")], [m("qwen3:14b"), m("qwen3.5:14b")], 16, 32))

    def test_newest_only_and_at_most_four(self):
        got = nm.suggestions([m("qwen3:14b"), m("qwen3.6:14b")], [m("qwen2.5:14b")], 16, 32)
        self.assertEqual(["qwen3.6:14b"], [s.model.name for s in got])
        families = ["aa", "bb", "cc", "dd", "ee"]
        got = nm.suggestions([m(f"{f}2:14b") for f in families], [m(f"{f}1:14b") for f in families], 16, 32)
        self.assertEqual(4, len(got))


class Removals(unittest.TestCase):
    def plan(self, installed, protected=()):
        return {r.name: r for r in nm.removal_candidates(installed, protected, 16, 32)}

    def test_only_when_the_replacement_is_installed(self):
        self.assertEqual({}, self.plan([m("qwen2.5:14b")]))
        got = self.plan([m("qwen2.5:14b"), m("qwen3:14b")])
        self.assertEqual("qwen3:14b", got["qwen2.5:14b"].replacement)

    def test_protected_names_are_left_alone(self):
        installed = [m("qwen2.5:14b"), m("qwen3:14b"), m("hf.co/u/Qwen2.5-14B-GGUF:Q4_K_M"),
                     m("hf.co/u/Qwen3-14B-GGUF:Q4_K_M")]
        got = self.plan(installed, ["QWEN2.5:14b", "qwen2.5-14b-gguf:q4_k_m"])
        self.assertEqual({}, got)

    def test_a_long_hugging_face_host_name_still_protects(self):
        installed = [m("hf.co/u/Qwen2.5-14B-GGUF:Q4_K_M"), m("hf.co/u/Qwen3-14B-GGUF:Q4_K_M")]
        self.assertEqual({}, self.plan(installed, ["huggingface.co/u/Qwen2.5-14B-GGUF:Q4_K_M"]))

    def test_the_replacement_is_never_itself_removed(self):
        installed = [m("qwen2:10b", 10), m("qwen2.5:8b", 8), m("qwen3:6b", 6.4)]
        got = self.plan(installed)
        self.assertEqual(["qwen2.5:8b"], list(got))

    def test_copies_are_each_listed_and_shared_is_marked(self):
        installed = [m("qwen2.5:14b", blob=A), m("qwen2.5:14b-ctx16k", blob=A), m("qwen3:14b", blob=B)]
        got = self.plan(installed)
        self.assertEqual(["qwen2.5:14b", "qwen2.5:14b-ctx16k"], sorted(got))
        self.assertEqual((), got["qwen2.5:14b"].shared_with)
        got = self.plan(installed, ["qwen2.5:14b-ctx16k"])
        self.assertEqual(("qwen2.5:14b-ctx16k",), got["qwen2.5:14b"].shared_with)

    def test_freed_counts_shared_weights_once_and_never_kept_ones(self):
        installed = [m("qwen2.5:14b", blob=A), m("qwen2.5:14b-ctx16k", blob=A), m("qwen3:14b", blob=B)]
        self.assertEqual(9.0, nm.freed_gb(installed, ["qwen2.5:14b", "qwen2.5:14b-ctx16k"]))
        self.assertEqual(0, nm.freed_gb(installed, ["qwen2.5:14b"]))

    def test_no_total_when_sharing_cannot_be_told(self):
        self.assertIsNone(nm.freed_gb([m("qwen2.5:14b", blob=A), m("qwen3:14b")], ["qwen2.5:14b"]))
        self.assertIsNone(nm.freed_gb([m("qwen2.5:14b"), m("qwen3:14b", blob=B)], ["qwen2.5:14b"]))
        self.assertIsNone(nm.freed_gb([m("qwen2.5:14b", size=None, blob=A)], ["qwen2.5:14b"]))


if __name__ == "__main__":
    unittest.main()
