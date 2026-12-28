#!/usr/bin/env python3
"""
memory.py - Embedded Hybrid Memory Engine for Homeport. The CLI shell: owns the paths, builds the ports,
runs one command. Logic lives in agl/app/memory.py, agl/core/memory.py, agl/platform/memory_store.py and
agl/ui/memory_commands.py. Standard library only.
"""

import os
import sys
from pathlib import Path

from agl.app import memory as app_memory
from agl.core import memory as core_memory
from agl.platform import config, embeddings, graphify_sync, memory_store, process  # noqa: F401  (tests patch memory.process)
from agl.ui import memory_commands, memory_cli

# Windows console UTF-8 safety
if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass

REPO_ROOT = Path(__file__).resolve().parent
DB_DIR = REPO_ROOT / ".memory"
DB_PATH = DB_DIR / "index.sqlite"
WIKI_DIR = REPO_ROOT / ".wiki"
PROJECT_ROOT = None  # set by --project: index the user's project, not this repo
OLLAMA_API_BASE = os.getenv("OLLAMA_API_BASE", config.OLLAMA_BASE_URL)
MAX_LIMIT = 20  # hard cap on results per search (CLI and /api/search)
MAX_CHUNK_CHARS = core_memory.MAX_CHUNK_CHARS
EmbeddingProvider = embeddings.EmbeddingProvider


class MemoryDatabase(memory_store.MemoryDatabase):
    """The platform store, defaulting to this module's DB_PATH (read at call time)."""

    def __init__(self, db_path=None):
        super().__init__(DB_PATH if db_path is None else db_path)


class MemoryIndexer:
    """The index over this module's paths, read at call time so --project and the tests can rebind them."""

    def __init__(self, db, embedder):
        self.db, self.embedder = db, embedder

    def collect_target_files(self):
        return app_memory.collect_targets(REPO_ROOT, WIKI_DIR, PROJECT_ROOT)

    def chunk_file(self, path):
        return app_memory.chunk_file(path, MAX_CHUNK_CHARS)

    def index_all(self, force=False, keep_vectors=False):
        return app_memory.index_all(
            force, keep_vectors=keep_vectors, store=self.db, embedder=self.embedder,
            targets=self.collect_target_files(), repo_root=PROJECT_ROOT or REPO_ROOT,
            chunk=self.chunk_file, warn=memory_cli.render_index_warn)


class MemorySearcher:
    """Hybrid BM25 + vector search with Reciprocal Rank Fusion, through the app use case."""

    def __init__(self, db, embedder):
        self.db, self.embedder = db, embedder

    def search(self, query, limit=5):
        return app_memory.search(query, limit, store=self.db, embedder=self.embedder)


def use_project(path):
    """Root the index at the user's project: <project>/.agl/memory, kept out of git by its own .gitignore."""
    global PROJECT_ROOT, DB_DIR, DB_PATH, WIKI_DIR
    try:
        root, DB_DIR, WIKI_DIR = app_memory.project_layout(path)
    except ValueError as exc:
        sys.exit(str(exc))
    PROJECT_ROOT, DB_PATH = root, DB_DIR / "index.sqlite"
    app_memory.ensure_index_dir(DB_DIR)
    return root


def search_workspace(workspace_dir, query, limit):
    """Ranked hits from the index inside `workspace_dir`; [] when that folder has none yet."""
    db = app_memory.project_layout(workspace_dir)[1] / "index.sqlite"
    if not db.is_file():
        return []
    return MemorySearcher(MemoryDatabase(db), EmbeddingProvider(OLLAMA_API_BASE)).search(query, limit=limit)


def index_for_probe() -> dict:
    """Index the fabric for the pre-shell check; the body used to live inline in run.py."""
    return MemoryIndexer(MemoryDatabase(DB_PATH), EmbeddingProvider(OLLAMA_API_BASE)).index_all(force=False)


def _ports():
    """The paths as they are now, and the platform adapters, for one command run."""
    return memory_commands.Ports(
        db_path=DB_PATH, wiki_dir=WIKI_DIR, repo_root=PROJECT_ROOT or REPO_ROOT, project_root=PROJECT_ROOT,
        open_store=MemoryDatabase, make_embedder=lambda: EmbeddingProvider(OLLAMA_API_BASE),
        make_indexer=MemoryIndexer, recover=memory_store.recover, db_error=memory_store.DatabaseError,
        graphify=graphify_sync.update, max_limit=MAX_LIMIT, move_error=memory_store.MoveAsideError)


def _positive_limit(value, max_limit=MAX_LIMIT):
    return core_memory._positive_limit(value, max_limit)


def _command(run):
    """A CLI entry point that runs one memory_commands function with the current ports."""
    return lambda args: run(args, _ports())


cmd_index, cmd_search = _command(memory_commands.index), _command(memory_commands.search)
cmd_status, cmd_wiki = _command(memory_commands.status), _command(memory_commands.wiki)
cmd_sync = _command(memory_commands.sync)


def main():
    args = memory_commands.parse_args(None, MAX_LIMIT)
    if args.project:
        use_project(args.project)
    memory_commands.run(args, _ports())


if __name__ == "__main__":
    main()
