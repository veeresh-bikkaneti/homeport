"""--with-memory searches the workspace's own index, not Homeport's (#350)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import code_agent
import memory


class WorkspaceMemory(unittest.TestCase):
    def test_search_opens_the_workspace_index(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder).resolve() / ".agl" / "memory" / "index.sqlite"
            db.parent.mkdir(parents=True)
            db.touch()
            with mock.patch.object(memory, "MemoryDatabase") as database, \
                    mock.patch.object(memory, "EmbeddingProvider"), \
                    mock.patch.object(memory, "MemorySearcher") as searcher:
                searcher.return_value.search.return_value = ["hit"]
                self.assertEqual(code_agent._memory_for(folder)("q", 2), ["hit"])
            database.assert_called_once_with(db)

    def test_a_workspace_with_no_index_finds_nothing(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(memory, "MemoryDatabase") as database:
            self.assertEqual(code_agent._memory_for(folder)("q", 2), [])
            database.assert_not_called()
            self.assertFalse((Path(folder) / ".agl").exists())


if __name__ == "__main__":
    unittest.main()
