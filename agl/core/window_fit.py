"""Window fit, pure core: the largest context window this GPU can hold on top of the model's weights.

Standard library only. No I/O. The caller passes in free graphics memory, the weight size and the
/api/show model_info dict. KV cache only: the compute graph has no closed form, so it is not counted.
"""

import re

from agl.core import context_guard

GIB = 2 ** 30
RUNTIME_OVERHEAD_GIB = 0.63  # measured runtime + compute-graph overhead above /api/ps size_vram (0.629 GiB on gpt-oss:20b)
MAX_KV_SHOWS = 30  # one /api/show per installed file, no more than this many (each has a 3 s timeout, so a hung server costs at most 90 s)
RUNGS = (8192, 16384, 32768, 65536)  # windows we offer, smallest first
COMMAND_WINDOWS = (16384, 32768, 65536, 131072)  # the deck's `context 16k` to `context 128k`, smallest first
WRITE_CAP = 64000  # Ollama's docs want at least 64000 for coding tools; we never write more
BYTES_PER_VALUE = {"f16": 2.0, "q8_0": 1.0625, "q4_0": 0.5625}  # llama.cpp block sizes per cached value


def _count(value):
    """A positive int, or the sum of a per-layer list of them. None for anything else."""
    if isinstance(value, list):
        parts = [_count(v) for v in value]
        return sum(parts) if parts and None not in parts else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def kv_bytes_per_token(model_info, kv_type=None):
    """Bytes of KV cache one token needs, from GGUF keys in model_info, or None when the shape is missing.
    tokens x layers x kv heads x (key length + value length) x bytes per value."""
    if not isinstance(model_info, dict):
        return None
    arch = model_info.get("general.architecture")
    if not isinstance(arch, str) or not arch:
        return None

    def key(name):
        return model_info.get(f"{arch}.{name}")

    layers, heads = _count(key("block_count")), _count(key("attention.head_count"))
    kv_heads = key("attention.head_count_kv")
    per_layer = _count(kv_heads) if isinstance(kv_heads, list) else None
    kv_heads = None if isinstance(kv_heads, list) else _count(kv_heads)
    width = _count(key("embedding_length"))
    fallback = width // heads if width and heads else None
    k_len = _count(key("attention.key_length")) or fallback
    v_len = _count(key("attention.value_length")) or fallback
    per_value = BYTES_PER_VALUE.get((kv_type or "f16").strip().lower())
    if not (layers and k_len and v_len and per_value) or not (per_layer or kv_heads):
        return None
    heads_total = per_layer if per_layer else layers * kv_heads
    return heads_total * (k_len + v_len) * per_value


def menu_kv_gib(model_info, tokens, source, kv_type=None):
    """GiB of KV cache the model menu counts for a model, or None when its shape is missing.
    `tokens, source` come from context_guard.real_window. When nothing set a window ("default"), Ollama would pick
    4K, which no coding app can use, so we size against our smallest rung (8K) instead of flattering the model."""
    per_token = kv_bytes_per_token(model_info, kv_type)
    if per_token is None:
        return None
    window = RUNGS[0] if source == "default" or not tokens else tokens
    return per_token * window / GIB


def kv_gib_for(tag, shown, env_get):
    """GiB of KV cache the model menu and the deck count for one installed model, from its /api/show dict `shown`
    and `env_get` (a name -> value reader). The window is the model's own num_ctx, else OLLAMA_CONTEXT_LENGTH, else
    our smallest rung. None when the shape is missing. One rule, so the menu and the deck say the same fit word."""
    tokens, source = context_guard.real_window([], tag, env_get("OLLAMA_CONTEXT_LENGTH"), None, shown)
    return menu_kv_gib((shown or {}).get("model_info"), tokens, source, env_get("OLLAMA_KV_CACHE_TYPE"))


TENSOR_BYTES = {"F32": 4.0, "F16": 2.0, "BF16": 2.0, "Q8_0": 1.0625, "Q6_K": 0.8203, "Q5_K": 0.6875,
                "Q4_K": 0.5625, "Q4_0": 0.5625, "Q3_K": 0.4297, "Q2_K": 0.3281}  # bytes per stored value


def off_card_bytes(shown):
    """Bytes of the model file that never go to the card, from /api/show's tensor list: the input embedding, which
    llama.cpp reads from system memory. 0 when the model has no separate output tensor (tied embeddings are needed
    on the card), when the type is unknown, or when there is no tensor list."""
    rows = (shown or {}).get("tensors") or []
    by_name = {t.get("name"): t for t in rows if isinstance(t, dict)}
    embd = by_name.get("token_embd.weight")
    if not embd or "output.weight" not in by_name:
        return 0
    values = 1
    for n in embd.get("shape") or [0]:
        values *= n
    return int(values * TENSOR_BYTES.get(str(embd.get("type")).upper(), 0))


def room_gib(free_gib, weight_bytes, loaded_vram_bytes=0):
    """GiB left for the KV cache.

    When the model is already loaded (`loaded_vram_bytes > 0`), `free_gib` already reflects
    Ollama's `size_vram` plus runtime overhead: if `loaded < weight_bytes`, the model is
    spilling to CPU so 0.0 GiB is available; otherwise add back `(loaded - weight_bytes) / GIB`.
    When unloaded, subtract file size plus `RUNTIME_OVERHEAD_GIB` instead of `× 1.2`.
    """
    if not isinstance(free_gib, (int, float)) or isinstance(free_gib, bool):
        return None
    if not isinstance(weight_bytes, (int, float)) or isinstance(weight_bytes, bool) or weight_bytes <= 0:
        return None
    loaded = loaded_vram_bytes if isinstance(loaded_vram_bytes, (int, float)) and loaded_vram_bytes > 0 else 0
    if loaded:
        if loaded < weight_bytes:
            return 0.0
        return free_gib + (loaded - weight_bytes) / GIB
    return free_gib - weight_bytes / GIB - RUNTIME_OVERHEAD_GIB


def target_window(room, per_token, trained=None):
    """The window to aim for: the largest rung whose cache fits in `room` GiB and is at most `trained`,
    then capped at WRITE_CAP. 0 when not even the smallest rung fits; None when a reading is missing."""
    if room is None or per_token is None:
        return None
    for rung in reversed(RUNGS):
        if trained and rung > trained:
            continue
        if rung * per_token <= room * GIB:
            return min(rung, WRITE_CAP)
    return 0


def largest_window(room, per_token, trained=None, windows=COMMAND_WINDOWS):
    """The largest window in `windows` whose cache fits in `room` GiB and is at most `trained`. 0 when none does;
    None when a reading is missing. Unlike target_window this has no 64K cap: it says what the card CAN hold, so the
    deck may offer the `context 128k` command only when the same sum shows 128K fits."""
    if room is None or per_token is None:
        return None
    fits = [w for w in windows if (not trained or w <= trained) and w * per_token <= room * GIB]
    return max(fits, default=0)


def wants_copy(tokens, target, trained=None):
    """True when a bigger copy would help: a target was read, the model can go higher, and the window
    running now is under the target."""
    if not target or not isinstance(tokens, int):
        return False
    if trained and tokens >= trained:
        return False
    return tokens < target


def copy_name(tag, tokens):
    """The copy's tag: the window in thousands, e.g. qwen2.5:14b-ctx16k. A tag that is already a copy
    keeps one suffix: qwen2.5:14b-ctx8k becomes qwen2.5:14b-ctx16k."""
    return f"{re.sub(r'-ctx[0-9]+k$', '', tag)}-ctx{tokens // 1000}k"


def article(tokens):
    """'an' for numbers said with a vowel first (8,192, 11,000, 18,000), else 'a'."""
    lead = f"{tokens:,}".split(",")[0]
    return "an" if lead.startswith("8") or lead in ("11", "18") else "a"
