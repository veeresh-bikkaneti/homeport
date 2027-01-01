"""A fake Ollama for the browser checks: two models, every request kept for the checks to read.

Answers the routes Homeport calls: GET /api/tags, /api/ps, /api/version; POST /api/show, /api/chat (streamed
NDJSON and plain), /api/generate (also how Homeport loads and unloads a model), /api/embed and /api/embeddings.
Only one model is "in memory" at a time, like a small graphics card: a chat to a model loads it and evicts the
other. Nothing is written to disk. The bodies stay in memory, so a check can read exactly what left the page.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL_1 = "qwen2.5:7b"
MODEL_2 = "qwen3-coder:30b"
MODELS = {
    MODEL_1: {"family": "qwen2", "parameter_size": "7.6B", "quantization_level": "Q4_K_M", "size": 4_700_000_000},
    MODEL_2: {"family": "qwen3moe", "parameter_size": "30.5B", "quantization_level": "Q4_K_M", "size": 18_600_000_000},
}
CONTEXT_LENGTH = 32768
EVAL_NS_PER_TOKEN = 100_000_000  # 10 tokens a second, so the speed reading is known in advance
EMBED_DIM = 8


def reply_for(model, message_count):
    """The sample answer. Contains "Sample reply" so the page check can read it back."""
    return f"Sample reply from {model}, turn {message_count}."


class FakeOllama:
    """Start with start(); the base URL is in .base_url. Read .requests (every POST and GET, in order)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.requests = []  # dicts: {"method", "path", "body"} where body is the parsed JSON or None
        self.loaded = {MODEL_1}  # the model in memory at start, as the mockup shows
        self.keep_alive = {}
        self._server = None
        self._thread = None
        self.base_url = ""

    # ----- lifecycle -------------------------------------------------------------------------------------------
    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # keep the test output clean
                return

            def _send(self, code, payload):
                data = payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _read_body(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    return json.loads(raw) if raw else None
                except ValueError:
                    return None

            def do_GET(self):
                fake._record("GET", self.path, None)
                if self.path == "/api/tags":
                    return self._send(200, {"models": fake.tags()})
                if self.path == "/api/ps":
                    return self._send(200, {"models": fake.ps()})
                if self.path == "/api/version":
                    return self._send(200, {"version": "0.9.0"})
                if self.path == "/":
                    return self._send(200, "Ollama is running")
                return self._send(404, {"error": "not found"})

            def do_POST(self):
                body = self._read_body()
                fake._record("POST", self.path, body)
                if self.path == "/api/show":
                    model = (body or {}).get("model") or (body or {}).get("name") or ""
                    if model not in MODELS:
                        return self._send(404, {"error": f"model '{model}' not found"})
                    return self._send(200, fake.show(model))
                if self.path == "/api/chat":
                    return fake.chat(self, body or {})
                if self.path == "/api/generate":
                    return self._send(200, fake.generate(body or {}))
                if self.path in ("/api/embed", "/api/embeddings"):
                    return self._send(200, fake.embed(body or {}))
                return self._send(404, {"error": "not found"})

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    # ----- what the checks read ----------------------------------------------------------------------------
    def _record(self, method, path, body):
        with self._lock:
            self.requests.append({"method": method, "path": path, "body": body})

    def chat_requests(self):
        """Every /api/chat body, in the order it arrived."""
        with self._lock:
            return [row["body"] for row in self.requests if row["path"] == "/api/chat" and row["method"] == "POST"]

    def saw(self, text):
        """True when a request that arrived, on any route, carries `text` somewhere in its JSON body."""
        with self._lock:
            return any(text in json.dumps(row["body"], ensure_ascii=False)
                       for row in self.requests if row["body"] is not None)

    def clear(self):
        with self._lock:
            self.requests.clear()

    # ----- the answers -------------------------------------------------------------------------------------
    def tags(self):
        return [{"name": name, "model": name, "modified_at": "2026-12-01T00:00:00Z", "size": info["size"],
                 "digest": f"fake{index}", "details": {"family": info["family"], "format": "gguf",
                                                       "parameter_size": info["parameter_size"],
                                                       "quantization_level": info["quantization_level"]}}
                for index, (name, info) in enumerate(MODELS.items(), start=1)]

    def ps(self):
        rows = []
        for name in sorted(self.loaded):
            info = MODELS[name]
            rows.append({"name": name, "model": name, "size": info["size"], "size_vram": info["size"],
                         "context_length": CONTEXT_LENGTH, "expires_at": "2099-01-01T00:00:00Z",
                         "digest": "fake", "details": {"family": info["family"],
                                                       "parameter_size": info["parameter_size"]}})
        return {"models": rows}

    def show(self, model):
        info = MODELS[model]
        return {"modelfile": "", "parameters": f"num_ctx {CONTEXT_LENGTH}", "template": "",
                "details": {"family": info["family"], "parameter_size": info["parameter_size"],
                            "quantization_level": info["quantization_level"]},
                "model_info": {"general.architecture": info["family"],
                               f"{info['family']}.context_length": CONTEXT_LENGTH},
                "capabilities": ["completion"]}

    def _load(self, model):
        with self._lock:
            self.loaded = {model}

    def chat(self, handler, body):
        model = body.get("model", "")
        if model not in MODELS:
            return handler._send(404, {"error": f"model '{model}' not found, try pulling it first"})
        self._load(model)
        messages = body.get("messages") or []
        if not messages:  # an empty chat is how a load is asked for
            return handler._send(200, {"model": model, "done": True, "done_reason": "load"})
        text = reply_for(model, len(messages))
        words = text.split(" ")
        eval_count = len(words)
        final = {"model": model, "created_at": "2026-12-31T00:00:00Z", "done": True, "done_reason": "stop",
                 "total_duration": eval_count * EVAL_NS_PER_TOKEN, "prompt_eval_count": sum(
                     len(str(row.get("content", ""))) // 4 + 1 for row in messages),
                 "eval_count": eval_count, "eval_duration": eval_count * EVAL_NS_PER_TOKEN,
                 "message": {"role": "assistant", "content": ""}}
        if body.get("stream") is False:
            final["message"] = {"role": "assistant", "content": text}
            return handler._send(200, final)
        handler.send_response(200)
        handler.send_header("Content-Type", "application/x-ndjson")
        handler.send_header("Transfer-Encoding", "chunked")
        handler.end_headers()
        pieces = [{"model": model, "created_at": "2026-12-31T00:00:00Z", "done": False,
                   "message": {"role": "assistant", "content": word + (" " if index < len(words) - 1 else "")}}
                  for index, word in enumerate(words)]
        for piece in pieces + [final]:
            line = (json.dumps(piece) + "\n").encode()
            handler.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
        handler.wfile.write(b"0\r\n\r\n")
        return None

    def generate(self, body):
        model = body.get("model", "")
        if model not in MODELS:
            return {"error": f"model '{model}' not found"}
        if body.get("keep_alive") == 0:  # Ollama's way to unload now
            with self._lock:
                self.loaded.discard(model)
            return {"model": model, "done": True, "done_reason": "unload"}
        self._load(model)
        return {"model": model, "response": "", "done": True, "done_reason": "load"}

    def embed(self, body):
        raw = body.get("input", body.get("prompt", ""))
        texts = raw if isinstance(raw, list) else [raw]
        vectors = [[float((sum(map(ord, str(text))) + index) % 97) / 97 for index in range(EMBED_DIM)]
                   for text in texts]
        if "prompt" in body:
            return {"embedding": vectors[0]}
        return {"embeddings": vectors}
