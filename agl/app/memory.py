"""The memory use cases: hybrid search and the index run, both printing nothing.

Phase 6b moved them here from MemorySearcher.search and MemoryIndexer.index_all; the SQL lives in
agl.platform.memory_store and the ranking math in agl.core.memory, so this file is only orchestration.
"""
import json
from pathlib import Path

from agl.core import memory as core_memory

FUSE_DEPTH = 30  # rows kept from each half before fusing: today's BM25 LIMIT and the vector cut

# Category priorities for ranking boost
CATEGORY_BOOSTS = {
    "wiki": 1.35,      # Canonical domain truth
    "context": 1.25,   # Ongoing project progress & decisions
    "doc": 1.10,       # Static guides & architecture
    "root_doc": 1.10,  # README, ZERO_TO_CODING
    "code": 1.00       # Source code files
}
# Relevance gates (calibrated on this repo's index with the pure-python backend: gibberish tops out
# near 0.31 cosine, real questions sit 0.35-0.7). A vector-only hit must clear VECTOR_SIM_FLOOR; a
# BM25 hit still needs BM25_MIN_SIM so a stray token like "00" in "%00" cannot drag in noise.
# ponytail: one floor for all backends; Ollama vectors run higher, tune per-mode if that matters.
VECTOR_SIM_FLOOR = 0.35
BM25_MIN_SIM = 0.15
ROOT_DOCS = ("README.md", "ZERO_TO_CODING.md", "AGENTS.md")
CODE_FILES = ("run.py", "agent_with_workspace.py", "code_agent.py", "test_local.py")
PROJECT_FILES = ((".agl/checkpoint.md", "context"), ("HANDOFF.md", "context"), ("README.md", "root_doc"),
                 ("AGENTS.md", "root_doc"), ("CLAUDE.md", "root_doc"))


def _bm25_ranked(store, conn, fts_query):
    """The BM25 hits, or [] when the query has no tokens or FTS5 rejects the match expression."""
    if not fts_query:
        return []
    try:
        return store.fts_candidates(conn, fts_query, FUSE_DEPTH)
    except Exception:
        return []


def _query_vector(embedder, query):
    """The query vector and the embed mode to compare it with: None when the vector fell back."""
    embedder.fell_back = False
    vector = embedder.embed_text(query)
    # A fallback query vector is not comparable to stored backend vectors: BM25 only.
    return vector, (None if embedder.fell_back else embedder.mode)


def search(query, limit=5, *, store, embedder, category_boosts=CATEGORY_BOOSTS,
           vector_sim_floor=VECTOR_SIM_FLOOR, bm25_min_sim=BM25_MIN_SIM):
    """The fused top-`limit` chunks for `query`: one connection, two queries, one ranking pass."""
    query = query.strip()
    if not query:
        return []

    fts_query = core_memory._sanitize_fts_query(query)
    with store.get_connection() as conn:
        bm25_rows = _bm25_ranked(store, conn, fts_query)
        query_emb, mode = _query_vector(embedder, query)
        vector_rows = store.vector_chunks(conn, mode)  # only compare vectors from the same backend
    return core_memory.rank_hits(bm25_rows, vector_rows, query_emb,
                                 category_boosts=category_boosts,
                                 vector_sim_floor=vector_sim_floor,
                                 bm25_min_sim=bm25_min_sim,
                                 limit=limit, fuse_depth=FUSE_DEPTH)


def _rel_path(file_path, repo_root):
    """The path stored on the document row: relative and forward-slashed, so it matches on every OS."""
    return str(file_path.relative_to(repo_root)).replace("\\", "/")


def _purge_vanished(store, conn, targets, repo_root):
    """Drop documents whose source file is gone (FTS5 has no FK cascade); returns how many went."""
    live = {_rel_path(p, repo_root) for p, _ in targets}
    purged = 0
    for r in store.document_paths(conn):
        if r["path"] not in live:
            store.prune_document(conn, r["id"])
            purged += 1
    return purged


def _is_current(row, mtime, force, embed_mode, keep_vectors=False):
    """True when the row is here, not forced, unchanged on disk and embedded by this same backend. With
    `keep_vectors` an unchanged file stays as it is, whatever embedded it."""
    return bool(row and not force and abs(row["mtime"] - mtime) < 1e-4
                and (keep_vectors or row["embed_mode"] == embed_mode))


def _warn_backend_change(row, embed_mode, rel_path, warn):
    """Say it out loud when the stored vectors came from a backend other than the one in use now."""
    if row and row["embed_mode"] not in (None, embed_mode):
        warn(f"[!] Embedding backend changed ({row['embed_mode']} -> {embed_mode}); re-embedding {rel_path}")


def _store_chunks(store, conn, doc_id, raw_chunks, embedder):
    """Embed and insert every chunk of one document; returns the set of embedding sizes seen."""
    dims = set()
    embedder.fell_back = False
    for idx, ch in enumerate(raw_chunks):
        emb = embedder.embed_text(ch["content"])
        dims.add(len(emb))
        store.insert_chunk(conn, doc_id, idx, ch["start_line"], ch["end_line"], ch["content"], json.dumps(emb))
    return dims


def _index_document(store, conn, file_path, category, *, embedder, repo_root, chunk, warn, force, keep_vectors):
    """Index one target file: (skipped, chunks stored). Skipped means 'already current', not 'empty'."""
    rel_path = _rel_path(file_path, repo_root)
    mtime = file_path.stat().st_mtime
    row = store.document_row(conn, rel_path)  # Check if already indexed and up to date
    if _is_current(row, mtime, force, embedder.mode, keep_vectors):
        return True, 0
    _warn_backend_change(row, embedder.mode, rel_path, warn)
    if row:  # Delete existing entries for this doc
        store.clear_document(conn, row["id"])
    raw_chunks = chunk(file_path)  # Chunk file
    if not raw_chunks:
        return False, 0
    title = file_path.stem.replace("_", " ").replace("-", " ").title()
    doc_id = store.insert_document(conn, rel_path, title, category, mtime, len(raw_chunks))
    dims = _store_chunks(store, conn, doc_id, raw_chunks, embedder)
    # Mixed sizes or any fallback vector = backend flaked mid-doc: leave NULL so the next run retries.
    if len(dims) == 1 and not embedder.fell_back:
        store.set_embed_mode(conn, doc_id, embedder.mode)
    else:
        warn(f"[!] Inconsistent embedding sizes for {rel_path}; will retry next index")
    return False, len(raw_chunks)


def index_all(force=False, *, store, embedder, targets, repo_root, chunk, warn, keep_vectors=False):
    """Index every target file; returns the run's stats (indexed, skipped, chunks, purged, in that order)."""
    stats = {"indexed": 0, "skipped": 0, "chunks": 0, "purged": 0}
    with store.get_connection() as conn:
        store.begin_immediate(conn)  # one writer at a time
        stats["purged"] += _purge_vanished(store, conn, targets, repo_root)
        for file_path, category in targets:
            skipped, stored = _index_document(store, conn, file_path, category, embedder=embedder,
                                              repo_root=repo_root, chunk=chunk, warn=warn, force=force,
                                              keep_vectors=keep_vectors)
            if skipped:
                stats["skipped"] += 1
            elif stored:
                stats["indexed"] += 1
                stats["chunks"] += stored
        conn.commit()
    return stats


def _glob(folder, pattern, category):
    return [(p, category) for p in sorted(folder.glob(pattern))] if folder.is_dir() else []


def _existing(paths, category):
    return [(p, category) for p in paths if p.exists()]


def project_targets(root):
    """What --project indexes: the shared checkpoint, the hand-off, the project's own guides and docs/*.md."""
    targets = _glob(root / ".agl" / "wiki", "*.md", "wiki")
    targets += [(root / name, cat) for name, cat in PROJECT_FILES if (root / name).is_file()]
    targets += _glob(root / "docs", "*.md", "doc")
    return [(p, cat) for p, cat in targets if p.resolve().is_relative_to(root)]  # a link must not leave it


def collect_targets(repo_root, wiki_dir, project_root=None):
    """What a repo index covers, most important first. Under --project only that project's files."""
    if project_root is not None:
        return project_targets(project_root)
    targets = _glob(wiki_dir, "*.md", "wiki")
    targets += _existing([repo_root / "CONTEXT_MEMORY.md"], "context")
    targets += _glob(repo_root / "docs", "*.md", "doc")
    targets += _existing([repo_root / name for name in ROOT_DOCS], "root_doc")
    return targets + _existing([repo_root / name for name in CODE_FILES], "code")


def project_layout(path):
    """(root, db_dir, wiki_dir) for --project PATH. Raises ValueError with the message to show when unusable."""
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"[!] --project {path} is not a folder.")
    if not (root / ".agl").resolve().is_relative_to(root):
        raise ValueError(f"[!] {root / '.agl'} links outside the project, so the index is not written there.")
    return root, root / ".agl" / "memory", root / ".agl" / "wiki"


def search_workspace(workspace_dir, query, limit, open_searcher):
    """Ranked hits from the index inside `workspace_dir`; [] when that folder has none yet."""
    db = project_layout(workspace_dir)[1] / "index.sqlite"
    if not db.is_file():
        return []
    return open_searcher(db).search(query, limit=limit)


def ensure_index_dir(db_dir):
    """Create the index folder and its .gitignore ('*') so the index stays out of git."""
    db_dir.mkdir(parents=True, exist_ok=True)
    ignore = db_dir / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")


def chunk_file(path, max_chars):
    """The chunks of one file, or [] when it cannot be read."""
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []
    return core_memory.chunk_content(content, path.suffix.lower() == ".md", max_chars)


def _wiki_title(page):
    """The text of the first '# ' heading in a wiki page, or ''."""
    try:
        for line in page.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                return line.replace("# ", "").strip()
    except Exception:
        pass
    return ""


def wiki_entries(wiki_dir):
    """(stem, title) for each wiki page, sorted by file name."""
    return [(p.stem, _wiki_title(p)) for p in sorted(wiki_dir.glob("*.md"))]


def find_wiki_page(wiki_dir, topic):
    """The page for topic: the exact file, else the first stem that contains it. Never outside wiki_dir; None if absent."""
    wiki_root = wiki_dir.resolve()
    exact = (wiki_dir / f"{topic}.md").resolve()
    if exact.is_relative_to(wiki_root) and exact.is_file():
        return exact
    matches = [p for p in wiki_dir.glob("*.md")
               if topic.lower() in p.stem.lower() and p.resolve().is_relative_to(wiki_root)]
    return matches[0] if matches else None


def status(db):
    """(document count, chunk count, per-category counts) for the open index."""
    with db.get_connection() as conn:
        docs, chunks = db.counts(conn)
        return docs, chunks, db.category_counts(conn)
