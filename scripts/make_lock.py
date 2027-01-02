"""Rebuild requirements.lock: every package requirements.txt resolves to, pinned and hashed.

Usage: python scripts/make_lock.py <empty download folder>    (run on Windows, with pip only)
Covers CPython 3.12 to 3.14 on Windows, Linux and macOS, x86-64 and ARM64.
"""
import hashlib
import json
import subprocess  # noqa: TID251 - a setup script: it only runs pip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHONS = ("3.12", "3.13", "3.14")  # rpds-py ships nothing for 3.11 at the locked version
LINUX = ("manylinux2014_{0}", "manylinux_2_17_{0}", "manylinux_2_27_{0}", "manylinux_2_28_{0}", "manylinux_2_34_{0}")
TARGETS = (["win_amd64"], ["win_arm64"],
           [tag.format("x86_64") for tag in LINUX], [tag.format("aarch64") for tag in LINUX],
           ["macosx_11_0_arm64", "macosx_14_0_arm64"], ["macosx_11_0_x86_64", "macosx_14_0_x86_64", "macosx_10_9_universal2", "macosx_10_12_universal2"])
ONLY_ON = {"pywin32": 'sys_platform == "win32"'}


def pip(*args):
    return subprocess.run([sys.executable, "-m", "pip", *args, "--quiet", "--disable-pip-version-check"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def resolved(folder):
    report = folder / "report.json"
    done = pip("install", "--dry-run", "--ignore-installed", "--report", str(report),
               "-r", str(ROOT / "requirements.txt"))
    if done.returncode:
        raise SystemExit(done.stderr)
    return [item["metadata"] for item in json.loads(report.read_text(encoding="utf-8"))["install"]]


def download(spec, folder, python, platforms):
    flags = [arg for tag in platforms for arg in ("--platform", tag)]
    return pip("download", spec, "--no-deps", "--only-binary=:all:", "--dest", str(folder),
               "--python-version", python, "--implementation", "cp", *flags).returncode == 0


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    lines, missing = [], []
    for meta in sorted(resolved(folder), key=lambda m: m["name"].lower()):
        name, spec = meta["name"], f"{meta['name']}=={meta['version']}"
        own = folder / name
        download(spec, own, "3.14", ["win_amd64"])
        if not all(wheel.name.endswith("none-any.whl") for wheel in own.glob("*.whl")):
            for platforms in TARGETS[:2] if name in ONLY_ON else TARGETS:
                for python in PYTHONS:
                    if not download(spec, own, python, platforms):
                        missing.append(f"{spec} {python} {platforms[0]}")
        hashes = sorted(hashlib.sha256(wheel.read_bytes()).hexdigest() for wheel in own.glob("*.whl"))
        if not hashes:
            raise SystemExit(f"no wheel for {spec}")
        head = f"{spec} ; {ONLY_ON[name]}" if name in ONLY_ON else spec
        lines.append(" \\\n".join([head, *(f"    --hash=sha256:{digest}" for digest in hashes)]))
    note = ("# Made by scripts/make_lock.py from requirements.txt. Edit that file, then rebuild this one.\n"
            "# CPython 3.12 to 3.14 on Windows, Linux (glibc) and macOS.\n")
    (ROOT / "requirements.lock").write_text(note + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} packages; no wheel for: {missing or 'nothing'}")  # noqa: T201


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
