"""When is an installed model outdated, and which ones can go? Pure rules, no I/O (issue #331).

"Newer" is read from the NAME only: the same family with a higher version number. Dates tell us nothing
(a re-upload is not a new model). Anything we cannot read is never called old.
"""
import re
from dataclasses import dataclass

from agl.core.menu import FIT_HEADROOM, _norm, fit_label

MAX_SUGGESTIONS = 4
MIN_PARAMS_SHARE = 0.8  # a replacement has at least this share of the old model's parameters

_QUANT = re.compile(r"(?<![a-z0-9])(?:i?q\d(?:_[a-z0-9]+)*|bf16|fp16|f16|f32)(?![a-z0-9])")
_SIZE = re.compile(r"(?:(\d+)x)?[er]?(\d+(?:\.\d+)?)([bm])")
_VERSION = re.compile(r"v?(\d+(?:\.\d+)*)")
_WORD_VERSION = re.compile(r"([a-z]+?)(\d+(?:\.\d+)*)([a-z]*)")
_DATE = re.compile(r"\d{4,}")
_FILLER = {"gguf", "instruct", "it", "chat", "latest"}
# What a tag (after the colon) can say that makes it a different family. Sizes, quants and copy names do not.
_TAG_FAMILY = {"coder", "code", "vision", "vl", "embed", "embedding", "base", "text"}


@dataclass(frozen=True)
class Model:
    """One model, installed or offered. `caps` are capability badges (None: unknown). `blob` is the weight
    file's sha256, so copies that share weights can be told apart from separate downloads."""
    name: str
    params_b: float | None = None
    caps: tuple | None = None
    size_gb: float | None = None
    blob: str | None = None


@dataclass(frozen=True)
class Lineage:
    publisher: str  # "" for the Ollama library, "user" for a user namespace, "hf.co/user" for Hugging Face
    family: str
    version: tuple


@dataclass(frozen=True)
class Suggestion:
    model: Model
    replaces: tuple  # installed names


@dataclass(frozen=True)
class Removal:
    name: str
    replacement: str    # an installed model that stays
    shared_with: tuple  # kept models using the same weights: removing this one frees no space for them


def _split_name(name):
    """(publisher, base name, tag), lowercased."""
    text = (name or "").strip().lower().replace("huggingface.co/", "hf.co/", 1)
    head, _, last = text.rpartition("/")
    base, _, tag = last.partition(":")
    return head, base, tag


def params_from_name(name):
    """Billions of parameters from a size word such as 8b, 135m, 8x7b or e4b; None when the name has none."""
    _, base, tag = _split_name(name)
    for word in re.split(r"[-_]", f"{tag}-{base}"):
        hit = _SIZE.fullmatch(word)
        if hit:
            count = float(hit.group(2)) * int(hit.group(1) or 1)
            return count / 1000 if hit.group(3) == "m" else count
    return None


def lineage(name):
    """The family and version a name states, or None when it states no single version."""
    publisher, base, tag = _split_name(name)
    words, versions = [], []
    for word in re.split(r"[-_]", _QUANT.sub("", base)):
        if not word or word in _FILLER or _SIZE.fullmatch(word) or _DATE.fullmatch(word):
            continue
        bare, glued = _VERSION.fullmatch(word), _WORD_VERSION.fullmatch(word)
        if bare:
            versions.append(bare.group(1))
            if word.startswith("v"):
                words.append("v")
        elif glued:
            words.extend(part for part in (glued.group(1), glued.group(3)) if part)
            versions.append(glued.group(2))
        else:
            words.append(word)
    words.extend(word for word in re.split(r"[-_]", tag) if word in _TAG_FAMILY)
    if len(versions) != 1 or not words:
        return None
    version = [int(part) for part in versions[0].split(".")]
    while len(version) > 1 and version[-1] == 0:
        version.pop()  # 3.0 is 3
    return Lineage(publisher, "-".join(words), tuple(version))


def _newer(new_name, old_name):
    new, old = lineage(new_name), lineage(old_name)
    return bool(new and old and (new.publisher, new.family) == (old.publisher, old.family) and new.version > old.version)


def _keeps_caps(new_caps, old_caps):
    """No capability we KNOW the old model has may be missing. A guess ("tools?") on the old side is not
    knowledge; on the new side it counts, since a Hugging Face listing can only ever guess."""
    known = {cap for cap in old_caps or () if not cap.endswith("?") and cap != "coding"}
    return known <= {cap.rstrip("?") for cap in new_caps or ()}


def _big_enough(params, old_params):
    return params >= MIN_PARAMS_SHARE * old_params - 1e-9  # exactly 80% counts, despite float rounding


def replaces(new, old, vram_gb, ram_gb):
    """True when `new` can take over from `old` on this PC."""
    if not _newer(new.name, old.name) or not new.params_b or not old.params_b:
        return False
    if not _big_enough(new.params_b, old.params_b) or not _keeps_caps(new.caps, old.caps):
        return False
    return bool(new.size_gb) and fit_label(new.size_gb, vram_gb, ram_gb, headroom=FIT_HEADROOM) != "too big"


def shortlist(candidates, installed):
    """The candidates that could replace something once their size is confirmed, best first: each installed
    model's newest, taking turns, so a caller that checks only a few never drops one model's best offer."""
    usable = [c for c in candidates if lineage(c.name) and c.params_b]
    usable.sort(key=lambda c: (c.params_b, c.name))
    usable.sort(key=lambda c: lineage(c.name).version, reverse=True)
    queues = [[c for c in usable if _newer(c.name, old.name) and _big_enough(c.params_b, old.params_b)
               and _keeps_caps(c.caps, old.caps)] for old in installed if old.params_b]
    turns = max((len(q) for q in queues), default=0)
    return list({q[i].name: q[i] for i in range(turns) for q in queues if i < len(q)}.values())


def library_candidates(rows, installed):
    """Tags from parse_library rows that are newer than something installed: for each, the smallest listed
    size that is still big enough, in shortlist order. Sizes in GB and whether the tag exists are for the caller to confirm."""
    out = {}
    for row in rows:
        sizes = sorted((params_from_name(f"x:{size}") or 0, size) for size in row["sizes"])
        for old in installed:
            if not old.params_b or not _newer(row["name"], old.name):
                continue
            hit = next(((p, s) for p, s in sizes if _big_enough(p, old.params_b)), None)
            if hit:
                tag = f"{row['name']}:{hit[1]}"
                out[tag] = Model(tag, params_b=hit[0], caps=tuple(row["badges"]))
    return shortlist(out.values(), installed)


def suggestions(candidates, installed, vram_gb, ram_gb, limit=MAX_SUGGESTIONS):
    """The newest candidates worth offering, each with the installed models it would replace. A model that
    an installed one already replaces needs no suggestion."""
    have = {_norm(m.name) for m in installed}
    outdated = [old for old in installed if not any(replaces(new, old, vram_gb, ram_gb) for new in installed)]
    usable = [c for c in candidates if _norm(c.name) not in have and lineage(c.name)]
    usable.sort(key=lambda c: (c.params_b or 0, c.name))
    usable.sort(key=lambda c: lineage(c.name).version, reverse=True)
    out, covered = [], set()
    for new in usable:
        olds = tuple(old.name for old in outdated if replaces(new, old, vram_gb, ram_gb))
        if set(olds) - covered:
            covered.update(olds)
            out.append(Suggestion(new, olds))
    return out[:limit]


def _aliases(name):
    """A Hugging Face model also answers to its short name, as `ollama.lookup` has it."""
    full = _norm(name).replace("huggingface.co/", "hf.co/", 1)
    return {full, full.rsplit("/", 1)[-1]} if full.startswith("hf.co/") else {full}


def removal_candidates(installed, protected, vram_gb, ram_gb):
    """Installed models that an installed, staying model replaces. `protected` (configured, just picked,
    loaded) is never offered. Newest are judged first, so a replacement is never itself on the list."""
    guarded = set().union(*(_aliases(name) for name in protected if name))
    order = sorted(installed, key=lambda m: getattr(lineage(m.name), "version", ()), reverse=True)
    kept, going = [], []
    for old in order:
        new = None
        if not _aliases(old.name) & guarded:
            new = next((k for k in kept if replaces(k, old, vram_gb, ram_gb)), None)
        if new is None:
            kept.append(old)
        else:
            going.append((old, new))
    return [Removal(old.name, new.name, tuple(k.name for k in kept if old.blob and k.blob == old.blob))
            for old, new in going]


def freed_gb(installed, selected):
    """Disk space that removing the `selected` names frees: shared weights count once, and not at all while
    another model still uses them. None when any blob or a selected size is unknown, since we would be guessing."""
    names = {_norm(name) for name in selected}
    if any(m.blob is None for m in installed):
        return None
    kept = {m.blob for m in installed if _norm(m.name) not in names}
    sizes = {}
    for m in installed:
        if _norm(m.name) in names and m.blob not in kept:
            if m.size_gb is None:
                return None
            sizes[m.blob] = max(m.size_gb, sizes.get(m.blob, 0))
    return sum(sizes.values())
