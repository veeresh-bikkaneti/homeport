"""Newer-model rows and older-model removal wired into the wizard (issue #331). All fakes: nothing real is touched."""
import types
import unittest
from unittest import mock

from agl.app import newer, pick
from agl.core import menu
from agl.core.newer_models import Model, Suggestion
from agl.ui import model_menu, newer_menu, pick_menu

OLD = Model("qwen2.5:14b", params_b=14, caps=("tools",), size_gb=9.0, blob="a")
COPY = Model("qwen2.5:14b-ctx16k", params_b=14, caps=("tools",), size_gb=9.0, blob="a")
GEMMA = Model("gemma2:27b", params_b=27, caps=(), size_gb=15.0, blob="b")
NEW = Model("qwen3:14b", params_b=14, caps=("tools",), size_gb=9.4, blob="c")
NEWGEMMA = Model("gemma3:27b", params_b=27, caps=(), size_gb=17.0, blob="d")
ALL = [OLD, GEMMA, NEW, NEWGEMMA]


class Fake:
    """newer_io and ports in one: an in-memory Ollama."""

    def __init__(self, models=ALL, loaded=(), failed=(), suggestions=(), env=None, fail_delete=()):
        self.models, self.loaded, self.failed = list(models), None if loaded is None else list(loaded), tuple(failed)
        self.suggestions, self.fail_delete = tuple(suggestions), set(fail_delete)
        self.deleted, self.lookups, self.said = [], 0, []
        self.ports = types.SimpleNamespace(
            newer_io=self, os=types.SimpleNamespace(environ=env or {}),
            http=types.SimpleNamespace(get_json=self.ps), pick_menu=pick_menu)

    def ps(self, url, timeout=3):
        if self.loaded is None:
            raise OSError("no /api/ps")
        return {"models": [{"name": n} for n in self.loaded]}

    def installed(self, base_url):
        return list(self.models)

    def lookup(self, models, vram, ram, *, cache_dir):
        self.lookups += 1
        return types.SimpleNamespace(suggestions=self.suggestions, failed=self.failed)

    def persona_models(self):
        if self.personas is None:
            raise OSError("cannot read personas")
        return list(self.personas)

    personas = ()

    def data_dir(self):
        import pathlib
        return pathlib.Path("unused")

    def delete_model(self, name, base_url):
        if name in self.fail_delete:
            return "boom"
        self.deleted.append(name)
        self.models = [m for m in self.models if m.name != name]
        return None

    def session(self, lists=None):
        return newer.open_session("http://x", 16, 32, lists or [], ports=self.ports, out=self.said.append)

    def remove(self, *answers, protected=(), **kw):
        replies = iter(answers)
        self.prompts = []

        def ask(prompt):
            self.prompts.append(prompt)
            return next(replies)
        return newer_menu.offer_removal(self.session(), list(protected), ask, self.said.append, **kw)

    def text(self):
        return "\n".join(self.said)


class LookupLines(unittest.TestCase):
    def test_lines(self):
        date = menu.CATALOG_VERIFIED
        cases = [((), (), newer.LOOKED_UP), (("ollama", "huggingface"), (), newer.FAILED.format(date)),
                 (("huggingface",), (), newer.HF_FAILED), (("ollama",), (), newer.FAILED.format(date)),
                 (("ollama",), (Suggestion(NEW, (OLD.name,)),), newer.OLLAMA_FAILED)]
        for failed, found, line in cases:
            fake = Fake(failed=failed, suggestions=found)
            fake.session()
            self.assertEqual(fake.said, [line])

    def test_offline_asks_nobody(self):
        fake = Fake(env={"HOMEPORT_OFFLINE": "1"})
        with mock.patch("agl.core.flags.offline", return_value=True):
            fake.session()
        self.assertEqual((fake.lookups, fake.said), (0, [newer.OFFLINE.format(menu.CATALOG_VERIFIED)]))


class Gating(unittest.TestCase):
    """select_and_pull_model opens a session only for a person at the menu."""

    def opened(self, *, interactive=True, requested=None, person=True):
        class Stop(Exception):
            pass
        seen = {}

        def open_session(*a, wanted, **k):
            seen["wanted"] = bool(wanted)
            raise Stop
        ports = mock.MagicMock()
        ports.get_hardware_profile.return_value = {"vram_gb": 16, "ram_gb": 32, "gpu_name": "g"}
        ports.get_free_resources.return_value = {"free_disk_gb": 100}
        ports._free_for_fit.return_value = (16, 32)
        ports.get_installed_ollama_models.return_value = []
        with mock.patch.object(newer, "open_session", open_session), self.assertRaises(Stop):
            pick.select_and_pull_model("http://x", requested, interactive, ports=ports, out=lambda s: None,
                                       ask=None, stage=lambda *a: None, person=person)
        return seen["wanted"]

    def test_gating(self):
        self.assertTrue(self.opened())
        self.assertFalse(self.opened(interactive=False))  # --yes and piped
        self.assertFalse(self.opened(requested="m:1"))    # --model
        self.assertFalse(self.opened(person=False))       # --answers, --script

    def test_openai_and_scripted_runs(self):
        ports = mock.MagicMock()
        with mock.patch.object(pick, "select_and_pull_model", return_value="m") as select, \
                mock.patch.object(newer, "open_session") as open_session:
            pick.pick_model(types.SimpleNamespace(), "a", "h", "openai", True, ports=ports, out=print)
            open_session.assert_not_called()
            select.assert_not_called()
            pick.pick_model(types.SimpleNamespace(answers="f"), "a", "h", "ollama", True, ports=ports, out=print)
            self.assertFalse(select.call_args.kwargs["person"])


class Removal(unittest.TestCase):
    def test_only_yes_removes_one(self):
        for answers in (["1", ""], ["1", "y"], ["1", "YES"], [""], ["y"], ["9"]):
            fake = Fake()
            self.assertEqual(fake.remove(*answers), [])
            self.assertEqual(fake.deleted, [], answers)
        fake = Fake()
        self.assertEqual(len(fake.remove("1", "yes")), 1)
        self.assertIn("  Removed " + fake.deleted[0] + ".", fake.said)

    def test_only_yes_removes_all(self):
        for reply in ("", "y", "a"):
            fake = Fake()
            fake.remove("a", reply)
            self.assertEqual(fake.deleted, [], reply)
        fake = Fake()
        fake.remove("a", "yes")
        self.assertEqual(sorted(fake.deleted), [GEMMA.name, OLD.name])
        self.assertIn("Total: up to 24 GB", fake.prompts[1])

    def test_closed_input_keeps(self):
        def closed(prompt):
            raise EOFError
        fake = Fake()
        self.assertEqual(newer_menu.offer_removal(fake.session(), [], closed, fake.said.append), [])
        self.assertEqual(fake.deleted, [])

    def test_loaded_and_protected_are_never_listed(self):
        fake = Fake(loaded=[GEMMA.name])
        self.assertEqual(fake.remove("a", "yes", protected=[OLD.name]), [])
        self.assertEqual((fake.deleted, fake.said[-1]), ([], newer_menu.NOTHING))

    def test_unknown_loaded_state_removes_nothing(self):
        fake = Fake(loaded=None)
        fake.remove("a", "yes")
        self.assertEqual(fake.deleted, [])
        self.assertIn(newer.NO_LOADED, fake.said)

    def test_loaded_after_the_list_is_kept(self):
        fake = Fake()

        def ask(prompt):
            if "Type yes" in prompt:
                fake.loaded = [OLD.name, GEMMA.name]
                return "yes"
            return "a"
        self.assertEqual(newer_menu.offer_removal(fake.session(), [], ask, fake.said.append), [])
        self.assertEqual(fake.deleted, [])

    def test_one_failure_and_the_rest_continue(self):
        fake = Fake(fail_delete=[GEMMA.name])
        lists = [[OLD.name, GEMMA.name]]
        replies = iter(["a", "yes"])
        newer_menu.offer_removal(fake.session(lists), [], lambda p: next(replies), fake.said.append)
        self.assertEqual(fake.deleted, [OLD.name])
        self.assertIn("  Could not remove gemma2:27b: boom", fake.said)
        self.assertEqual(lists, [[GEMMA.name]])

    def test_a_removal_leaves_the_set_of_installed_names_too(self):
        fake = Fake()
        lists = [[OLD.name, GEMMA.name], {OLD.name, GEMMA.name}]  # the shapes pick.py passes
        replies = iter(["a", "yes"])
        newer_menu.offer_removal(fake.session(lists), [], lambda p: next(replies), fake.said.append)
        self.assertEqual(fake.deleted, [OLD.name, GEMMA.name])
        self.assertEqual(lists, [[], set()])

    def test_space_wording(self):
        fake = Fake([OLD, COPY, NEW])
        fake.remove("a", "", protected=[COPY.name])
        self.assertIn(f"shared with {COPY.name}", fake.text())
        unknown = Fake([Model(OLD.name, params_b=14, caps=("tools",), size_gb=9.0), NEW])
        unknown.remove("a", "")
        self.assertNotIn("Total", unknown.prompts[1])
        self.assertIn("frees up to 9 GB", unknown.text())

    def test_after_a_download(self):
        fake = Fake()
        fake.remove("", only_if_replaced_by="something:1b")
        self.assertEqual((fake.prompts, fake.said[1:]), ([], []))
        replies = iter([""])
        with mock.patch("builtins.input", lambda p: next(replies)):
            newer.after_pull(fake.session(), NEW.name)
        self.assertIn("OLDER MODELS", fake.text())
        self.assertEqual(fake.deleted, [])


class Menu(unittest.TestCase):
    rows = [{"tag": OLD.name, "installed": True, "size_gb": 9.0},
            {"tag": NEW.name, "newer": True, "size_gb": 9.4, "fit": "gpu", "badges": ("tools",),
             "replaces": (OLD.name,)}]

    def test_newer_block_and_footer(self):
        text = "\n".join(model_menu.render(self.rows, OLD.name, remove=True))
        self.assertIn("NEWER THAN YOURS", text)
        self.assertRegex(text, r"2  qwen3:14b +9\.4 GB +fits your card +tools +newer than qwen2\.5:14b")
        self.assertIn("r (remove old models)", text)

    def test_number_picks_a_newer_row_and_r_redraws(self):
        replies, kept, said = iter(["r", "2"]), [], []

        def older(keep):
            kept.extend(keep)
            return [OLD.name]
        rows = [dict(self.rows[0], tag="x:1")] + self.rows
        replies = iter(["r", "2"])
        chosen = model_menu.choose(rows, "x:1", lambda p: next(replies), said.append, older_fn=older)
        self.assertEqual((chosen, kept), (NEW.name, ["x:1"]))

    def test_wizard_adds_rows_and_passes_r(self):
        fake = Fake(suggestions=[Suggestion(NEW, (OLD.name,))], models=[OLD])
        session = fake.session()
        got = {}

        def choose(menu_obj, default, **kw):
            got.update(kw, menu=menu_obj)
            return default
        ports = types.SimpleNamespace(model_wizard=types.SimpleNamespace(choose=choose), environ_get=lambda k: None,
                                      download_size=types.SimpleNamespace(resolve=lambda tag, gb=None: None))
        pick_menu.ask_which_model([OLD.name], [OLD.name], 16, 32, pool=[], ports=ports, newer=session)
        self.assertEqual([r["tag"] for r in got["menu"] if r.get("newer")], [NEW.name])
        self.assertEqual(sum(r.get("tag") == NEW.name for r in got["menu"]), 1)
        self.assertIn("older_fn", got)


class FooterDateTests(unittest.TestCase):
    def test_the_built_in_list_date_is_left_off_under_live_rows(self):
        self.assertIn("List checked", model_menu._footer("m", 2, "ollama", True)[0])
        self.assertNotIn("List checked", model_menu._footer("m", 2, "ollama", True, newer=True)[0])


class ConfiguredModelsStay(unittest.TestCase):
    """A model the user set up to be used is never offered, whichever path asks."""

    def offered(self, env=None, personas=()):
        fake = Fake(env=env)
        fake.personas = personas
        older = fake.session().older([])
        return older if older is None else [o.name for o in older]

    def test_the_env_model_and_persona_models_are_kept(self):
        self.assertIn(OLD.name, self.offered())
        self.assertNotIn(OLD.name, self.offered(env={"LOCAL_LLM_MODEL": OLD.name}))
        self.assertNotIn(OLD.name, self.offered(personas=[OLD.name]))

    def test_unreadable_personas_offer_nothing(self):
        self.assertIsNone(self.offered(personas=None))


if __name__ == "__main__":
    unittest.main()
