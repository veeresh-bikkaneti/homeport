"""The setup demo never writes over a workspace/index.html it did not make."""
import asyncio
import os
import tempfile
import types
import unittest

from agl.app import agent
from agl.core import paths
from agl.platform import task_report


def _read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Demo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.ws = os.path.join(self.root, "workspace")
        os.makedirs(self.ws)
        self.said, self.opened = [], []

    def run_demo(self, page="<button>dark mode toggle</button>", also=None):
        """A fake agent that creates `page` at the path the prompt names."""
        async def chat(prompt):
            name = next(w for w in prompt.split() if w.endswith(".html"))
            _write(os.path.join(self.ws, os.path.basename(name)), page)
            if also:
                _write(os.path.join(self.ws, "index.html"), also)

            async def chunks():
                yield "done"
            return chunks()

        report = types.SimpleNamespace(set_aside=task_report.set_aside, snapshot=task_report.snapshot,
                                       summarize=task_report.summarize, demo_page_ok=lambda path: True)
        ports = types.SimpleNamespace(path_join=os.path.join, task_report=report, open_page=self.opened.append)
        asyncio.run(agent._run_demo(types.SimpleNamespace(chat=chat), self.ws, ports=ports,
                                    out=lambda *a, **k: self.said.append(" ".join(map(str, a))), model="m"))

    def test_an_empty_workspace_gets_index_html(self):
        self.run_demo()
        self.assertIn("toggle", _read(self.ws, "index.html"))
        self.assertEqual(paths.demo_page_unchanged(self.root), "index.html")

    def test_your_page_stays_and_the_demo_takes_a_new_name(self):
        _write(os.path.join(self.ws, "index.html"), "mine")
        self.run_demo()
        self.assertEqual(_read(self.ws, "index.html"), "mine")
        self.assertIn("toggle", _read(self.ws, "index.demo.html"))
        self.assertIn("index.demo.html", " ".join(self.said))
        self.assertEqual(self.opened, [os.path.join(self.ws, "index.demo.html")])
        self.assertEqual(paths.demo_page_unchanged(self.root), "index.demo.html")

    def test_uninstall_removes_only_the_demo_page(self):
        _write(os.path.join(self.ws, "index.html"), "mine")
        self.run_demo()
        self.assertTrue(paths.workspace_has_work(self.root))
        paths._clear_homeport_files(self.root)
        self.assertEqual(sorted(os.listdir(self.ws)), ["index.html"])

    def test_an_edited_demo_page_is_yours_too(self):
        _write(os.path.join(self.ws, "index.html"), "mine")
        _write(os.path.join(self.ws, "index.demo.html"), "also mine")
        self.run_demo()
        self.assertEqual(_read(self.ws, "index.demo.html"), "also mine")
        self.assertIn("toggle", _read(self.ws, "index.demo-2.html"))

    def test_a_demo_that_edits_your_page_is_undone(self):
        _write(os.path.join(self.ws, "index.html"), "mine")
        self.run_demo(also="clobbered")
        self.assertEqual(_read(self.ws, "index.html"), "mine")

    def test_an_older_prev_copy_is_kept(self):
        self.run_demo()
        _write(os.path.join(self.ws, "index.html.prev"), "old copy")
        self.run_demo()
        self.assertEqual(_read(self.ws, "index.html.prev"), "old copy")


if __name__ == "__main__":
    unittest.main()
