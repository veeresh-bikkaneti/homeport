"""Home Chat storage: one folder per persona under a personas dir: JSON files, and the chats in SQLite (chat_db).

Layout: <root>/<persona-id>/{persona.json, chat.db, facts.json}. Every read and write is
scoped to that one folder, so one persona can never read or change another persona's files.
A chat's history and its recall come only from that chat. Facts belong to the persona.
"""
import json
import re
import threading
import time
from pathlib import Path

from agl.core import home_chat as core, memory as core_memory, switched_model
from agl.platform import chat_db, userdata

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
EMBEDS_PER_MESSAGE = 64  # older messages given a vector per question, so one reply is never held up by 600
NEAR_ROWS = 4


def default_dir():
    """The default personas folder, under the same user-data root as the rest of the tool."""
    return userdata.data_dir() / "personas"


def persona_models(root=None):
    """The model each persona is set to use. Raises on a damaged persona file: its model is unknown, not unused.

    PersonaStore.list() skips such a file, which is right for the page and wrong before deleting a model."""
    folder = Path(root) if root else default_dir()
    files = sorted(folder.glob("*/persona.json")) if folder.is_dir() else []
    return [model for file in files if (model := json.loads(file.read_text(encoding="utf-8")).get("model"))]


class PersonaStore:
    """Personas, their chats and their remembered facts, siloed per persona id.

    `answer(model) -> model` (optional) picks the model that answers (D2). The persona file is never changed by it."""

    def __init__(self, root, embedder=None, answer=None):
        self.root = Path(root)
        self._embedder = embedder  # () -> an embedder or None
        self._answer = answer
        self._gen = {}  # persona id -> bumps on hard reset and delete, so a late reply cannot undo them
        self._lock = threading.RLock()  # the page serves several requests at once; one writer at a time

    def _folder(self, persona_id):
        if not isinstance(persona_id, str) or not _ID_RE.fullmatch(persona_id) or core.is_reserved_name(persona_id):
            raise ValueError(f"bad persona id: {persona_id!r}")
        return self.root / persona_id

    @staticmethod
    def _read(path, fallback):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return fallback
        return value if isinstance(value, type(fallback)) else fallback  # a hand-edited file of the wrong shape

    @staticmethod
    def _write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
        for attempt in range(5):  # Windows briefly locks a file a scanner or reader just opened
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))

    # -- personas ---------------------------------------------------------
    def create(self, name, system_prompt="", model=""):
        fields = core.validate_persona(name, system_prompt, model)
        with self._lock:
            existing = self.list()
            if len(existing) >= core.MAX_PERSONAS:
                raise ValueError(f"that is the limit of {core.MAX_PERSONAS} personas; delete one first")
            on_disk = [f.name for f in self.root.iterdir()] if self.root.is_dir() else []
            # Every folder name is taken, even one whose persona.json is corrupt or missing: a same-slug create
            # would otherwise overwrite that folder's history and facts.
            pid = core.persona_id(fields["name"], [p["id"] for p in existing] + on_disk)
            persona = {"id": pid, **fields}
            self._write(self._folder(pid) / "persona.json", persona)
            self._write(self._folder(pid) / "facts.json", [])
            return persona

    def get(self, persona_id):
        path = self._folder(persona_id) / "persona.json"
        if not path.is_file():
            raise core.NoSuchPersona(persona_id)
        return self._read(path, {})

    def answering(self, persona):
        """The persona with the model that answers in its place (D2), and where that model came from.

        The persona file is not changed. The extra "answering" key lives only in this copy."""
        if self._answer is None:
            return persona
        model = str(self._answer(persona.get("model", "")) or "")
        source = core.answer_source(model, switched_model.current(), persona.get("model", ""))
        return {**persona, "model": model, "answering": {"model": model, "source": source}}

    def list(self):
        if not self.root.is_dir():
            return []
        out = []
        for folder in sorted(self.root.iterdir()):
            if folder.is_dir() and (folder / "persona.json").is_file():
                out.append(self._read(folder / "persona.json", {}))
        return [p for p in out if p.get("id")]

    def update(self, persona_id, name=None, system_prompt=None, model=None):
        with self._lock:
            persona = self.get(persona_id)
            fields = core.validate_persona(
                persona["name"] if name is None else name,
                persona.get("system_prompt", "") if system_prompt is None else system_prompt,
                persona.get("model", "") if model is None else model, keeping=persona["name"])
            persona.update(fields)
            self._write(self._folder(persona_id) / "persona.json", persona)
            return persona

    def delete(self, persona_id):
        with self._lock:
            folder = self._folder(persona_id)
            self.get(persona_id)
            chat_db.delete(folder)
            for name in ("persona.json", "facts.json"):
                (folder / name).unlink(missing_ok=True)
            folder.rmdir()
            self._bump(persona_id)

    # -- chats ------------------------------------------------------------
    def list_chats(self, persona_id):
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)
            return chat_db.chats(folder)

    def chat(self, persona_id, chat_id):
        """One chat of this persona. NoSuchChat when it is not there."""
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)
            found = chat_db.chat(folder, chat_id)
            if found is None:
                raise core.NoSuchChat(chat_id)
            return found

    def set_archived(self, persona_id, chat_id, archived):
        """Hide (archived=True) or show again one chat. Nothing is deleted (D8). Returns the chat."""
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)
            if not chat_db.set_archived(folder, chat_id, archived):
                raise core.NoSuchChat(chat_id)
            return chat_db.chat(folder, chat_id)

    def new_chat(self, persona_id, title="New chat"):
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)  # older rows go into their own chat first
            return chat_db.create_chat(folder, title)

    def active_chat(self, persona_id, chat_id=None, make=False):
        """The chat to use: `chat_id` when this persona has it, else the newest made open chat (created when `make`).

        None when there is no such chat. A chat id this persona does not have raises NoSuchChat."""
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)
            if chat_id is not None:
                if chat_db.chat(folder, chat_id) is None:
                    raise core.NoSuchChat(chat_id)
                return chat_id
            found = chat_db.newest_open(folder)
            if found is None and make:
                found = chat_db.create_chat(folder, "New chat")["id"]
            return found

    # -- history and facts --------------------------------------------------
    def history(self, persona_id, chat_id=None):
        return [{"role": row["role"], "content": row["content"]} for row in self._rows(persona_id, chat_id)]

    def _rows(self, persona_id, chat_id=None):
        with self._lock:
            self.get(persona_id)
            folder = self._folder(persona_id)
            chat_db.migrate(folder)
            cid = self.active_chat(persona_id, chat_id)
            return [] if cid is None else chat_db.rows(folder, cid)

    def search(self, persona_id, query, chat_id=None):
        """Ids of this chat's messages that share a word with `query`."""
        with self._lock:
            self.get(persona_id)
            cid = self.active_chat(persona_id, chat_id)
            return [] if cid is None else chat_db.search(self._folder(persona_id), query, cid)

    def recall_rows(self, persona_id, message, floor, chat_id=None):
        """The chat's history, with the rows that bear on `message` marked for recall().

        "near": how close in meaning (at least `floor`). With no embedder, "found": the text search hit it."""
        rows = self._rows(persona_id, chat_id)
        near = self._near(persona_id, rows, message, floor)
        hits = set(self.search(persona_id, message, chat_id)) if near is None else set()
        for row in rows:
            row_id = row.pop("id")
            if near and row_id in near:
                row["near"] = near[row_id]
            if row_id in hits:
                row["found"] = True
        return rows

    def _near(self, persona_id, rows, message, floor):
        """{row id: similarity} for the closest rows of this chat, or None when meaning can't be compared."""
        embedder = self._embedder() if self._embedder and rows else None
        if not embedder:
            return None
        asked = self._vector(embedder, message)
        if asked is None:
            return None
        folder = self._folder(persona_id)
        generation = self.generation(persona_id)
        mine = {row["id"] for row in rows}  # only this chat's messages are compared, never another chat's
        known = {i: vec for i, vec in chat_db.vectors(folder, embedder.mode).items() if i in mine}
        made = {}
        for row in [r for r in reversed(rows) if r["id"] not in known][:EMBEDS_PER_MESSAGE]:
            vector = self._vector(embedder, row["content"])
            if vector is None:
                break
            made[row["id"]] = vector
        with self._lock:  # a Hard reset meanwhile must not get its database back
            if made and self.generation(persona_id) == generation:
                chat_db.add_vectors(folder, embedder.mode, made)
        known.update(made)
        scored = sorted(((core_memory.cosine_similarity(asked, vector), i) for i, vector in known.items()), reverse=True)
        return {i: score for score, i in scored[:NEAR_ROWS] if score >= floor}

    @staticmethod
    def _vector(embedder, text):
        embedder.fell_back = False
        vector = embedder.embed_text(text)
        return None if embedder.fell_back else vector  # a fallback vector compares with nothing stored

    def append_history(self, persona_id, role, content, chat_id=None):
        with self._lock:
            self._append(persona_id, [{"role": role, "content": content}], chat_id)

    def _append(self, persona_id, rows, chat_id=None):
        self.get(persona_id)
        folder = self._folder(persona_id)
        chat_db.migrate(folder)  # older rows go in first
        cid = self.active_chat(persona_id, chat_id, make=True)
        chat_db.append(folder, rows, cid)

    def generation(self, persona_id):
        """A counter that changes when this persona is reset or deleted. Read it before asking the model."""
        with self._lock:
            self.get(persona_id)
            return self._gen.get(persona_id, 0)

    def _bump(self, persona_id):
        self._gen[persona_id] = self._gen.get(persona_id, 0) + 1

    def append_exchange(self, persona_id, user_text, reply, generation=None, chat_id=None):
        """Save one user message and its reply together, under one lock, in one chat. True when saved.

        Nothing is saved when the persona is gone, or when it was reset or deleted since `generation` was
        read: a reply that lands after Hard reset must not bring the chat back.
        """
        with self._lock:
            try:
                self.get(persona_id)
            except core.NoSuchPersona:
                return False
            if generation is not None and self._gen.get(persona_id, 0) != generation:
                return False
            self._append(persona_id, [{"role": "user", "content": user_text}, {"role": "assistant", "content": reply}],
                         chat_id)
            return True

    def facts(self, persona_id):
        self.get(persona_id)
        return self._read(self._folder(persona_id) / "facts.json", [])

    def add_fact(self, persona_id, fact):
        """Save one cleaned fact for this persona. Returns the persona's facts after the save."""
        text = core.check_new_fact(fact)
        with self._lock:
            rows = self.facts(persona_id)
            if len(rows) >= core.MAX_FACTS:
                raise ValueError(f"memory is full ({core.MAX_FACTS} facts); forget one first")
            rows.append(text)
            self._write(self._folder(persona_id) / "facts.json", rows)
            return rows

    def forget_fact(self, persona_id, index, expected=None):
        """Remove the fact at this index (0 is the oldest). Returns the facts left.

        With `expected`, the row must still hold that text, so a stale list (another tab, a quick persona
        switch) refuses instead of removing a different fact.
        """
        with self._lock:
            rows = self.facts(persona_id)
            if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(rows):
                raise ValueError("no such fact")
            if expected is not None and rows[index] != expected:
                raise ValueError("that fact changed; refresh the list and try again")
            del rows[index]
            self._write(self._folder(persona_id) / "facts.json", rows)
            return rows

    def hard_reset(self, persona_id, confirm=False):
        """Delete only this persona's history and facts. Needs an explicit confirmation.

        The persona itself (name, instructions, model) survives, per spec 1.4 F-4.
        """
        if confirm is not True:
            raise ValueError("hard reset needs explicit confirmation (confirm=True)")
        with self._lock:
            self.get(persona_id)
            chat_db.delete(self._folder(persona_id))
            self._write(self._folder(persona_id) / "facts.json", [])
            self._bump(persona_id)
