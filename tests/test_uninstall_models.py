"""Uninstall takes Homeport's models folder, but never one holding a model it did not add, or one that was there first."""
import os
import shutil
import tempfile
import types
import unittest
from unittest import mock

from agl.app import bootstrap, uninstall_extras
from test_install_anywhere import _FakeState, _fake_ports


class ModelsFolder(unittest.TestCase):
    def run_apply(self, *, ours=True, manifest=False, stray=False):
        with tempfile.TemporaryDirectory() as data:
            models = os.path.join(data, "models")
            os.makedirs(os.path.join(models, "manifests", "registry.ollama.ai", "library"))
            os.makedirs(os.path.join(models, "blobs"))
            if manifest:
                open(os.path.join(models, "manifests", "registry.ollama.ai", "library", "mine"), "w").close()
            if stray:
                open(os.path.join(models, "notes.txt"), "w").close()
            if ours:
                open(os.path.join(data, uninstall_extras.MODELS_MARKER), "w").close()
            plan = uninstall_extras.plan([], home=data + "-home", project_dir=data + "-repo", data_dir=data)
            system = types.SimpleNamespace(remove_path=lambda p: shutil.rmtree(p) or True)
            self.assertEqual(uninstall_extras.apply(plan, system, lambda *a: None), [])
            return os.path.isdir(models)

    def test_our_emptied_folder_goes(self):
        self.assertFalse(self.run_apply())

    def test_a_model_homeport_did_not_add_keeps_it(self):
        self.assertTrue(self.run_apply(manifest=True))

    def test_a_stray_file_keeps_it(self):
        self.assertTrue(self.run_apply(stray=True))

    def test_a_folder_that_existed_before_setup_is_kept(self):
        self.assertTrue(self.run_apply(ours=False))


class TheMarkAndTheBlobs(unittest.TestCase):
    """A kept or vanished models/ takes the mark with it, and blobs on disk count as models."""

    def run_apply(self, *files, models_there=True):
        with tempfile.TemporaryDirectory() as data:
            models = os.path.join(data, "models")
            if models_there:
                os.makedirs(os.path.join(models, "blobs"))
            for name in files:
                open(os.path.join(models, name), "w").close()
            mark = os.path.join(data, uninstall_extras.MODELS_MARKER)
            open(mark, "w").close()
            plan = uninstall_extras.plan([], home=data + "-home", project_dir=data + "-repo", data_dir=data)
            system = types.SimpleNamespace(remove_path=lambda p: shutil.rmtree(p) or True)
            self.assertEqual(uninstall_extras.apply(plan, system, lambda *a: None), [])
            return os.path.isdir(models), os.path.isfile(mark)

    def test_a_kept_folder_loses_the_mark(self):
        self.assertEqual(self.run_apply("notes.txt"), (True, False))

    def test_a_missing_folder_loses_the_mark(self):
        self.assertEqual(self.run_apply(models_there=False), (False, False))

    def test_files_in_blobs_keep_the_folder(self):
        self.assertEqual(self.run_apply(os.path.join("blobs", "sha256-abc")), (True, False))


class NewerOllamaLayout(unittest.TestCase):
    """Ollama 0.40 also makes manifests-v2/ and metadata/, and leaves them behind empty (VM run, #293)."""

    def kept(self, file=None):
        with tempfile.TemporaryDirectory() as data:
            models = os.path.join(data, "models")
            for sub in ("blobs", "manifests", "manifests-v2", "metadata"):
                os.makedirs(os.path.join(models, sub))
            library = os.path.join(models, "manifests-v2", "ollama.com", "library")
            os.makedirs(library)  # empty subfolders are still empty
            if file:
                open(os.path.join(models, *file), "w").close()
            open(os.path.join(data, uninstall_extras.MODELS_MARKER), "w").close()
            system = types.SimpleNamespace(remove_path=lambda p: shutil.rmtree(p) or True)
            self.assertEqual(uninstall_extras._remove_models_folder(models, system, lambda *a: None), [])
            return os.path.isdir(models)

    def test_an_emptied_folder_goes(self):
        self.assertFalse(self.kept())

    def test_a_file_in_manifests_v2_keeps_it(self):
        self.assertTrue(self.kept(("manifests-v2", "ollama.com", "library", "mine")))

    def test_a_file_in_metadata_keeps_it(self):
        self.assertTrue(self.kept(("metadata", "sha256-abc.json")))


class DataFolderGoesFirst(unittest.TestCase):
    """When uninstall owns the data folder it removes it, mark and all, before it looks at models/."""

    def test_uninstall_does_not_crash_when_the_mark_went_with_the_data_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = os.path.join(tmp, "data")
            os.makedirs(os.path.join(data, "models", "blobs"))
            open(os.path.join(data, uninstall_extras.MODELS_MARKER), "w").close()
            plan = {"models": [], "npm": [], "restore": [], "remove": [], "folders": [data], "envs": [],
                    "apps": [], "models_dir": os.path.join(data, "models")}
            system = types.SimpleNamespace(remove_path=lambda p: shutil.rmtree(p) or True)
            self.assertEqual(uninstall_extras.apply(plan, system, lambda *a: None), [])
            self.assertFalse(os.path.exists(data))

    def test_a_junction_counts_as_a_link_and_is_kept(self):
        with tempfile.TemporaryDirectory() as data:
            models = os.path.join(data, "models")
            os.makedirs(models)
            open(os.path.join(data, uninstall_extras.MODELS_MARKER), "w").close()
            removed = []
            system = types.SimpleNamespace(remove_path=lambda p: removed.append(p) or True)
            with mock.patch.object(os.path, "isjunction", create=True, side_effect=lambda f: f == models):
                self.assertEqual(uninstall_extras._remove_models_folder(models, system, lambda *a: None), [])
            self.assertEqual(removed, [])
            self.assertTrue(os.path.isdir(models))


class SetupMarksOnlyItsOwnFolder(unittest.TestCase):
    """The mark that lets uninstall delete models/ goes down only when setup found it absent or empty."""

    def marked(self, *existing):
        with tempfile.TemporaryDirectory() as tmp:
            chosen = os.path.join(tmp, "homeport-data")
            for name in existing:
                os.makedirs(os.path.join(chosen, "models", name))
            with mock.patch.dict(os.environ, {}, clear=True), \
                 mock.patch.object(bootstrap, "default_data_dir", return_value=chosen):
                bootstrap.choose_data_dir(project_dir=tmp, ports=_fake_ports(_FakeState(), env={}),
                                          out=lambda *_: None, input_fn=lambda _p: "")
            return os.path.isfile(os.path.join(chosen, uninstall_extras.MODELS_MARKER))

    def test_no_folder_yet_is_marked(self):
        self.assertTrue(self.marked())

    def test_a_folder_with_something_in_it_is_not(self):
        self.assertFalse(self.marked("manifests"))


if __name__ == "__main__":
    unittest.main()
