"""Ask the Ollama library and Hugging Face what is newer than the installed models, within a few seconds (#331).

Also reads the installed models with the facts the rule needs. The deciding is in agl/core/newer_models.py.
Requests run on daemon threads: a slow host is left behind at the deadline and never holds up the exit.
"""
import os
import queue
import re
import threading
import time
from dataclasses import dataclass, replace

from agl.core import capabilities, flags, newer_models
from agl.core.menu import parse_hf_tag
from agl.core.newer_models import Model
from agl.core.quant_pick import pick_quant
from agl.platform import config, hub, ollama, registry

DEADLINE = 5.0
MAX_CONFIRMS = 8    # per listing
MAX_SEARCHES = 4    # Hugging Face: one search per publisher and family you have
SEARCH_ROWS = 50    # the reply is refused past 3 MB, so not much more than this
_WEIGHTS = re.compile(r"^FROM\s+.*?sha256[-:]([0-9a-f]{64})", re.MULTILINE)


@dataclass(frozen=True)
class Lookup:
    suggestions: tuple  # newer_models.Suggestion, at most 4
    failed: tuple       # "ollama" and/or "huggingface": could not be checked, so "nothing newer" is not known


def _params(shown, name):
    info = shown.get("model_info") if isinstance(shown.get("model_info"), dict) else {}
    count = info.get("general.parameter_count")
    if isinstance(count, int) and count > 0:
        return count / 1e9
    details = shown.get("details") if isinstance(shown.get("details"), dict) else {}
    return (newer_models.params_from_name(f"x:{details.get('parameter_size') or ''}")
            or newer_models.params_from_name(name))


def installed(base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=3, deadline=DEADLINE, clock=time.monotonic):
    """[Model] for what Ollama has. The weight id is the sha256 on the Modelfile's first FROM line: the digest
    in /api/tags differs between a model and its copies, so it cannot show that they share weights.

    Past `deadline` the remaining models are listed without that detail, so a slow Ollama cannot stall the menu."""
    out, end = [], clock() + deadline
    for row in ollama.installed_details(base_url, opener=opener, timeout=timeout).values():
        shown = ollama.show(row["name"], base_url, opener=opener, timeout=timeout) or {} if clock() < end else {}
        blob = _WEIGHTS.search(str(shown.get("modelfile") or ""))
        out.append(Model(row["name"], params_b=_params(shown, row["name"]),
                         caps=capabilities.ollama_badges(row["caps"]), size_gb=row["size_gb"],
                         blob=blob.group(1) if blob else None))
    return out


def _library_list(fetch, models):
    rows = fetch()
    if not rows:
        raise OSError("the library page could not be read")
    return newer_models.library_candidates(rows, models)


def _hf_queries(models):
    """"user/family word" for each Hugging Face model: a publisher's most downloaded repos rarely include
    the newer version of the one you have."""
    lines = (newer_models.lineage(m.name) for m in models)
    return sorted({f"{ln.publisher[len('hf.co/'):]}/{ln.family.split('-')[0]}"
                   for ln in lines if ln and ln.publisher.startswith("hf.co/")})


def _hf_list(search, query, models):
    rows, source = search(query)
    if source == "offline":
        raise OSError("Hugging Face could not be reached")
    names = [(f"hf.co/{row['repo']}", tuple(row["badges"])) for row in rows]
    found = [Model(name, params_b=newer_models.params_from_name(name), caps=badges) for name, badges in names]
    return newer_models.shortlist(found, models)


def _confirm_library(size_of, model):
    """The registry gives a size only for a tag it really has."""
    size = size_of(model.name)
    return replace(model, size_gb=size / 1e9) if size else None


def _confirm_hf(files, vram_gb, ram_gb, model):
    """The repo's file list shows the quant exists; its tag and size are the ones that would be pulled. No file
    list is "could not tell"; a list with nothing that fits keeps the size unknown, so it is never offered."""
    user, repo, _ = parse_hf_tag(model.name)
    listed = files(user, repo)
    if not listed:
        return None
    pick = pick_quant(listed, vram_gb, ram_gb)
    return replace(model, name=f"{model.name}:{pick['quant']}", size_gb=pick["size_gb"]) if pick else model


def _start(results, key, work):
    def body():
        try:
            results.put((key, work()))
        except Exception:
            results.put((key, None))
    threading.Thread(target=body, daemon=True).start()


def _gather(sources, deadline):
    """Run [(source, list_fn, confirm_fn)] side by side under one deadline. ([Model], {failed sources})."""
    end = time.monotonic() + deadline
    results, confirmed, failed = queue.Queue(), [], set()
    waiting, wanted, got = {}, set(), set()
    for job, (name, lister, _) in enumerate(sources):
        key = (job, None)
        waiting[key] = name
        _start(results, key, lister)
    while waiting:
        try:
            key, value = results.get(timeout=max(end - time.monotonic(), 0))
        except queue.Empty:
            break
        name = waiting.pop(key)
        if key[1] is not None:
            if value:
                got.add(name)
                confirmed.append(value)
        elif value is None:
            failed.add(name)
        else:
            for i, model in enumerate(value[:MAX_CONFIRMS]):
                wanted.add(name)
                waiting[(key[0], i)] = name
                _start(results, (key[0], i), lambda model=model, confirm=sources[key[0]][2]: confirm(model))
    failed.update(name for key, name in waiting.items() if key[1] is None)  # never listed
    failed.update(wanted - got)  # there was something to offer, and none of it could be confirmed
    return confirmed, failed


def lookup(models, vram_gb, ram_gb, *, cache_dir, deadline=DEADLINE, env=None, library=None, hf_search=None,
           hf_files=None, size_of=None):
    """Lookup(suggestions, failed) for the installed `models`. Never raises; offline asks nobody."""
    if flags.offline(os.environ if env is None else env):
        return Lookup((), ("ollama", "huggingface"))
    library = library or (lambda: ollama.scan(timeout=deadline))
    hf_search = hf_search or (lambda query: hub.search_models(cache_dir, query=query, limit=SEARCH_ROWS))
    hf_files = hf_files or hub.hf_tree_files
    size_of = size_of or registry.ollama_registry_size
    try:
        queries = _hf_queries(models)
        sources = [("ollama", lambda: _library_list(library, models), lambda m: _confirm_library(size_of, m))]
        sources += [("huggingface", lambda query=query: _hf_list(hf_search, query, models),
                     lambda m: _confirm_hf(hf_files, vram_gb, ram_gb, m)) for query in queries[:MAX_SEARCHES]]
        confirmed, failed = _gather(sources, deadline)
        if len(queries) > MAX_SEARCHES:
            failed.add("huggingface")  # some were not asked, so "nothing newer" is not known
        offers = newer_models.suggestions(confirmed, models, vram_gb, ram_gb)
    except Exception:
        return Lookup((), ("ollama", "huggingface"))
    return Lookup(tuple(offers), tuple(n for n in ("ollama", "huggingface") if n in failed))
