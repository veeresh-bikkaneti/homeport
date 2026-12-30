"""One persona's chat in SQLite: rows are only ever added or dropped off the old end, never rewritten.

Every call opens and closes its own connection, so Windows can delete the file for a Hard reset.
"""
import contextlib
import hashlib
import json
import sqlite3
import time

from agl.core import chat_memory, home_chat as core

NAME = "chat.db"
OLD_JSON = "history.json"  # the one-file-per-chat store this replaced
KEPT_JSON = "history.json.old"  # an old file with rows that could not be moved is kept, not thrown away
FILES = (NAME, NAME + "-journal", OLD_JSON, KEPT_JSON)
FTS = True  # False makes new databases use LIKE, for an sqlite built without FTS5 (and for its test)


@contextlib.contextmanager
def _open(folder):
    """A connection whose changes commit together, then closes."""
    conn = sqlite3.connect(folder / NAME, timeout=10)
    try:
        with conn:
            conn.execute("CREATE TABLE IF NOT EXISTS messages"
                         "(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS vectors(id INTEGER, mode TEXT, vec TEXT, PRIMARY KEY(id, mode))")
            conn.execute("CREATE TABLE IF NOT EXISTS imported(digest TEXT PRIMARY KEY)")
            if FTS:
                with contextlib.suppress(sqlite3.OperationalError):  # no FTS5 in this build: search uses LIKE
                    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(content)")
            yield conn
    finally:
        conn.close()


def _has_fts(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'words'").fetchone() is not None


def _insert(conn, rows):
    fts = _has_fts(conn)
    for row in rows:
        added = conn.execute("INSERT INTO messages(role, content) VALUES (?, ?)", (row["role"], row["content"]))
        if fts:
            conn.execute("INSERT INTO words(rowid, content) VALUES (?, ?)", (added.lastrowid, row["content"]))
    oldest = conn.execute("SELECT id FROM messages ORDER BY id DESC LIMIT 1 OFFSET ?",
                          (core.STORED_HISTORY,)).fetchone()
    if oldest:  # past the limit: drop from the old end
        conn.execute("DELETE FROM messages WHERE id <= ?", oldest)
        conn.execute("DELETE FROM vectors WHERE id <= ?", oldest)
        if fts:
            conn.execute("DELETE FROM words WHERE rowid <= ?", oldest)


def migrate(folder):
    """Move an old history.json into the database. A file that can't be read is left where it is."""
    old = folder / OLD_JSON
    try:
        raw = old.read_bytes()
        value = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(value, list):
        return
    rows = core.clean_history(value)
    digest = hashlib.sha256(raw).hexdigest()
    with _open(folder) as conn:  # the digest stops a second import if we stop before the file is removed
        if not conn.execute("SELECT 1 FROM imported WHERE digest = ?", (digest,)).fetchone():
            _insert(conn, rows)
            conn.execute("INSERT INTO imported VALUES (?)", (digest,))
    if len(rows) == len(value):
        old.unlink()
    else:
        old.replace(folder / KEPT_JSON)


def append(folder, rows):
    with _open(folder) as conn:
        _insert(conn, rows)


def rows(folder):
    """Every kept message, oldest first, with its id. [] for no database or a damaged one."""
    if not (folder / NAME).is_file():
        return []
    try:
        with _open(folder) as conn:
            found = conn.execute("SELECT id, role, content FROM messages ORDER BY id").fetchall()
    except sqlite3.DatabaseError:
        return []
    return [{"id": i, "role": role, "content": content} for i, role, content in found]


def search(folder, query, limit=8):
    """Ids of the messages sharing a word with `query`, best first."""
    words = sorted(chat_memory.words(query))[:32]
    if not words or not (folder / NAME).is_file():
        return []
    with _open(folder) as conn:
        if _has_fts(conn):
            match = " OR ".join(f'"{word}"*' for word in words)
            found = conn.execute("SELECT rowid FROM words WHERE words MATCH ? ORDER BY rank LIMIT ?", (match, limit))
        else:
            where = " OR ".join(["content LIKE ?"] * len(words))
            found = conn.execute(f"SELECT id FROM messages WHERE {where} ORDER BY id DESC LIMIT ?",  # noqa: S608
                                 [f"%{word}%" for word in words] + [limit])
        return [row[0] for row in found]


def vectors(folder, mode):
    """{message id: vector} made by the embedder `mode`."""
    with _open(folder) as conn:
        found = conn.execute("SELECT id, vec FROM vectors WHERE mode = ?", (mode,)).fetchall()
    return {i: json.loads(vec) for i, vec in found}


def add_vectors(folder, mode, made):
    with _open(folder) as conn:
        conn.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?, ?)",
                         [(i, mode, json.dumps(vec)) for i, vec in made.items()])


def delete(folder):
    """Remove the chat, the database and any old JSON copy."""
    for name in FILES:
        for attempt in range(5):  # Windows briefly locks a file a scanner just opened
            try:
                (folder / name).unlink(missing_ok=True)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
