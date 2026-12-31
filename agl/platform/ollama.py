"""The Ollama adapter: every network call outside this process that is about Ollama, in one module.

The local server's own API (/api/tags, /api/show, /v1/chat/completions) plus the public library page
(https://ollama.com/library). The service-check here only asks; starting `ollama serve` stays in run.py
(the shell decides what to run), and the pull stays behind subprocess until Phase 4b.
Bodies moved verbatim from run.py, ollama_models.py, ollama_library.py and probe.py; the old names stay
there as shims until Phase 6.
"""
import json
import os
import tempfile

from agl.core import flags, ollama_library
from agl.core.menu import _norm
from agl.platform import config, http

LIBRARY_URL = "https://ollama.com/library"
MAX_BYTES = 3_000_000
MAX_SHOW_CALLS = 30
GB = 1e9  # Ollama and Hugging Face print decimal GB


def check_service(base_url=config.OLLAMA_BASE_URL, *, timeout=3):
    """True only when {base_url}/api/tags answers HTTP 200. Anything else (refused, timeout, non-200)
    is False; starting the server is run.py's job, not this adapter's."""
    try:
        with http.open_url(f"{base_url.rstrip('/')}/api/tags", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def installed_models(base_url=config.OLLAMA_BASE_URL, *, timeout=3, get_json=None):
    """The installed model names from /api/tags (Tier 1 of run.get_installed_ollama_models): every name
    lowercased, plus its short form (after the last slash). An empty set when the server does not answer.
    `get_json` defaults to http.get_json, looked up at call time, so a patched helper still applies."""
    if get_json is None:
        get_json = http.get_json
    models = set()
    tags_url = f"{base_url}/api/tags"
    try:
        data = get_json(tags_url, timeout=timeout)
        for m in data.get("models", []):
            name = m.get("name", "").strip().lower()
            if name:
                models.add(name)
                clean_name = name.split("/")[-1]
                models.add(clean_name)
    except Exception:
        pass
    if not models:
        try:
            import shutil
            from agl.platform import process
            if shutil.which("ollama"):
                output = process.check_output(["ollama", "list"], text=True, stderr=process.DEVNULL)
                for line in output.splitlines()[1:]:
                    parts = line.split()
                    if parts:
                        name = parts[0].strip().lower()
                        models.add(name)
                        clean_name = name.split("/")[-1]
                        models.add(clean_name)
        except Exception:
            pass
    return models


def installed_info(base_url=config.OLLAMA_BASE_URL, *, timeout=3):
    """{normalised tag: {"size_gb", "digest"}} from Ollama's /api/tags (size is in bytes). Each model is listed under
    its full name and its short name (after the last slash), the same two names installed_models returns.
    {} when Ollama does not answer: a size we were not told is left out, never guessed."""
    try:
        data = http.get_json(f"{base_url}/api/tags", timeout=timeout)
    except Exception:
        return {}
    out = {}
    for m in data.get("models", []) if isinstance(data, dict) else []:
        name = (m.get("name") or "").strip().lower() if isinstance(m, dict) else ""
        size = m.get("size") if isinstance(m, dict) else None
        if not name:
            continue
        row = {"size_gb": size / 1e9 if isinstance(size, (int, float)) and size > 0 else None,
               "digest": m.get("digest") if isinstance(m.get("digest"), str) else None}
        out[name] = row
        out.setdefault(name.split("/")[-1], row)
    return out


def get_json(opener, url, timeout, data=None):
    """GET or POST JSON through the platform helper with the JSON content types set (ollama_models._get_json)."""
    if data is None:
        return http.get_json(url, timeout=timeout, headers={"Accept": "application/json"}, opener=opener)
    return http.get_json(url, timeout=timeout, headers={"Content-Type": "application/json", "Accept": "application/json"},
                         data=json.dumps(data).encode("utf-8"), opener=opener)


_get_json = get_json  # the old private name, kept for one release


def _caps(value):
    """Known-type entries only. A non-empty list with nothing usable is unknown (None), not an empty list."""
    if not isinstance(value, list):
        return None
    kept = [c for c in value if isinstance(c, str)]
    return kept if kept or not value else None


def installed_details(base_url=config.OLLAMA_BASE_URL, opener=None, timeout=3):
    """{normalised tag: {"name", "size_gb", "modified_at", "caps"}}. {} when the server does not answer."""
    base = base_url.rstrip("/")
    try:
        tags = get_json(opener, f"{base}/api/tags", timeout)
    except Exception:
        return {}
    rows = tags.get("models") if isinstance(tags, dict) else None
    details, shows = {}, 0
    for row in rows if isinstance(rows, list) else []:
        name = row.get("name") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name:
            continue
        caps = _caps(row.get("capabilities"))
        if caps is None and shows < MAX_SHOW_CALLS:
            shows += 1
            try:
                shown = get_json(opener, f"{base}/api/show", timeout, {"model": name})
                caps = _caps(shown.get("capabilities")) if isinstance(shown, dict) else None
            except Exception:
                caps = None
        size = row.get("size")
        details[_norm(name)] = {
            "name": name,
            "size_gb": size / GB if isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0 else None,
            "modified_at": row.get("modified_at") if isinstance(row.get("modified_at"), str) else None,
            "caps": caps,
        }
    return details


def show(tag, base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=3, verbose=False):
    """The /api/show dict for one model, or None on any error. Same client as installed_details.
    `verbose` adds the tensor list (and the whole vocabulary, so it takes longer)."""
    body = {"model": tag, "verbose": True} if verbose else {"model": tag}
    try:
        shown = get_json(opener, f"{base_url.rstrip('/')}/api/show", 30 if verbose else timeout, body)
    except Exception:
        return None
    return shown if isinstance(shown, dict) else None


def find(tag, base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=30):
    """The /api/show dict, or None when Ollama says there is no such model. Raises when it can't say."""
    try:
        return get_json(opener, f"{base_url.rstrip('/')}/api/show", timeout, {"model": tag})
    except Exception as exc:
        if getattr(exc, "code", None) == 404:
            return None
        raise


def _param_lines(shown):
    params = shown.get("parameters") if isinstance(shown, dict) else None
    if isinstance(params, dict):
        out = []
        for key, value in params.items():
            # One parameter can carry several values (a list, or newline-joined text);
            # a Modelfile wants one PARAMETER <key> <value> line per value.
            values = value if isinstance(value, list) else str(value).splitlines()
            out.extend(f"{key} {str(item).strip()}" for item in values if str(item).strip())
        return out
    if isinstance(params, str):
        return [ln.strip() for ln in params.splitlines() if ln.strip()]
    return []


def build_modelfile(tag, num_ctx=None, *, num_gpu=None, shown=None):
    """The Modelfile for a derived copy of a model you already have (bigger window and/or CPU-only).

    Root cause of the plain-text tool calls seen with -ctx32k copies: a Modelfile with only
    FROM and one PARAMETER line drops the base model's chat template, and that template is
    what teaches tool-capable models to answer with structured tool calls instead of writing
    the call out as JSON text. So when /api/show can tell us the base template and parameters,
    carry them over word for word and replace only the overridden parameter(s).
    """
    lines = [f"FROM {tag}"]
    shown = shown if isinstance(shown, dict) else {}
    template = shown.get("template")
    if isinstance(template, str) and template.strip():
        lines.append('TEMPLATE """' + template.replace('"""', '\\"\\"\\"') + '"""')
    skip = set()
    if num_ctx is not None:
        skip.add("num_ctx")
    if num_gpu is not None:
        skip.add("num_gpu")
    for line in _param_lines(shown):
        if line.split(None, 1)[0].lower() in skip:
            continue  # the new setting replaces the base one, never duplicates it
        lines.append(f"PARAMETER {line}")
    if num_ctx is not None:
        lines.append(f"PARAMETER num_ctx {int(num_ctx)}")
    if num_gpu is not None:
        lines.append(f"PARAMETER num_gpu {int(num_gpu)}")
    return "\n".join(lines) + "\n"


def create_copy(tag, new_tag, num_ctx=None, *, num_gpu=None, run=None, timeout=600, show_fn=None,
                replace=False):
    """`ollama create new_tag -f <Modelfile>` from a model you already have (num_ctx and/or num_gpu).
    The weights are reused; this never pulls. An existing `new_tag` is the user's: it is overwritten only with
    `replace=True`. Returns None on success, else the error text."""
    if run is None:
        from agl.platform import process
        run = process.run
    shown = None
    try:
        shown = (show_fn or show)(tag)
    except Exception:
        shown = None  # no server answer: fall back to the plain Modelfile
    try:
        had_copy = bool((show_fn or find)(new_tag))  # a copy the user already had is theirs, never recorded
    except Exception:
        return f"could not check whether {new_tag} exists"
    if had_copy and not replace:
        return f"{new_tag} already exists"
    fd, path = tempfile.mkstemp(suffix=".Modelfile", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(build_modelfile(tag, num_ctx, num_gpu=num_gpu, shown=shown))
        done = run(["ollama", "create", new_tag, "-f", path], capture_output=True, text=True, timeout=timeout)
    except Exception as exc:
        return str(exc) or type(exc).__name__
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if done.returncode != 0:
        return (done.stderr or done.stdout or "").strip()
    if not had_copy:
        from agl.platform.setup_record import record_setup
        record_setup("model", new_tag)
    return None


def delete_model(tag, base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=30):
    """Remove one model through Ollama's delete API. None on success, else the error text (like create_copy)."""
    if not (tag or "").strip():
        return "no model name given"
    try:
        with http.open_url(f"{base_url.rstrip('/')}/api/delete", timeout=timeout, method="DELETE",
                           headers={"Content-Type": "application/json"},
                           data=json.dumps({"model": tag}).encode("utf-8"), opener=opener):
            return None
    except Exception as exc:
        return str(exc) or type(exc).__name__


def lookup(details, name):
    """The details for a tag: the exact normalised tag first.

    A short name (m:q4) may find an hf.co/ model (hf.co/u/m:q4), because run.py
    lists that short alias. It never finds a model in any other namespace:
    acme/foo:1 does not answer to foo:1.
    """
    if not details or not name:
        return None
    want = _norm(name)
    if want in details:
        return details[want]
    for key, value in details.items():
        if key.startswith("hf.co/") and key.rsplit("/", 1)[-1] == want:
            return value
    return None


def library_page(opener=None, timeout=6):
    """The https://ollama.com/library page HTML, or None when it cannot be read (moved from ollama_library.scan's
    fetch: the same Request headers, the same read(MAX_BYTES), any failure is None)."""
    try:
        with http.open_url(LIBRARY_URL, timeout=timeout, headers={"Accept": "text/html"}, opener=opener) as resp:
            return resp.read(MAX_BYTES).decode("utf-8", errors="replace")
    except Exception:
        return None


def scan(opener=None, timeout=6):
    """Fetch and parse the page. Any failure is []."""
    return ollama_library.parse_library(library_page(opener=opener, timeout=timeout))


def chat_json(url, body, *, opener=None, timeout=60, headers=None):
    """One POST to a chat-completions endpoint, parsed as JSON (probe._chat's body). `opener` is a
    urlopen-style callable; None resolves to the platform default (http._urlopen) at call time."""
    payload = flags.apply_cpu_option(body, os.environ)
    headers = {"Content-Type": "application/json", "Accept": "application/json", **(headers or {})}
    with http.open_url(url, timeout=timeout, method="POST", headers=headers,
                       data=json.dumps(payload).encode("utf-8"), opener=opener) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _generate(base_url, body, *, opener=None, timeout=60):
    """One POST to /api/generate, parsed as JSON. With no prompt it only loads or unloads the model."""
    return chat_json(f"{base_url.rstrip('/')}/api/generate", body, opener=opener, timeout=timeout)


def unload(name, base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=30):
    """Free the model now: an empty generate request with keep_alive 0 [Moderate 2/3, per the v13 page's list]."""
    return _generate(base_url, {"model": name, "keep_alive": 0}, opener=opener, timeout=timeout)


def preload(name, keep, base_url=config.OLLAMA_BASE_URL, *, opener=None, timeout=120):
    """Load the model and set how long it stays: keep -1 holds it, or a time such as "5m"."""
    return _generate(base_url, {"model": name, "keep_alive": keep}, opener=opener, timeout=timeout)


def verifier_model(env, *, base_url=None, get_json=None):
    """The local verifier tag, and a note when we fall back. Never pulls a model."""
    named = (env.get("LOCAL_VERIFIER_MODEL") or "").strip()
    main = env.get("LOCAL_LLM_MODEL") or ""
    if not named:
        return main, ""
    if named.lower() in _installed_names(base_url, get_json):
        return named, ""
    used = main or "LOCAL_LLM_MODEL"
    return main, f"The verifier model {named} is not installed. {used} is used."


def _installed_names(base_url, get_json):
    kwargs = {}
    if base_url is not None:
        kwargs["base_url"] = base_url
    if get_json is not None:
        kwargs["get_json"] = get_json
    return installed_models(**kwargs)
