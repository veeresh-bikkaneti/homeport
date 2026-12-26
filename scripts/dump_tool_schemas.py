"""Dump the tool schemas the google-antigravity SDK sends on each chat request.

A stub OpenAI-compatible server (127.0.0.1, port 0) answers every request with one short reply and keeps the
`tools` array of the first request that carries one. The SDK is driven through the same LocalOpenAIAgentConfig
that Arm A uses, so the schemas recorded here are the ones the real agent sends. Nothing leaves the machine.

Usage: python scripts/dump_tool_schemas.py --out tests/data/tool_schemas_0_1_23.json [--scratch DIR]
"""
import argparse
import asyncio
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SCRATCH = os.path.join(REPO, ".claude-tmp", "schema-dump")
PROMPT = "List the tools you can call. Do not call any of them."


def _chat_reply(body):
    """A list of SSE chunks when the request asks for a stream, one JSON completion otherwise."""
    if not body.get("stream"):
        return {"id": "stub-1", "object": "chat.completion", "created": 0, "model": "stub",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
    first = {"id": "stub-1", "object": "chat.completion.chunk", "created": 0, "model": "stub",
             "choices": [{"index": 0, "delta": {"role": "assistant", "content": "ok"}, "finish_reason": None}]}
    last = {"id": "stub-1", "object": "chat.completion.chunk", "created": 0, "model": "stub",
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
    return [first, last]


def make_handler(captured):
    """Handler class that records every chat request body in `captured` and answers it."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # keep the console quiet
            return

        def _send(self, status, payload, content_type="application/json"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.rstrip("/").endswith("/models"):
                self._send(200, {"object": "list", "data": [{"id": "stub", "object": "model"}]})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                self._send(400, {"error": "bad json"})
                return
            if not isinstance(body, dict) or not self.path.rstrip("/").endswith("/chat/completions"):
                self._send(404, {"error": "not found"})
                return
            captured.append(body)
            reply = _chat_reply(body)
            if isinstance(reply, list):
                lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in reply] + ["data: [DONE]\n\n"]
                self._send(200, "".join(lines).encode("utf-8"), content_type="text/event-stream")
            else:
                self._send(200, reply)

    return Handler


async def _drive_sdk(base_url, scratch):
    """Send one prompt through the SDK with the stub as its server."""
    from google.antigravity import Agent, LocalOpenAIAgentConfig

    workspace = os.path.join(scratch, "ws")
    app_data = os.path.join(scratch, "app-data")
    save_dir = os.path.join(scratch, "save")
    for folder in (workspace, app_data, save_dir):
        os.makedirs(folder, exist_ok=True)
    config = LocalOpenAIAgentConfig(model="stub", base_url=base_url, workspaces=[workspace],
                                    app_data_dir=app_data, save_dir=save_dir)
    async with Agent(config) as agent:
        response = await agent.chat(PROMPT)
        await response.text()  # chat() is lazy: the request goes out only when the stream is read


def capture_tools(scratch):
    """Run the SDK against a fresh stub and return the `tools` array it sent (empty list if none)."""
    captured = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(captured))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base_url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    sys.stdout.write(f"stub URL: {base_url}\n")
    try:
        asyncio.run(_drive_sdk(base_url, scratch))
    finally:
        server.shutdown()
        server.server_close()
    for body in captured:
        if body.get("tools"):
            return body["tools"]
    return []


FILE_PATH_ARGS = frozenset({"TargetFile", "AbsolutePath"})  # any tool taking one of these reads or writes a file


def file_tool_args(tools):
    """{tool name: (required args, optional args)} for every tool whose schema takes a file path.

    Required args keep the order the schema gives; optional args are sorted. Pure: works on a dumped list.
    """
    found = {}
    for tool in tools:
        function = tool.get("function", {})
        params = function.get("parameters", {})
        props = set(params.get("properties", {}))
        if not props & FILE_PATH_ARGS:
            continue
        required = tuple(params.get("required", []))
        optional = tuple(sorted(props - set(required)))
        found[function["name"]] = (required, optional)
    return found


def _parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="where to write the tools array (JSON)")
    parser.add_argument("--scratch", default=DEFAULT_SCRATCH, help="folder for the SDK's own files")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    tools = capture_tools(os.path.abspath(args.scratch))
    if not tools:
        sys.stdout.write("no tools array was sent; nothing written\n")
        return 1
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(tools, handle, indent=2, sort_keys=True)
        handle.write("\n")
    sys.stdout.write(f"wrote {len(tools)} tools to {args.out}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
