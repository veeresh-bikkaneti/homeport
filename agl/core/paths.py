"""Path containment: is one path the same as, or inside, another?

Pure string work (stdlib only, no filesystem reads). The system-folder guard and the uninstall
guard both ask this question, so both get the same answer. Both sides are normalized first:
forward slashes, no trailing slash, and folded case, so a backslash, a slash or a different
case in a folder name never changes the result. Case folding happens on every OS, as it always
has here.

is_link and remove_tree are the one place that deletes a tree without following links. They do
read the disk. They live here, not in app or platform, so every layer shares the same no-follow rule.
"""
import os
import stat

_REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: a Windows symlink or junction


def _norm(path):
    """One comparable form for a path: forward slashes, no trailing slash, folded case."""
    return os.path.normpath(str(path).replace("\\", "/")).replace("\\", "/").rstrip("/").casefold()


def is_under(child, root):
    r"""True when child is root or inside it. Different drives share no path, so they are never under.

    A drive root ("C:\") or the filesystem root ("/") contains everything below it; a sibling
    that only shares a name prefix (C:\Windows.old next to C:\Windows) is not inside.
    """
    if not root:
        return False
    child_n, root_n = _norm(child), _norm(root)
    return child_n == root_n or child_n.startswith(root_n + "/")


def is_link(path):
    """True for a symbolic link or a Windows junction. A missing path is not a link."""
    if os.path.islink(path) or getattr(os.path, "isjunction", lambda _p: False)(path):
        return True
    try:
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & _REPARSE_POINT)
    except OSError:
        return False


def remove_tree(path):
    """Delete a file or a folder tree. A link or junction is unlinked where it sits and never walked,
    so nothing on the far side of it is touched. Raises OSError on the first failure."""
    if is_link(path):
        try:
            os.rmdir(path)  # a folder link or a Windows junction: removes the link itself
        except OSError:
            os.remove(path)  # a file symlink
    elif os.path.isdir(path):
        for entry in os.scandir(path):
            remove_tree(entry.path)
        os.rmdir(path)
    elif os.path.lexists(path):
        _remove_file(path)


def _remove_file(path):
    """Delete one file. Windows refuses a read-only file (git's object and pack files are read-only), so on a
    refusal the read-only flag is cleared and the delete tried once more."""
    try:
        os.remove(path)
    except PermissionError:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        os.remove(path)


INDEX_PARTS = ("workspace", ".agl", "memory")  # Homeport's memory index of the workspace: rebuilt, never the user's


def _only_index(agl_dir):
    try:
        return all(name == "memory" for name in os.listdir(agl_dir))
    except OSError:
        return False


def workspace_has_work(root):
    """True when <root>/workspace holds anything besides the .gitkeep the repo ships and Homeport's own memory
    index (.agl/memory)."""
    folder = os.path.join(str(root), "workspace")
    try:
        names = os.listdir(folder)
    except OSError:
        return False
    return any(name != ".gitkeep" and not (name == ".agl" and _only_index(os.path.join(folder, name)))
               for name in names)


def clear_repo(root):
    """Remove the repo folder Homeport was cloned into. workspace/ stays when it holds the user's work, and then
    the folder stays around it. Links are unlinked, never followed. Returns what should be gone but is still
    there (a kept workspace is not in it), so an empty list means done."""
    root = os.path.abspath(str(root))
    keep = "workspace" if workspace_has_work(root) else None
    if keep:  # the user's files stay; Homeport's index of them goes
        try:
            remove_tree(os.path.join(root, *INDEX_PARTS))
        except OSError:
            pass
    try:
        names = os.listdir(root)
    except OSError:
        return [] if not os.path.lexists(root) else [root]
    for name in names:
        if name != keep:
            try:
                remove_tree(os.path.join(root, name))
            except OSError:
                pass
    if keep is None:
        try:
            os.rmdir(root)
        except OSError:
            pass
    left = [os.path.join(root, n) for n in os.listdir(root) if n != keep] if os.path.isdir(root) else []
    if keep is None and os.path.isdir(root) and not left:
        left = [root]
    return left
