#!/usr/bin/env python3
"""
serve.py - tiny web UI + JSON API over the memory fabric. Standard library only.

Port rule: no fixed port. Default is port 0, so the OS hands us a free one and we print it.
Override with --port N or PORT=N. Local default binds 127.0.0.1 only; the Docker image sets HOST=0.0.0.0.
Every request must name a loopback Host (localhost, 127.0.0.1, ::1), so a DNS-rebinding page gets 403.

  GET /             memory search page (not chat)
  GET /healthz      {"status": "ok", ...}
  GET /api/search   ?q=<text>&limit=<1-20>
  GET /diagrams/X   interactive Archify diagrams from docs/diagrams
"""

import argparse
import os
import threading

from agl.ui import crash  # first: it catches errors in the imports below
import memory
from agl.platform import homeport_server, memory_server
from agl.platform.embeddings import EmbeddingProvider
from agl.platform.memory_store import MemoryDatabase
from agl.ui import memory_page

DIAGRAMS = memory.REPO_ROOT / "docs" / "diagrams"
MAX_LIMIT = memory.MAX_LIMIT


def build_server(host, port, db_path=None, ollama_url=memory.OLLAMA_API_BASE):
    """Index memory (cheap when unchanged) and return a ready, not-yet-serving server."""
    db = MemoryDatabase(db_path if db_path is not None else memory.DB_PATH)
    embedder = EmbeddingProvider(ollama_url if ollama_url is not None else memory.OLLAMA_API_BASE)
    memory.MemoryIndexer(db, embedder).index_all()
    server = memory_server.bind(host, port, _site(db, embedder, memory.MemorySearcher(db, embedder)))
    server.RequestHandlerClass = homeport_server.safe_handler(server.RequestHandlerClass, label="serve")
    return server


def _site(db, embedder, searcher):
    """The routes' callables. One lock: EmbeddingProvider.fell_back is shared state that search reads right after embedding."""
    lock = threading.Lock()

    def search(q, limit):
        with lock:
            return searcher.search(q, limit=limit)

    return memory_server.Site(
        health=lambda: _health(db, embedder),
        search=search,
        diagram=lambda name: memory_server.read_diagram(DIAGRAMS, name),
        index=lambda: memory_page.index_page(embedder.mode, memory_server.diagram_names(DIAGRAMS)),
        max_limit=MAX_LIMIT, index_csp=memory_page.CSP,
    )


def _health(db, embedder):
    with db.get_connection() as conn:
        documents, _chunks = db.counts(conn)
    return {"status": "ok", "backend": embedder.mode, "documents": documents}


def _announce(server, host):
    shown = "127.0.0.1" if host in ("0.0.0.0", "") else host
    print(f"Serving on http://{shown}:{server.server_address[1]}", flush=True)
    print("Stop with Ctrl+C (in Docker: docker stop <name>).", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serve the memory fabric on a free local port")
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "0")),
                    help="0 (default) = let the OS pick a free port")
    args = ap.parse_args(argv)
    server = build_server(args.host, args.port)
    _announce(server, args.host)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    crash.guard(main)
