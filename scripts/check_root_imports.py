"""Root-import guard: agl/ must not import the root modules and must not look modules up by name.

Usage: python scripts/check_root_imports.py
It also keeps the root shells thin: each file in SHELL_CAPS stays at or under its line cap.
Exit 0: clean. Exit 1: one line per violation, as path:line: message.

Rules (Layer contract in docs/ARCHITECTURE.md):
- No file under agl/ imports a root .py module (run.py, ledger.py, memory.py, ...). The shell
  passes those in; the packages never reach for them.
- No file under agl/ looks a module up by name: sys.modules[...] or sys.modules.get(...),
  importlib.import_module(...) or __import__(...) on a string literal (also "a" + "b").
  Only the optional google.antigravity SDK names are allowed. A name built at run time from a
  variable is not checked; the source cannot show it.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_PREFIXES = ("google.antigravity",)
# the root shells and the most lines each may have
SHELL_CAPS = {"run.py": 199, "homeport.py": 120, "memory.py": 120, "agent_setup.py": 120,
              "code_agent.py": 120, "serve.py": 120, "probe.py": 120,
              "handoff.py": 120, "relay.py": 120}
ALLOWED_ROOT_SHELLS = frozenset(SHELL_CAPS) | {"agent_with_workspace.py", "test_local.py", "app_roots.py"}


def const_str(node):
    """The string a literal expression spells out, or None ("a" and "a" + "b" both count)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = const_str(node.left), const_str(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def is_sys_modules(node):
    """sys.modules, or self.sys.modules (ports read the module through an attribute)."""
    if not (isinstance(node, ast.Attribute) and node.attr == "modules"):
        return False
    base = node.value
    return (isinstance(base, ast.Name) and base.id == "sys") or (
        isinstance(base, ast.Attribute) and base.attr == "sys")


def lookup_name(node):
    """The literal module name a lookup call or subscript asks for, or None."""
    if isinstance(node, ast.Subscript) and is_sys_modules(node.value):
        return const_str(node.slice)
    if not isinstance(node, ast.Call) or not node.args:
        return None
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr == "get" and is_sys_modules(func.value):
        return const_str(node.args[0])
    if isinstance(func, ast.Attribute) and func.attr == "import_module":
        return const_str(node.args[0])
    if isinstance(func, ast.Name) and func.id == "__import__":
        return const_str(node.args[0])
    return None


def import_targets(tree):
    """(line, dotted module) for every absolute import, including ones inside functions."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module


def check(root):
    """Violations under root/agl as 'path:line: message' strings, in path order."""
    roots = {p.stem for p in root.glob("*.py")}
    found = []
    for path in sorted((root / "agl").rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for line, module in import_targets(tree):
            if module.split(".")[0] in roots:
                found.append(f"{rel}:{line}: imports root module {module}")
        for node in ast.walk(tree):
            name = lookup_name(node)
            if name is not None and not name.startswith(ALLOWED_PREFIXES):
                found.append(f"{rel}:{node.lineno}: looks up module {name!r} by name")
    return found


def check_shell_caps(root):
    """Root shells under `root` that outgrew SHELL_CAPS, as 'path:line: message' strings."""
    found = []
    for name, cap in sorted(SHELL_CAPS.items()):
        path = root / name
        if path.is_file():
            lines = len(path.read_text(encoding="utf-8").splitlines())
            if lines > cap:
                found.append(f"{name}:{lines}: root shell is {lines} lines, cap {cap}")
    return found


def check_root_files(root):
    """Root .py files outside ALLOWED_ROOT_SHELLS, as 'path:1: message' strings."""
    found = []
    for path in sorted(root.glob("*.py")):
        if path.name not in ALLOWED_ROOT_SHELLS:
            found.append(f"{path.name}:1: root .py file outside the Layer contract shell list")
    return found


def main():
    found = check(ROOT) + check_shell_caps(ROOT) + check_root_files(ROOT)
    for line in found:
        sys.stdout.write(line + "\n")
    if found:
        sys.stdout.write(f"{len(found)} root-import or shell-cap violation(s)\n")
        return 1
    sys.stdout.write("root imports and shell caps: clean\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
