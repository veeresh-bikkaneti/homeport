import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agl.core import menu as core_menu  # noqa: E402
from agl.platform import hub, registry  # noqa: E402
from agl.ui import model_menu  # noqa: E402


class FitLabel(unittest.TestCase):
    def test_16gb_gpu_128gb_ram(self):
        self.assertEqual(core_menu.fit_label(13.8, 16, 128), "gpu")
        self.assertEqual(core_menu.fit_label(17.7, 16, 128), "split")

    def test_cpu_only_small_box_hides_big_models(self):
        self.assertEqual(core_menu.fit_label(15.2, 0, 8), "too big")


class BuildMenu(unittest.TestCase):
    def test_installed_first_and_not_repeated_in_catalog(self):
        menu = core_menu.build_menu(["qwen3.6:27b", "gemma2:27b"], 16, 128)
        self.assertEqual([m["tag"] for m in menu[:2]], ["gemma2:27b", "qwen3.6:27b"])
        self.assertTrue(all(m["installed"] for m in menu[:2]))
        self.assertEqual([m["tag"] for m in menu].count("qwen3.6:27b"), 1)

    def test_too_big_models_are_left_out(self):
        tags = [m["tag"] for m in core_menu.build_menu([], 8, 16)]
        self.assertNotIn("laguna-xs.2:latest", tags)
        self.assertIn("gpt-oss:20b", tags)

    def test_implicit_latest_tag_counts_as_installed(self):
        menu = core_menu.build_menu(["laguna-xs.2"], 16, 128)
        self.assertEqual([m["tag"] for m in menu].count("laguna-xs.2:latest"), 0)


class Choose(unittest.TestCase):
    MENU = core_menu.build_menu(["qwen2.5:14b"], 16, 128)

    def pick(self, *answers, default="qwen2.5:14b"):
        feed = iter(answers)
        out = []
        tag = model_menu.choose(self.MENU, default, input_fn=lambda _="": next(feed), out=out.append)
        return tag, out

    def test_enter_keeps_current(self):
        self.assertEqual(self.pick("")[0], "qwen2.5:14b")

    def test_number_picks_menu_row(self):
        self.assertEqual(self.pick("2")[0], self.MENU[1]["tag"])

    def test_custom_tag_is_accepted(self):
        self.assertEqual(self.pick("qwen3.9:30b")[0], "qwen3.9:30b")

    def test_a_yes_or_no_is_not_a_model_name_and_asks_again(self):
        tag, out = self.pick("y", "")
        self.assertEqual(tag, "qwen2.5:14b")
        self.assertIn("  That looks like a yes/no answer. Type a number, a model tag, or press Enter for qwen2.5:14b.", out)

    def test_yes_no_in_any_case_with_spaces_then_a_number_picks_that_row(self):
        for answer in ("NO", " Yes ", "n", "y"):
            with self.subTest(answer=answer):
                self.assertEqual(self.pick(answer, "2")[0], self.MENU[1]["tag"])

    def test_eof_after_a_yes_behaves_like_eof_today(self):
        answers = iter(["y"])

        def input_fn(_=""):
            try:
                return next(answers)
            except StopIteration:
                raise EOFError

        out = []
        self.assertEqual(model_menu.choose(self.MENU, "qwen2.5:14b", input_fn=input_fn, out=out.append), "qwen2.5:14b")
        self.assertEqual(sum("yes/no" in line for line in out), 1)

    def test_three_yes_no_answers_use_up_the_tries_and_fall_back(self):
        self.assertEqual(self.pick("y", "n", "yes")[0], "qwen2.5:14b")

    def test_out_of_range_reasks_then_falls_back_after_three(self):
        tag, out = self.pick("99", "0", "-1")
        self.assertEqual(tag, "qwen2.5:14b")
        self.assertGreaterEqual(sum("Pick 1 to" in line for line in out), 2)

    def test_eof_falls_back(self):
        def boom(_=""):
            raise EOFError
        self.assertEqual(model_menu.choose(self.MENU, "qwen2.5:14b", input_fn=boom, out=lambda *_: None), "qwen2.5:14b")

    def test_ctrl_c_is_not_an_answer(self):
        """Ctrl+C means stop. It must reach the caller instead of quietly picking the default."""
        def ctrl_c(_=""):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            model_menu.choose(self.MENU, "qwen2.5:14b", input_fn=ctrl_c, out=lambda *_: None)

    def test_menu_text_says_it_is_untested_and_shows_sizes(self):
        text = "\n".join(model_menu.render(self.MENU, "qwen2.5:14b"))
        self.assertIn(f"List checked {core_menu.CATALOG_VERIFIED}", text)
        self.assertIn(" GB ", text)


class Recommended(unittest.TestCase):
    def test_recommended_row_comes_first_and_is_not_repeated(self):
        menu = core_menu.build_menu([], 0, 32, recommended="gpt-oss:20b")
        self.assertEqual(menu[0]["tag"], "gpt-oss:20b")
        self.assertEqual([m["tag"] for m in menu].count("gpt-oss:20b"), 1)
        self.assertIn("recommended for this PC", menu[0]["note"])
        self.assertIsNone(menu[0]["size_gb"])

    def test_row_without_a_size_renders_as_size_unknown_not_a_crash(self):
        menu = core_menu.build_menu([], 0, 32, recommended="llama3.2:3b")
        self.assertIn("size unknown", "\n".join(model_menu.render(menu, "llama3.2:3b")))

    def test_recommended_that_is_already_installed_is_not_added_again(self):
        menu = core_menu.build_menu(["llama3.2:3b"], 0, 32, recommended="llama3.2:3b")
        self.assertEqual([m["tag"] for m in menu].count("llama3.2:3b"), 1)


class SmallFixes(unittest.TestCase):
    def test_empty_menu_without_default_does_not_promise_row_one(self):
        text = "\n".join(model_menu.render([], None))
        self.assertIn("automatic pick", text)
        self.assertNotIn("picks 1", text)

    def test_typed_tag_is_lowercased(self):
        menu = core_menu.build_menu([], 16, 128)
        got = model_menu.choose(menu, "a:1", input_fn=lambda _="": "Qwen3:8B", out=lambda *_: None)
        self.assertEqual(got, "qwen3:8b")


def _hub_reply(files, status=200):
    """A pretend huggingface.co/api/models/... reply for urllib.request.urlopen."""
    import io
    import json
    import urllib.error
    if status != 200:
        return urllib.error.HTTPError("https://huggingface.co/api/models/x/y", status, "err", {}, io.BytesIO(b""))
    body = json.dumps({"id": "x/y", "siblings": [{"rfilename": f} for f in files]}).encode()
    reply = mock.MagicMock()
    reply.__enter__.return_value.read.return_value = body
    return reply


class HuggingFace(unittest.TestCase):
    FILES = ["README.md", "Nanbeige4.1-3B.Q4_K_M.gguf", "Nanbeige4.1-3B.Q8_0.gguf", "Nanbeige4.1-3B.IQ4_XS.gguf",
             "Nanbeige4.1-3B.f16.gguf"]

    def check(self, tag, reply):
        effect = reply if isinstance(reply, BaseException) else None
        with mock.patch.object(hub._HF_OPENER, "open", side_effect=effect, return_value=None if effect else reply):
            return hub.hf_check(tag)

    def test_tag_shapes(self):
        self.assertTrue(core_menu.is_hf_tag("hf.co/a/b:q4_k_m"))
        self.assertTrue(core_menu.is_hf_tag("HuggingFace.co/a/b"))
        self.assertFalse(core_menu.is_hf_tag("qwen3.6:27b"))
        self.assertEqual(core_menu.parse_hf_tag("hf.co/mradermacher/Nanbeige4.1-3B-GGUF:Q4_K_M"),
                         ("mradermacher", "Nanbeige4.1-3B-GGUF", "Q4_K_M"))
        self.assertEqual(core_menu.parse_hf_tag("huggingface.co/a/b"), ("a", "b", None))
        for bad in ("hf.co/justone", "hf.co/a/b/c", "hf.co//b", "qwen3.6:27b"):
            self.assertIsNone(core_menu.parse_hf_tag(bad), bad)

    def test_repo_that_exists_is_ok_with_or_without_a_quant(self):
        self.assertEqual(self.check("hf.co/x/y", _hub_reply(self.FILES)), ("ok", None))
        self.assertEqual(self.check("hf.co/x/y:q4_k_m", _hub_reply(self.FILES)), ("ok", None))
        self.assertEqual(self.check("hf.co/x/y:IQ4_XS", _hub_reply(self.FILES)), ("ok", None))

    def test_404_means_missing(self):
        self.assertEqual(self.check("hf.co/x/nope", _hub_reply([], status=404)), ("missing", None))

    def test_offline_and_private_are_unknown_not_refused(self):
        self.assertEqual(self.check("hf.co/x/y", OSError("no network")), ("unknown", None))
        self.assertEqual(self.check("hf.co/x/y", _hub_reply([], status=401)), ("unknown", None))
        self.assertEqual(self.check("hf.co/x/y", _hub_reply([], status=500)), ("unknown", None))

    def test_a_quant_the_repo_does_not_have_lists_the_ones_it_has(self):
        status, have = self.check("hf.co/x/y:q5_k_m", _hub_reply(self.FILES))
        self.assertEqual(status, "no_quant")
        self.assertEqual(have, ["F16", "IQ4_XS", "Q4_K_M", "Q8_0"])

    def test_a_repo_with_no_gguf_files_has_no_quants(self):
        self.assertEqual(self.check("hf.co/x/y:q4_k_m", _hub_reply(["model.safetensors"])), ("no_quant", []))

    def test_bad_shape_never_touches_the_network(self):
        with mock.patch.object(hub._HF_OPENER, "open", side_effect=AssertionError("no network")):
            self.assertEqual(hub.hf_check("hf.co/justone"), ("bad_tag", None))

    def test_the_hub_check_only_sends_the_repo_name(self):
        with mock.patch.object(hub._HF_OPENER, "open", return_value=_hub_reply(self.FILES)) as call:
            hub.hf_check("hf.co/x/y:q4_k_m")
        self.assertEqual(call.call_args.args[0], "https://huggingface.co/api/models/x/y")


class HuggingFaceMenu(unittest.TestCase):
    def test_ollama_menu_ends_with_the_hugging_face_row_and_lists_nanbeige(self):
        menu = core_menu.build_menu(["qwen2.5:14b"], 16, 128)
        self.assertTrue(menu[-1].get("hf"))
        self.assertIn("Search Hugging Face", "\n".join(model_menu.render(menu, "qwen2.5:14b")))
        nb = [m for m in menu if m["tag"].startswith("hf.co/mradermacher/nanbeige4.1-3b-gguf")]
        self.assertEqual(len(nb), 1)
        self.assertTrue(core_menu.is_hf_tag(nb[0]["tag"]) and core_menu.parse_hf_tag(nb[0]["tag"])[2] == "q4_k_m")

    def test_openai_backend_has_only_what_the_server_lists(self):
        menu = core_menu.build_menu(["lm-model-a", "lm-model-b"], 16, 128, backend="openai", recommended="qwen2.5-coder:7b")
        self.assertEqual([m["tag"] for m in menu], ["lm-model-a", "lm-model-b"])
        self.assertFalse(any(m.get("hf") for m in menu))
        text = "\n".join(model_menu.render(menu, "lm-model-a", backend="openai"))
        self.assertNotIn("Hugging Face", text)
        self.assertIn("a model id your server lists", text)
        self.assertNotIn("Ollama tag", text)

    def test_picking_the_hf_row_asks_for_a_tag_and_returns_it_lowercased(self):
        menu = core_menu.build_menu(["qwen2.5:14b"], 16, 128)
        row = "h"
        answers = iter([row, "HF.co/User/Repo:Q4_K_M"])
        got = model_menu.choose(menu, "qwen2.5:14b", input_fn=lambda _="": next(answers), out=lambda *_: None)
        self.assertEqual(got, "hf.co/user/repo:q4_k_m")

    def test_hf_row_with_a_blank_or_wrong_answer_keeps_the_default(self):
        menu = core_menu.build_menu(["qwen2.5:14b"], 16, 128)
        row = "h"  # the Hugging Face path is the letter h, not a row number
        for typed in ("", "not-a-hf-tag", "qwen3.6:27b"):
            answers = iter([row, typed, typed, typed])
            got = model_menu.choose(menu, "qwen2.5:14b", input_fn=lambda _="": next(answers), out=lambda *_: None)
            self.assertEqual(got, "qwen2.5:14b", typed)

    def test_the_placeholder_row_is_never_the_fallback(self):
        menu = [m for m in core_menu.build_menu([], 0, 0, catalog=[]) ]
        self.assertEqual(model_menu.choose(menu, None, input_fn=lambda _="": "", out=lambda *_: None), None)


class TagExists(unittest.TestCase):
    def test_other_registry_is_unknown_and_never_asks_ollama(self):
        # tag_exists swallows exceptions, so a raising mock would pass vacuously; assert on calls instead.
        with mock.patch.object(registry._OPENER, "open") as opened:
            self.assertIsNone(registry.tag_exists("hf.co/a/b:q4"))
            self.assertIsNone(registry.tag_exists("registry.example.com/team/model:1"))
        opened.assert_not_called()

    def test_plain_and_namespaced_ollama_tags_still_hit_the_registry(self):
        with mock.patch.object(registry._OPENER, "open") as opened:
            self.assertTrue(registry.tag_exists("qwen3.6:27b"))
            self.assertTrue(registry.tag_exists("someuser/mymodel:1"))
        self.assertEqual(opened.call_count, 2)

    def test_offline_is_unknown_not_false(self):
        with mock.patch.object(registry._OPENER, "open", side_effect=OSError("offline")):
            self.assertIsNone(registry.tag_exists("qwen3.6:27b"))


class MenuBadges(unittest.TestCase):
    """Badges sit AFTER the bracket, so the row still starts with its number and tag."""

    def rows(self, menu, default=None):
        return model_menu.render(menu, default)

    def test_installed_rows_show_what_ollama_said(self):
        menu = core_menu.build_menu(["qwen3:8b"], 16, 128, badges={"qwen3:8b": ("tools", "thinking")})
        self.assertEqual(menu[0]["badges"], ("tools", "thinking"))
        line = next(l for l in self.rows(menu) if "qwen3:8b" in l)
        # v1.2.5: one word per row (tools or chat only); the model keeps all its badges, the menu shows one.
        self.assertRegex(line.strip(), r"^1\s+qwen3:8b\b.*\bedits files\s*$")

    def test_unknown_badges_show_nothing_rather_than_a_guess(self):
        menu = core_menu.build_menu(["old:1b"], 16, 128, badges={})
        self.assertEqual(menu[0]["badges"], ())
        self.assertNotIn("(", next(l for l in self.rows(menu) if "old:1b" in l))

    def test_catalog_rows_carry_the_curated_badges_and_guesses_keep_their_question_mark(self):
        menu = {m["tag"]: m for m in core_menu.build_menu([], 16, 128)}
        self.assertIn("tools", menu["gpt-oss:20b"]["badges"])
        self.assertIn("tools?", menu["qwen3.8:27b"]["badges"])
        row = model_menu._row_line(1, menu["qwen3.8:27b"], None, 20)  # hidden behind "More downloads", so format it directly
        # v1.2.5: the main list drops guessed "?" badges (the Hugging Face list keeps them), so the row says nothing.
        self.assertNotIn("?", row)
        self.assertNotIn("tools", row)

    def test_a_coding_name_gets_a_coding_badge_once(self):
        menu = core_menu.build_menu(["qwen2.5-coder:7b"], 16, 128, badges={"qwen2.5-coder:7b": ("tools", "coding")})
        self.assertEqual(menu[0]["badges"].count("coding"), 1)

    def test_rows_stay_alphabetical_whatever_the_badges(self):
        menu = core_menu.build_menu(["zeta:1", "alpha:1"], 16, 128, badges={"zeta:1": ("tools",)})
        self.assertEqual([m["tag"] for m in menu[:2]], ["alpha:1", "zeta:1"])

    def test_library_rows_are_added_once_and_never_duplicate_an_installed_or_catalog_model(self):
        lib = [{"tag": "newmodel:7b", "badges": ("tools",), "note": "n"}, {"tag": "newmodel:7b"}, {"tag": "gpt-oss:20b"}]
        tags = [m["tag"] for m in core_menu.build_menu([], 16, 128, library=lib)]
        self.assertEqual(tags.count("newmodel:7b"), 1)
        self.assertEqual(tags.count("gpt-oss:20b"), 1)


class MediaSection(unittest.TestCase):
    MEDIA = [{"tag": "x/z-image-turbo", "badges": ("image",), "note": "text to image",
              "hint": 'Run it with: ollama run x/z-image-turbo "a red fox"'}]

    def menu(self):
        return core_menu.build_menu(["qwen3:8b"], 16, 128, media=self.MEDIA)

    def media_n(self, menu):
        return "i"

    def test_media_row_comes_before_the_hf_row_which_stays_last(self):
        menu = core_menu._visible(self.menu())
        self.assertTrue(menu[-1].get("hf"))
        self.assertTrue(menu[-2].get("media_row"))

    def test_media_rows_never_show_in_the_main_render(self):
        lines = model_menu.render(core_menu.build_menu([], 16, 128, media=self.MEDIA * 2), None)
        text = "\n".join(lines)
        self.assertNotIn("x/z-image-turbo", text)
        self.assertEqual(sum("Image and video" in l for l in lines), 1)

    def test_media_pick_then_a_number_then_enter_keeps_the_default_with_no_bad_try(self):
        menu = self.menu()
        n = self.media_n(menu)
        feed, out, res = iter([n, "1", ""]), [], {}
        feed = iter([n, "1", "", ""])  # media row, media number, back to the main list, Enter keeps
        got = model_menu.choose(menu, "qwen3:8b", input_fn=lambda _="": next(feed), out=out.append, result=res)
        self.assertEqual((got, res["how"]), ("qwen3:8b", "enter"))
        self.assertTrue(any('ollama run x/z-image-turbo "a red fox"' in l for l in out))
        self.assertFalse(any("Pick 1 to" in l or "No valid pick" in l for l in out))
        self.assertGreaterEqual(sum("ON THIS PC" in l for l in out), 2)  # the main list was reprinted

    def test_loader_is_not_called_until_the_media_row_is_picked(self):
        calls = []
        menu = core_menu.build_menu(["qwen3:8b"], 16, 128, media=lambda: calls.append(1) or self.MEDIA)
        feed = iter([""])
        model_menu.choose(menu, "qwen3:8b", input_fn=lambda _="": next(feed), out=lambda *_: None)
        self.assertEqual(calls, [])
        feed = iter([self.media_n(menu), "", ""])
        model_menu.choose(menu, "qwen3:8b", input_fn=lambda _="": next(feed), out=lambda *_: None)
        self.assertEqual(calls, [1])

    def test_a_media_row_is_never_the_fallback_when_there_is_no_default(self):
        menu = core_menu.build_menu([], 16, 128, media=self.MEDIA, catalog=[])
        out = []
        got = model_menu.choose(menu, None, input_fn=lambda _="": "", out=out.append)
        self.assertIsNone(got)  # nothing but a media row and the HF placeholder: no pick, never the media row

    def test_many_media_picks_are_not_bad_tries(self):
        menu = self.menu()
        feed = iter([self.media_n(menu), "1", "1", "1", "1", "", ""])
        res = {}
        got = model_menu.choose(menu, "qwen3:8b", input_fn=lambda _="": next(feed), out=lambda l: None, result=res)
        self.assertEqual((got, res["how"]), ("qwen3:8b", "enter"))

    def test_installed_rows_do_not_repeat_already_on_this_machine(self):
        text = "\n".join(model_menu.render(core_menu.build_menu(["a:1", "b:2", "c:3"], 16, 128), "a:1"))
        self.assertNotIn("already on this machine", text)
        self.assertEqual(text.count("ON THIS PC"), 1)

    def test_more_downloads_hides_catalog_rows_past_three_and_lists_them_on_request(self):
        menu = core_menu.build_menu([], 24, 128)
        shown = [m for m in core_menu._visible(menu) if core_menu._is_pick(m)]
        self.assertEqual(len(shown), core_menu.TOP_DOWNLOADS)
        hidden = [m["tag"] for m in menu if m.get("hidden")]
        self.assertTrue(hidden)
        main = "\n".join(model_menu.render(menu, None))
        self.assertIn(f"More downloads ({len(hidden)})", main)
        self.assertNotIn(hidden[0], main)
        more_n = "m"
        out = []
        feed = iter([more_n, "1"])
        got = model_menu.choose(menu, None, input_fn=lambda _="": next(feed), out=out.append)
        self.assertEqual(got, hidden[0])


class HfSearchAtTheMenu(unittest.TestCase):
    RESULTS = [{"repo": "Org/Fast-GGUF", "badges": ("tools?",), "downloads": 12345},
               {"repo": "org/Other", "badges": (), "downloads": None}]

    def ask(self, answers, search):
        feed, out, seen = iter(answers), [], []

        def fake_search(words):
            seen.append(words)
            return search

        got = model_menu._ask_hf_tag(lambda p="": next(feed), out.append, "fallback:1", fake_search)
        return got, out, seen

    def test_words_are_searched_and_a_pick_becomes_an_hf_tag(self):
        got, out, seen = self.ask(["Fast coder", "1"], self.RESULTS)
        self.assertEqual(got, "hf.co/org/fast-gguf")
        self.assertEqual(seen, ["fast coder"])
        text = "\n".join(out)
        self.assertIn("Org/Fast-GGUF  (tools?)  12,345 downloads", text)
        self.assertIn("a ? after a badge is a guess", text)

    def test_a_real_hf_tag_is_taken_as_typed_without_searching(self):
        got, _, seen = self.ask(["hf.co/u/r:q4_k_m"], self.RESULTS)
        self.assertEqual((got, seen), ("hf.co/u/r:q4_k_m", []))

    def test_no_results_says_so_and_asks_again(self):
        got, out, _ = self.ask(["nothing here", ""], [])
        self.assertEqual(got, "fallback:1")
        self.assertTrue(any("No GGUF models found" in l for l in out))

    def test_enter_at_the_result_list_goes_back_and_a_bad_number_is_not_a_pick(self):
        self.assertEqual(self.ask(["words", "", ""], self.RESULTS)[0], "fallback:1")
        self.assertEqual(self.ask(["words", "99", ""], self.RESULTS)[0], "fallback:1")

    def test_a_bare_yes_or_no_is_not_searched(self):
        got, out, seen = self.ask(["yes", ""], self.RESULTS)
        self.assertEqual((got, seen), ("fallback:1", []))

    def test_without_a_search_function_words_are_still_refused_like_before(self):
        feed, out = iter(["some words", ""]), []
        self.assertEqual(model_menu._ask_hf_tag(lambda p="": next(feed), out.append, "fb"), "fb")
        self.assertTrue(any("not a Hugging Face tag" in l for l in out))

    def test_eof_while_picking_a_result_goes_back(self):
        answers = iter(["words"])

        def input_fn(prompt=""):
            try:
                return next(answers)
            except StopIteration:
                raise EOFError

        got = model_menu._ask_hf_tag(input_fn, lambda l: None, "fb", lambda words: self.RESULTS)
        self.assertEqual(got, "fb")


class TreePages(unittest.TestCase):
    """hf_tree_files follows next-page links, but never past max_pages: a partial list would undercount split quants."""

    class _Page:
        def __init__(self, rows, link=""):
            self.body, self.headers = json.dumps(rows).encode(), {"Link": link}

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def pages(self, n):
        nxt = '<https://huggingface.co/api/models/u/r/tree/main?cursor=%d>; rel="next"'
        return [self._Page([{"type": "file", "path": f"m-Q4_K_M-0000{i}-of-0000{n}.gguf", "size": 1}], nxt % i)
                for i in range(1, n + 1)]

    def test_more_pages_than_the_cap_gives_nothing(self):
        with mock.patch.object(hub._HF_OPENER, "open", side_effect=self.pages(8)):
            self.assertEqual(hub.hf_tree_files("u", "r", max_pages=5), [])

    def test_pages_within_the_cap_are_all_read(self):
        last = self._Page([{"type": "file", "path": "m-Q4_K_M-00003-of-00003.gguf", "size": 1}])
        first_two = self.pages(2)
        with mock.patch.object(hub._HF_OPENER, "open", side_effect=first_two + [last]):
            got = hub.hf_tree_files("u", "r", max_pages=5)
        self.assertEqual(len(got), 3)


class FitFree(unittest.TestCase):
    """The fit rule against FREE memory: size x 1.2 in VRAM is a GPU fit, else it can spill into 70% of free RAM."""

    def fit(self, size, vram, ram):
        return core_menu.fit_label(size, vram, ram, headroom=core_menu.FIT_HEADROOM)

    def test_gpu_fit_needs_twenty_percent_headroom(self):
        self.assertEqual(self.fit(13.3, 16, 0), "gpu")   # 13.3 x 1.2 = 15.96
        self.assertEqual(self.fit(13.4, 16, 0), "too big")  # 16.08: no RAM to spill into

    def test_cpu_only_split_fit_is_labelled_slow(self):
        self.assertEqual(self.fit(15.2, 0, 128), "split")  # 18.2 <= 0.7 x 128
        self.assertIn("CPU", model_menu.FIT_TEXT["split"])  # v1.2.4: "part on CPU", short on purpose

    def test_nothing_free_fits_nothing(self):
        self.assertEqual(self.fit(1.0, 0, 0), "too big")

    def test_the_old_total_vram_default_is_unchanged(self):
        self.assertEqual(core_menu.fit_label(13.8, 16, 128), "gpu")  # 13.8 x 1.11 = 15.3: the old 90% rule



class HugeNumbers(unittest.TestCase):
    """int() refuses 4300+ digits; a typed number that long must be a polite no, not a crash."""

    def test_choose_treats_a_huge_number_as_out_of_range(self):
        menu = core_menu.build_menu(["a:1"], 16, 128)
        feed, out = iter(["1" * 5000, "", ""]), []
        got = model_menu.choose(menu, "a:1", input_fn=lambda _="": next(feed), out=out.append)
        self.assertEqual(got, "a:1")
        self.assertTrue(any("Pick 1 to" in l for l in out))

    def test_a_huge_number_at_the_search_list_goes_back(self):
        rows = [{"repo": "org/r", "badges": (), "downloads": 1}]
        self.assertIsNone(model_menu._search_pick(rows, lambda _="": "9" * 5000, lambda l: None))

    def test_a_normal_number_still_works_at_the_search_list(self):
        rows = [{"repo": "Org/R", "badges": (), "downloads": 1}]
        self.assertEqual(model_menu._search_pick(rows, lambda _="": "1", lambda l: None), "hf.co/org/r")


class HfRowHow(unittest.TestCase):
    """choose() reports how it ended (result["how"]) even when the Hugging Face row, or a row under it, did the answering."""
    MEDIA = [{"tag": "x/z-image-turbo", "badges": ("image",), "note": "text to image",
              "hint": 'Run it with: ollama run x/z-image-turbo "a red fox"'}]

    def menu(self):
        return core_menu.build_menu(["qwen3:8b"], 16, 128, media=self.MEDIA)

    def number(self, menu, tag):
        if tag == core_menu.HF_ROW_TAG:
            return "h"
        if tag == core_menu.MORE_ROW_TAG:
            return "m"
        if tag == core_menu.MEDIA_ROW_TAG:
            return "i"
        return [m["tag"] for m in core_menu._visible(menu)].index(tag) + 1

    def ask(self, menu, answers):
        feed = iter(answers)

        def input_fn(_prompt=""):
            try:
                return next(feed)
            except StopIteration:
                raise EOFError

        res = {}
        model_menu.choose(menu, "qwen3:8b", input_fn=input_fn, out=[].append, result=res)
        return res["how"]

    def test_hf_row_then_blank_reports_enter(self):
        menu = self.menu()
        self.assertEqual(self.ask(menu, [str(self.number(menu, core_menu.HF_ROW_TAG)), ""]), "enter")

    def test_hf_row_then_end_of_input_reports_eof(self):
        menu = self.menu()
        self.assertEqual(self.ask(menu, [str(self.number(menu, core_menu.HF_ROW_TAG))]), "eof")

    def test_hf_row_then_three_bad_words_reports_gave_up(self):
        menu = self.menu()
        self.assertEqual(self.ask(menu, [str(self.number(menu, core_menu.HF_ROW_TAG)), "foo", "foo", "foo"]), "gave_up")

    def test_more_downloads_row_then_back_then_blank_reports_enter(self):
        menu = self.menu()
        self.assertEqual(self.ask(menu, [str(self.number(menu, core_menu.MORE_ROW_TAG)), "", ""]), "enter")

    def test_media_row_then_back_then_blank_reports_enter(self):
        menu = self.menu()
        self.assertEqual(self.ask(menu, [str(self.number(menu, core_menu.MEDIA_ROW_TAG)), "", ""]), "enter")


def _sample_menu():
    """The mockup's four rows, plus two hidden downloads and the three extra paths."""
    return [
        {"tag": "qwen2.5:14b", "installed": True, "size_gb": 9.0, "speed": "Fast",
         "badges": ("tools",), "note": "already on this machine"},
        {"tag": "qwen2.5-coder:7b", "installed": True, "size_gb": 4.7, "speed": "Fast",
         "badges": ("completion",), "note": "already on this machine"},
        {"tag": "gpt-oss:20b", "installed": False, "size_gb": 14.0, "speed": "Fast",
         "badges": ("tools",), "note": "recommended for this PC"},
        {"tag": "qwen3-coder-next", "installed": False, "size_gb": 52.0, "speed": "Slow",
         "badges": ("tools",), "note": "large"},
        {"tag": "hidden-a:7b", "installed": False, "hidden": True, "size_gb": 1.0, "badges": ()},
        {"tag": "hidden-b:7b", "installed": False, "hidden": True, "size_gb": 1.0, "badges": ()},
        {"tag": core_menu.MORE_ROW_TAG, "more": True, "installed": False},
        {"tag": core_menu.MEDIA_ROW_TAG, "media_row": True, "installed": False},
        {"tag": core_menu.HF_ROW_TAG, "hf": True, "installed": False},
    ]


class PickerScreen(unittest.TestCase):
    """The approved picker. The catalog date is 2026-11-15, not the mockup's 'Nov 15'."""

    def setUp(self):
        import agl.ui.banner as banner
        self.banner = banner
        banner.set_plain(False)
        self.addCleanup(banner.set_plain, False)
        self._saved = os.environ.pop("NO_COLOR", None)
        if self._saved is not None:
            self.addCleanup(os.environ.__setitem__, "NO_COLOR", self._saved)

    def test_sample_rows_match_the_mockup_with_the_real_catalog_date(self):
        from pathlib import Path
        golden = Path(__file__).resolve().parent / "golden" / "menu_picker_sample.txt"
        lines = model_menu.render(_sample_menu(), "qwen2.5:14b", hardware=(16, 128))
        self.assertEqual("\n".join(lines) + "\n", golden.read_text(encoding="utf-8").replace("\r\n", "\n"))
        self.assertIn(core_menu.CATALOG_VERIFIED, "\n".join(lines))
        self.assertNotIn("Nov 15", "\n".join(lines))

    def test_plain_picker_uses_ascii(self):
        from pathlib import Path
        self.banner.set_plain(True)
        golden = Path(__file__).resolve().parent / "golden" / "menu_picker_plain.txt"
        lines = model_menu.render(_sample_menu(), "qwen2.5:14b", hardware=(16, 128))
        self.assertEqual("\n".join(lines) + "\n", golden.read_text(encoding="utf-8").replace("\r\n", "\n"))
        text = "\n".join(lines)
        self.assertNotIn("\u25b8", text)
        self.assertNotIn("\u00b7", text)

    def test_prompt_is_two_spaces_then_a_mark(self):
        prompts = []

        def inp(prompt=""):
            prompts.append(prompt)
            return ""

        model_menu.choose(_sample_menu(), "qwen2.5:14b", input_fn=inp, out=lambda *_: None, hardware=(16, 128))
        self.assertEqual(prompts, ["  > "])

    def test_hardware_halves_drop_out_when_missing_or_zero(self):
        menu = _sample_menu()
        neither = "\n".join(model_menu.render(menu, "qwen2.5:14b", hardware=(0, None)))
        self.assertNotIn("graphics card", neither)
        self.assertNotIn("memory:", neither)
        self.assertNotIn("unknown", neither.lower())
        vram_only = "\n".join(model_menu.render(menu, "qwen2.5:14b", hardware=(16.5, 0)))
        self.assertIn("Your graphics card: 16.5 GB", vram_only)
        self.assertNotIn("memory:", vram_only)
        ram_only = "\n".join(model_menu.render(menu, "qwen2.5:14b", hardware=(None, 128)))
        self.assertIn("memory: 128 GB", ram_only)
        self.assertNotIn("graphics card", ram_only)

    def test_no_line_over_78_unless_its_tag_is_longer_than_the_sample(self):
        sample_longest = len("qwen2.5-coder:7b")
        menus = [_sample_menu(), core_menu.build_menu([], 16, 128), core_menu.build_menu(["qwen2.5:14b"], 0, 8)]
        for menu in menus:
            for line in model_menu.render(menu, "qwen2.5:14b", hardware=(16, 128)):
                if len(line) <= 78:
                    continue
                self.assertTrue(
                    any(len(m.get("tag") or "") > sample_longest and m["tag"] in line for m in menu),
                    line,
                )

    def test_m_i_and_h_open_their_paths_and_are_not_bad_tries(self):
        media = [{"tag": "x/z-image-turbo", "badges": ("image",), "note": "n", "hint": "HINT-MEDIA"}]
        menu = core_menu.build_menu(["qwen2.5:14b"], 16, 128, media=media)
        hidden = [m["tag"] for m in menu if m.get("hidden") and not m.get("media")]
        feed = iter(["m", "1"])
        self.assertEqual(
            model_menu.choose(menu, "qwen2.5:14b", input_fn=lambda _="": next(feed), out=lambda *_: None),
            hidden[0],
        )
        out, res = [], {}
        feed = iter(["i", "1", "", ""])
        got = model_menu.choose(menu, "qwen2.5:14b", input_fn=lambda _="": next(feed), out=out.append, result=res)
        self.assertEqual((got, res["how"]), ("qwen2.5:14b", "enter"))
        self.assertIn("HINT-MEDIA", "\n".join(out))
        feed = iter(["h", "HF.co/User/Repo:Q4_K_M"])
        self.assertEqual(
            model_menu.choose(menu, "qwen2.5:14b", input_fn=lambda _="": next(feed), out=lambda *_: None),
            "hf.co/user/repo:q4_k_m",
        )

    def test_an_old_extra_number_is_not_a_choice(self):
        media = [{"tag": "x/z", "badges": ("image",), "note": "n", "hint": "HINT-MEDIA"}]
        menu = core_menu.build_menu(["qwen2.5:14b"], 16, 128, media=media)
        visible = core_menu._visible(menu)
        hidden = next(m["tag"] for m in menu if m.get("hidden") and not m.get("media"))
        banned = {"more": hidden, "media_row": "HINT-MEDIA", "hf": "hf.co tag"}
        for flag, needle in banned.items():
            number = str(next(i for i, row in enumerate(visible) if row.get(flag)) + 1)
            feed, out, prompts = iter([number, ""]), [], []

            def inp(prompt="", _feed=feed, _prompts=prompts):
                _prompts.append(prompt)
                return next(_feed)

            got = model_menu.choose(menu, "qwen2.5:14b", input_fn=inp, out=out.append)
            text = "\n".join(out)
            self.assertEqual(got, "qwen2.5:14b", flag)
            self.assertIn("Pick 1 to", text, flag)
            self.assertNotIn(needle, text, flag)
            self.assertFalse(any(needle in prompt for prompt in prompts), flag)


if __name__ == "__main__":
    unittest.main()
