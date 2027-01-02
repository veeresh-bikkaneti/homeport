#!/usr/bin/env python3
"""Real end-to-end check of both delivery paths. Stdlib only.

  python tests/e2e.py local    # run.py --serve in a fresh clone-like env (own venv), free port
  python tests/e2e.py docker   # build image, run two containers on random host ports

Same HTTP assertions for both, so "works locally" and "works in the image" mean the same thing.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = f"homeport:e2e-{os.getpid()}"  # unique per run, removed in docker()'s finally


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        body = e.read(); e.close()
        return e.code, body


def check(base):
    code, body = get(base + "/healthz")
    assert code == 200 and json.loads(body)["status"] == "ok", (code, body)
    docs = json.loads(body)["documents"]
    assert docs > 5, f"index looks empty: {docs} docs"
    code, body = get(base + "/api/search?q=hardware+offloading+16GB+VRAM&limit=3")
    res = json.loads(body)["results"]
    assert code == 200 and res, "search returned nothing"
    assert any("hardware" in r["path"].lower() or "hardware" in r["content"].lower() for r in res), res[:1]
    assert get(base + "/api/search?q=")[0] == 400
    assert get(base + "/diagrams/system-topology.html")[0] == 200
    code, body = get(base + "/diagrams/..%2f..%2fREADME.md")
    assert code in (400, 404) and b"Antigravity Agent" not in body
    assert get(base + "/")[0] == 200
    print(f"   [ok] healthz ({docs} docs), search, diagram, bad-input and traversal checks pass")


def wait_url(proc, pattern, timeout):
    end = time.time() + timeout
    while time.time() < end:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise RuntimeError("server exited early")
            continue
        echo("   | " + line.rstrip())
        m = re.search(pattern, line)
        if m:
            return m.group(1)
    raise TimeoutError("server never announced its URL")


def stop(p):
    """Stop a server we started, children included.

    Windows terminate() kills only the top process, which orphans the venv python that run.py
    spawns (and keeps its port and temp dir alive). taskkill /T kills the whole tree.
    """
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        p.terminate()
    try:
        p.wait(10)
    except Exception:
        p.kill()


def echo(text):
    """print that never crashes on a console codec (cp1252) that cannot show a character: it prints '?' instead."""
    enc = sys.stdout.encoding or "utf-8"
    print(text.encode(enc, "replace").decode(enc, "replace"))


def copy_repo(dest):
    # Copy the working tree (no venv/db) so first-run bootstrap is exercised for real.
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(
        "venv", ".venv", ".git", ".memory", ".agents", ".claude*", "node_modules", "__pycache__", ".ai-context"))
    # Drop per-run folders that ignore_patterns above does not name (worktree trees can nest the whole repo).
    for name in (".first-run-verify", ".worktrees", ".claude-tmp"):
        path = dest / name
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists():
            path.unlink(missing_ok=True)


def home_chat(repo, work):
    """Home Chat as a new user meets it: homeport.py, a .env beside it, and a stand-in model on a free port."""
    class Model(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send({"models": [{"name": "fake:1b", "model": "fake:1b"}]})

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            reply = {"choices": [{"message": {"role": "assistant", "content": "FAKE-REPLY"}}]}
            self._send(reply if self.path.endswith("/chat/completions") else {})

    model = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    threading.Thread(target=model.serve_forever, daemon=True).start()
    (repo / ".env").write_text("LOCAL_LLM_MODEL=fake:1b\n", encoding="utf-8")

    def session(name, steps, **extra):
        env = {k: v for k, v in os.environ.items() if k not in ("AGL_HOME_CHAT", "LOCAL_LLM_MODEL")}
        env.update(OLLAMA_API_BASE=f"http://127.0.0.1:{model.server_port}", HOMEPORT_HOME=str(work / name),
                   PYTHONUTF8="1", PYTHONUNBUFFERED="1", **extra)
        p = subprocess.Popen([sys.executable, "homeport.py"], cwd=repo, env=env, text=True, encoding="utf-8",
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            base = wait_url(p, r"(http://127\.0\.0\.1:\d+)", 120)
            token = json.loads((work / name / "homeport-state.json").read_text(encoding="utf-8"))["token"]

            def api(method, path, body=None):
                req = urllib.request.Request(
                    base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                    headers={"Content-Type": "application/json", "Origin": base, "X-Homeport-Token": token})
                try:
                    with urllib.request.urlopen(req, timeout=30) as r:
                        return r.status, r.read().decode()
                except urllib.error.HTTPError as e:
                    return e.code, e.read().decode()

            steps(api)
        finally:
            stop(p)

    def expect(got, status, text=""):
        assert got[0] == status and text in got[1], got
        return got[1]

    def on(api):
        made = expect(api("POST", "/api/chat/personas", {"name": "Harbor", "system_prompt": "", "model": ""}), 201)
        pid = json.loads(made)["persona"]["id"]
        expect(api("POST", "/api/chat", {"persona_id": pid, "message": "hello"}), 200, "FAKE-REPLY")
        one = f"/api/chat/personas/{pid}"
        expect(api("POST", one, {"action": "remember", "fact": "likes tea"}), 200, "likes tea")
        gone = expect(api("POST", one, {"action": "forget", "index": 0, "fact": "likes tea"}), 200)
        assert "likes tea" not in gone, gone
        expect(api("POST", "/api/chat/reset", {"persona_id": pid, "confirm": True}), 200)

    def off(api):
        expect(api("GET", "/api/chat/personas"), 404)

    def unwritable(api):
        expect(api("POST", "/api/chat/personas", {"name": "Harbor"}), 500, "chat storage failed")

    try:
        session("hc-on", on)
        session("hc-off", off, AGL_HOME_CHAT="0")
        (work / "hc-bad").mkdir()
        (work / "hc-bad" / "personas").write_text("a file where the folder should be", encoding="utf-8")
        session("hc-bad", unwritable)
    finally:
        model.shutdown()
    print("[local] Home Chat: on by default, .env model used, off with 0, storage failure is a 500")


def homechat():
    work = Path(tempfile.mkdtemp(prefix="ag-e2e-"))
    try:
        copy_repo(work / "repo")
        home_chat(work / "repo", work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def local():
    work = Path(tempfile.mkdtemp(prefix="ag-e2e-"))
    dest = work / "repo"
    copy_repo(dest)
    print(f"[local] bootstrapping fresh copy at {dest}")
    procs, bases = [], []
    try:
        for i in range(2):  # two at once must land on two different free ports
            p = subprocess.Popen([sys.executable, "run.py", "--serve"], cwd=dest, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            procs.append(p)
            bases.append(wait_url(p, r"(http://127\.0\.0\.1:\d+)", 600 if i == 0 else 120))
        assert bases[0] != bases[1], bases
        for b in bases:
            print(f"[local] checking {b}"); check(b)
    finally:
        for p in procs:
            stop(p)
        for attempt in range(5):  # Windows may need a moment to release files
            try:
                shutil.rmtree(work)
                break
            except OSError:
                if attempt == 4:
                    raise
                time.sleep(1)


def docker():
    run = lambda *a, **k: subprocess.run(a, check=True, capture_output=True, text=True, **k).stdout.strip()
    print("[docker] building image")
    subprocess.run(["docker", "build", "-q", "-t", IMAGE, str(ROOT)], check=True)
    ids = []
    try:
        for _ in range(2):  # random host ports, loopback only
            ids.append(run("docker", "run", "-d", "--rm", "-p", "127.0.0.1::8000", IMAGE))
        ports = [re.search(r":(\d+)\s*$", run("docker", "port", c, "8000").splitlines()[0]).group(1) for c in ids]
        assert ports[0] != ports[1], ports
        def wait_healthy(c, base):
            print(f"[docker] waiting for {base}")
            for _ in range(60):
                try:
                    status = run("docker", "inspect", "-f", "{{.State.Health.Status}}", c)
                except subprocess.CalledProcessError:
                    raise RuntimeError("container exited before it became healthy (--rm already removed it)")
                if status == "healthy":
                    return
                time.sleep(2)
            raise TimeoutError("container never became healthy: " + subprocess.run(
                ["docker", "logs", c], capture_output=True, text=True).stdout[-800:])

        for c, port in zip(ids, ports):
            base = f"http://127.0.0.1:{port}"
            wait_healthy(c, base)
            check(base)
        # Permission variants: an arbitrary user id (as some platforms force) and a read-only root filesystem.
        for label, extra in (("arbitrary user id", ["--user", "12345:12345"]),
                             ("read-only filesystem", ["--read-only", "--tmpfs", "/app/.memory"])):
            c = run("docker", "run", "-d", "--rm", "-p", "127.0.0.1::8000", *extra, IMAGE)
            ids.append(c)
            base = "http://127.0.0.1:" + re.search(r":(\d+)\s*$", run("docker", "port", c, "8000").splitlines()[0]).group(1)
            wait_healthy(c, base)
            check(base)
            print(f"   [ok] runs with {label}")
        user = run("docker", "exec", ids[0], "id", "-un")
        assert user == "app", f"container runs as {user}, expected non-root"
        print("   [ok] runs as non-root user 'app'; HEALTHCHECK reports healthy")
    finally:
        for c in ids:
            subprocess.run(["docker", "stop", "-t", "2", c], capture_output=True)  # --rm deletes the container
        subprocess.run(["docker", "rmi", "-f", IMAGE], capture_output=True)  # leave no image behind


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    {"local": lambda: (local(), homechat()), "docker": docker, "homechat": homechat}.get(mode, lambda: sys.exit(__doc__))()
    print(f"E2E {mode}: PASS")
