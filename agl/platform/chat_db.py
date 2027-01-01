"""One persona's chats in SQLite: messages are only ever added or dropped off the old end, never rewritten.

Every call opens and closes its own connection, so Windows can delete the file for a Hard reset.
Each message belongs to one chat (chat_id). An old database with no chat_id is backed up first, then given a
chats table; its messages all go into one chat, "Earlier chat".
"""
import contextlib
import hashlib
import json
import shutil
import sqlite3
import time
from datetime import datetime, timezone

from agl.core import chat_memory, home_chat as core

NAME = "chat.db"
OLD_JSON = "history.json"  # the one-file-per-chat store this replaced
KEPT_JSON = "history.json.old"  # an old file with rows that could not be moved is kept, not thrown away
BACKUP = "backup-before-chats"  # the old database, copied before the chats change
FILES = (NAME, NAME + "-journal", OLD_JSON, KEPT_JSON)
FTS = True  # False makes new databases use LIKE, for an sqlite built without FTS5 (and for its test)
EARLIER = "Earlier chat"
NEW = "New chat"

_CHATS = ("CREATE TABLE IF NOT EXISTS chats"
          "(id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, updated_at TEXT NOT NULL,"
          " archived INTEGER NOT NULL DEFAULT 0)")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _needs_chats(conn):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'messages'").fetchone():
        return False
    return "chat_id" not in [row[1] for row in conn.execute("PRAGMA table_info(messages)")]


def _back_up(folder):
    """Copy the old database once. It gets its real name only when whole."""
    backup = folder / BACKUP / NAME
    if not backup.is_file():
        backup.parent.mkdir(exist_ok=True)
        part = backup.with_name(NAME + ".part")
        shutil.copy2(folder / NAME, part)
        part.replace(backup)


def _upgrade(folder):
    """Give a database from before chats its chats table, after a backup. All of it happens, or none of it."""
    db = folder / NAME
    if not db.is_file():
        return
    with contextlib.closing(sqlite3.connect(db, timeout=10, isolation_level=None)) as conn:
        if not _needs_chats(conn):
            return
        conn.execute("BEGIN IMMEDIATE")  # one upgrader at a time; closing without COMMIT undoes everything
        if _needs_chats(conn):
            _back_up(folder)
            conn.execute(_CHATS)
            conn.execute("ALTER TABLE messages ADD COLUMN chat_id INTEGER")
            made = conn.execute("INSERT INTO chats(title, updated_at, archived) VALUES (?, ?, 0)", (EARLIER, _now()))
            conn.execute("UPDATE messages SET chat_id = ? WHERE chat_id IS NULL", (made.lastrowid,))
        conn.execute("COMMIT")


@contextlib.contextmanager
def _open(folder):
    """A connection whose changes commit together, then closes."""
    _upgrade(folder)
    conn = sqlite3.connect(folder / NAME, timeout=10)
    try:
        with conn:
            conn.execute(_CHATS)
            conn.execute("CREATE TABLE IF NOT EXISTS messages"
                         "(id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL,"
                         " chat_id INTEGER)")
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


def _newest_open(conn):
    found = conn.execute("SELECT id FROM chats WHERE archived = 0 ORDER BY id DESC LIMIT 1").fetchone()
    return found[0] if found else None


def _insert(conn, rows, chat_id):
    fts = _has_fts(conn)
    for row in rows:
        added = conn.execute("INSERT INTO messages(role, content, chat_id) VALUES (?, ?, ?)",
                             (row["role"], row["content"], chat_id))
        if fts:
            conn.execute("INSERT INTO words(rowid, content) VALUES (?, ?)", (added.lastrowid, row["content"]))
    oldest = conn.execute("SELECT id FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT 1 OFFSET ?",
                          (chat_id, core.STORED_HISTORY)).fetchone()
    if oldest:  # past the limit: drop from the old end of this chat only
        conn.execute("DELETE FROM messages WHERE chat_id = ? AND id <= ?", (chat_id, oldest[0]))
        conn.execute("DELETE FROM vectors WHERE id NOT IN (SELECT id FROM messages)")
        if fts:
            conn.execute("DELETE FROM words WHERE rowid NOT IN (SELECT id FROM messages)")


def migrate(folder):
    """Move an old history.json into the database, into the newest open chat. A file that can't be read is left alone."""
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
            chat_id = _newest_open(conn)
            if chat_id is None:
                chat_id = conn.execute("INSERT INTO chats(title, updated_at, archived) VALUES (?, ?, 0)",
                                       (EARLIER, _now())).lastrowid
            _insert(conn, rows, chat_id)
            conn.execute("INSERT INTO imported VALUES (?)", (digest,))
    if len(rows) == len(value):
        old.unlink()
    else:
        old.replace(folder / KEPT_JSON)


def _chat(row):
    return {"id": row[0], "title": row[1], "updated_at": row[2], "archived": bool(row[3])}


def chats(folder):
    """Every chat, newest first. [] for no database."""
    if not (folder / NAME).is_file():
        return []
    with _open(folder) as conn:
        found = conn.execute("SELECT id, title, updated_at, archived FROM chats ORDER BY updated_at DESC, id DESC")
        return [_chat(row) for row in found.fetchall()]


def chat(folder, chat_id):
    return next((row for row in chats(folder) if row["id"] == chat_id), None)


def newest_open(folder):
    """The id of the newest chat that is not archived, or None."""
    if not (folder / NAME).is_file():
        return None
    with _open(folder) as conn:
        return _newest_open(conn)


def create_chat(folder, title):
    stamp = _now()
    with _open(folder) as conn:
        made = conn.execute("INSERT INTO chats(title, updated_at, archived) VALUES (?, ?, 0)", (title, stamp))
    return {"id": made.lastrowid, "title": title, "updated_at": stamp, "archived": False}


def set_archived(folder, chat_id, archived):
    """Hide or show one chat. Nothing is deleted. True when the chat exists."""
    if not (folder / NAME).is_file():
        return False
    with _open(folder) as conn:
        changed = conn.execute("UPDATE chats SET archived = ? WHERE id = ?", (1 if archived else 0, chat_id))
        return changed.rowcount == 1


def _name(conn, chat_id):
    """A chat still called "New chat" takes its name from the first thing the user said in it."""
    said = conn.execute("SELECT content FROM messages WHERE chat_id = ? AND role = 'user' ORDER BY id LIMIT 1",
                        (chat_id,)).fetchone()
    title = core.chat_title(said[0]) if said else ""
    if title:
        conn.execute("UPDATE chats SET title = ? WHERE id = ? AND title = ?", (title, chat_id, NEW))


def append(folder, rows, chat_id):
    with _open(folder) as conn:
        _insert(conn, rows, chat_id)
        conn.execute("UPDATE chats SET updated_at = ? WHERE id = ?", (_now(), chat_id))
        _name(conn, chat_id)


def rows(folder, chat_id=None):
    """Every kept message of one chat (all chats when None), oldest first, with its id. [] for no database or a damaged one."""
    if not (folder / NAME).is_file():
        return []
    try:
        with _open(folder) as conn:
            found = conn.execute("SELECT id, role, content FROM messages WHERE ? IS NULL OR chat_id = ? ORDER BY id",
                                 (chat_id, chat_id)).fetchall()
    except sqlite3.DatabaseError:
        return []
    return [{"id": i, "role": role, "content": content} for i, role, content in found]


def search(folder, query, chat_id, limit=8):
    """Ids of one chat's messages sharing a word with `query`, best first."""
    words = sorted(chat_memory.words(query))[:32]
    if not words or not (folder / NAME).is_file():
        return []
    with _open(folder) as conn:
        if _has_fts(conn):
            match = " OR ".join(f'"{word}"*' for word in words)
            found = conn.execute("SELECT rowid FROM words WHERE words MATCH ? AND rowid IN "
                                 "(SELECT id FROM messages WHERE chat_id = ?) ORDER BY rank LIMIT ?",
                                 (match, chat_id, limit))
        else:
            where = " OR ".join(["content LIKE ?"] * len(words))
            found = conn.execute(f"SELECT id FROM messages WHERE chat_id = ? AND ({where}) ORDER BY id DESC LIMIT ?",  # noqa: S608
                                 [chat_id] + [f"%{word}%" for word in words] + [limit])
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
    """Remove the chats, the database, any old JSON copy and the backup of the old database."""
    shutil.rmtree(folder / BACKUP, ignore_errors=True)
    for name in FILES:
        for attempt in range(5):  # Windows briefly locks a file a scanner just opened
            try:
                (folder / name).unlink(missing_ok=True)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
