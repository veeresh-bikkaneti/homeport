"""Newer models to offer, and older ones to remove (issue #331). Prints only through `out`; never prompts.

All network and Ollama work arrives through `ports.newer_io` (installed, lookup, delete_model, data_dir) and
`ports.http` (/api/ps). The asking lives in agl/ui/newer_menu.py.
"""
from dataclasses import dataclass

from agl.core import flags, menu, newer_models

LOOKED_UP = "  Looked up newer models on ollama.com and huggingface.co."
FAILED = "  Could not look up newer models; showing the built-in list, checked {}."
HF_FAILED = "  Hugging Face did not answer; showing ollama.com results only."
OLLAMA_FAILED = "  ollama.com did not answer; showing Hugging Face results only."
OFFLINE = "  Offline: showing the built-in list, checked {}."
NO_LOADED = "  Could not check which models are in use, so nothing is offered for removal."


@dataclass(frozen=True)
class Older:
    name: str
    replacement: str
    shared_with: tuple     # other installed models that use the same weights
    freed_gb: float | None  # None: unknown
    size_gb: float | None


class Session:
    def __init__(self, base_url, vram_gb, ram_gb, lists, *, ports, out):
        self.base_url, self.vram, self.ram = base_url, vram_gb, ram_gb
        self.lists = lists  # the run's installed-name lists: a removed model leaves them too
        self.ports, self.io, self.out = ports, ports.newer_io, out
        self.suggestions = ()
        self.live = True  # False: the built-in list is what the user sees

    def look_up(self):
        if flags.offline(self.ports.os.environ):
            self.live = False
            self.out(OFFLINE.format(menu.CATALOG_VERIFIED))
            return
        try:
            models = self.io.installed(self.base_url)
            if not models:
                return
            found = self.io.lookup(models, self.vram, self.ram, cache_dir=self.io.data_dir() / "cache")
            self.suggestions, failed = found.suggestions, set(found.failed)
        except Exception:
            failed = {"ollama", "huggingface"}
        if len(failed) == 2 or ("ollama" in failed and not self.suggestions):
            self.live = False
            self.out(FAILED.format(menu.CATALOG_VERIFIED))
        elif failed:
            self.out(HF_FAILED if "huggingface" in failed else OLLAMA_FAILED)
        else:
            self.out(LOOKED_UP)

    def rows(self):
        """Menu rows for the suggestions."""
        return [{"tag": s.model.name, "size_gb": s.model.size_gb, "newer": True, "replaces": s.replaces,
                 "badges": s.model.caps or (),
                 "fit": menu.fit_label(s.model.size_gb, self.vram, self.ram, headroom=menu.FIT_HEADROOM)}
                for s in self.suggestions]

    def _loaded(self):
        """Names Ollama has in memory. Raises when it cannot say: not knowing is not the same as none."""
        data = self.ports.http.get_json(f"{self.base_url.rstrip('/')}/api/ps", timeout=3)
        return [row.get("name") or row.get("model") for row in data["models"]]

    def _configured(self):
        """Models set up to be used: .env's and each Home Chat persona's. Raises when personas cannot be read.

        Owned here, not passed in, so no caller of older() or remove() can forget one."""
        return [self.ports.os.environ.get("LOCAL_LLM_MODEL"), *self.io.persona_models()]

    def older(self, protected):
        """The installed models that can go right now, read fresh. None when that cannot be checked."""
        try:
            in_use = [*self._loaded(), *self._configured()]
            models = self.io.installed(self.base_url)
        except Exception:
            self.out(NO_LOADED)
            return None
        keep = [*protected, *in_use]
        out = []
        for r in newer_models.removal_candidates(models, keep, self.vram, self.ram):
            mine = next(m for m in models if m.name == r.name)
            shared = tuple(m.name for m in models if mine.blob and m.blob == mine.blob and m.name != r.name)
            out.append(Older(r.name, r.replacement, shared, newer_models.freed_gb(models, [r.name]), mine.size_gb))
        return out

    def total_gb(self, names):
        try:
            return newer_models.freed_gb(self.io.installed(self.base_url), names)
        except Exception:
            return None

    def remove(self, name, protected):
        """Delete one model the user said yes to, after checking again that it may still go."""
        now = self.older(protected)
        if now is None or name not in [o.name for o in now]:
            self.out(f"  Kept {name}: it is in use, or its replacement could not be confirmed.")
            return False
        error = self.io.delete_model(name, self.base_url)
        if error:
            self.out(f"  Could not remove {name}: {error}")
            return False
        self.out(f"  Removed {name}.")
        for names in self.lists:
            for gone in [n for n in names if menu._norm(n) == menu._norm(name)]:
                names.remove(gone)  # one is a list, one a set: both can do this
        return True


def after_pull(session, pulled):
    """A new model is in: offer to remove what it replaces. Silent when it replaces nothing."""
    if session and pulled:
        session.ports.pick_menu.offer_removal(session, [pulled], out=session.out, only_if_replaced_by=pulled)


def open_session(base_url, vram_gb, ram_gb, lists, *, ports, out, wanted=True):
    """A Session with its lookup done. None when not wanted, or with no way to do one (a test's bare ports)."""
    if not wanted or getattr(ports, "newer_io", None) is None:
        return None
    eff_vram = 0.0 if flags.cpu_only(ports.os.environ) else vram_gb
    session = Session(base_url, eff_vram, ram_gb, lists, ports=ports, out=out)
    session.look_up()
    return session
