"""Path containment: is one path the same as, or inside, another?

Pure string work (stdlib only, no filesystem reads). The system-folder guard and the uninstall
guard both ask this question, so both get the same answer. Both sides are normalized first:
forward slashes, no trailing slash, and folded case, so a backslash, a slash or a different
case in a folder name never changes the result. Case folding happens on every OS, as it always
has here.

is_link and remove_tree are the one place that deletes a tree without following links. They do
read the disk. They live here, not in app or platform, so every layer shares the same no-follow rule.
"""
import hashlib
import os
import re
import stat

_REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT: a Windows symlink or junction


def _norm(path):
    """One comparable form for a path: forward slashes, no trailing slash, folded case."""
    return os.path.normpath(str(path).replace("\\", "/")).replace("\\", "/").rstrip("/").casefold()


def is_under(child, root):
    r"""True when child is root or inside it. Different drives share no path, so they are never under.

    A drive root ("C:\") or the filesystem root ("/") contains everything below it; a sibling
    that only shares a name prefix (C:\Windows.old next to C:\Windows) is not inside.

    Pure lexical check (no disk I/O, case-folds on all OSes). Use `is_real_under` when symlinks,
    junctions, and `..` must be resolved against the filesystem.
    """
    if not root:
        return False
    child_n, root_n = _norm(child), _norm(root)
    return child_n == root_n or child_n.startswith(root_n + "/")


def is_real_under(child, root):
    """True when `child` (after resolving symlinks, junctions, and `..`) is `root` or inside it.

    Uses OS-native case folding (`os.path.normcase`). Unlike `is_under`, this reads the filesystem
    via `os.path.realpath`.
    """
    if not child or not root:
        return False
    try:
        child_r = os.path.normcase(os.path.realpath(child))
        root_r = os.path.normcase(os.path.realpath(root))
        return os.path.commonpath([root_r, child_r]) == root_r
    except ValueError:
        return False


def _unquote(text):
    """Percent-decode UTF-8 %XX sequences in a URL path."""
    if "%" not in text:
        return text
    out, i, raw = bytearray(), 0, text.encode("utf-8", errors="surrogatepass")
    while i < len(raw):
        if raw[i] == 37 and i + 2 < len(raw):
            try:
                out.append(int(raw[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.append(raw[i])
        i += 1
    return out.decode("utf-8", errors="replace")


def from_file_url(value):
    """Turn a local `file://` URL into a plain path, or return a plain path unchanged.

    Returns None for non-strings, non-`file` schemes, non-local hosts (such as UNC
    `file://server/share`), query/fragment suffixes, or empty paths.
    """
    if not isinstance(value, str):
        return None
    if "://" not in value:
        return value
    scheme, _, rest = value.partition("://")
    if scheme.lower() != "file" or "?" in rest or "#" in rest:
        return None
    slash = rest.find("/")
    if slash == -1:
        return None
    netloc, raw_path = rest[:slash], rest[slash:]
    if netloc.lower() not in ("", "localhost"):
        return None
    raw = _unquote(raw_path)
    if not raw or "\x00" in raw:
        return None
    if len(raw) >= 3 and raw[0] == "/" and raw[1].isascii() and raw[1].isalpha() and raw[2] == ":" and (
        len(raw) == 3 or raw[3] in ("/", "\\")
    ):
        raw = raw[1:]
    return raw or None


def relative_file_urls(text, workspace):
    """`text` with each `file://` address inside `workspace` swapped for its name there. Small models lose
    their way with the long form. Anything outside the folder stays as typed, for the boundary to judge."""
    def swap(match):
        url = match.group(0).rstrip(".,;:!?)]}")
        plain = from_file_url(url)
        if not workspace or not plain or not is_under(plain, os.path.abspath(workspace)):
            return match.group(0)
        name = os.path.relpath(plain, os.path.abspath(workspace)).replace("\\", "/")
        return name + match.group(0)[len(url):]

    return re.sub(r"file://[^\s\"'<>`]+", swap, text, flags=re.IGNORECASE)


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
DEMO_PAGE = "index.html"  # the setup demo writes workspace/index.html
DEMO_MARK = "demo-page.sha256"  # in workspace/.agl: the demo page's hash, so an unchanged page counts as Homeport's
HOMEPORT_AGL = ("memory", DEMO_MARK)


def _sha256(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


DEMO_NAME = re.compile(r"index(\.demo(-\d+)?)?\.html")  # the only names the mark may hold: it feeds a delete


def _unchanged_demo(folder):
    """The name of the marked demo page in `folder` while it is byte for byte what the demo wrote, else None."""
    try:
        with open(os.path.join(folder, ".agl", DEMO_MARK), encoding="utf-8") as f:
            digest, _, name = f.read().strip().partition(" ")
    except OSError:
        return None
    name = name or DEMO_PAGE  # a mark from before the name was recorded
    return name if digest and DEMO_NAME.fullmatch(name) and _sha256(os.path.join(folder, name)) == digest else None


def demo_page_name(workspace_dir):
    """Where the setup demo writes: index.html, or a new name when that file is the user's."""
    folder, ours = str(workspace_dir), _unchanged_demo(str(workspace_dir))
    for name in (DEMO_PAGE, "index.demo.html", *(f"index.demo-{n}.html" for n in range(2, 1000))):
        if name == ours or not os.path.exists(os.path.join(folder, name)):
            return name
    return f"index.demo-{os.getpid()}.html"


def page_bytes(workspace_dir):
    """The user's index.html as it is now, or None: kept so a demo that wanders onto it can be undone."""
    try:
        with open(os.path.join(str(workspace_dir), DEMO_PAGE), "rb") as f:
            return f.read()
    except OSError:
        return None


def put_page_back(workspace_dir, data):
    """Restore index.html if the demo changed or removed it. True when it had to."""
    if data is None or page_bytes(workspace_dir) == data:
        return False
    with open(os.path.join(str(workspace_dir), DEMO_PAGE), "wb") as f:
        f.write(data)
    return True


def mark_demo_page(workspace_dir, name=DEMO_PAGE):
    """Note the hash of the demo page the setup demo just wrote. Uninstall removes that page only while it still
    has this hash, so a page the user changed stays. Never raises."""
    digest = _sha256(os.path.join(str(workspace_dir), name))
    if not digest:
        return
    folder = os.path.join(str(workspace_dir), ".agl")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, DEMO_MARK), "w", encoding="utf-8") as f:
            f.write(f"{digest} {name}")
    except OSError:
        pass


def demo_page_unchanged(root):
    """The name of the setup demo's page in <root>/workspace while it is unchanged, else None."""
    return _unchanged_demo(os.path.join(str(root), "workspace"))


def _only_index(agl_dir):
    try:
        return all(name in HOMEPORT_AGL for name in os.listdir(agl_dir))
    except OSError:
        return False


def workspace_has_work(root):
    """True when <root>/workspace holds anything besides the .gitkeep the repo ships, Homeport's own memory index
    (.agl/memory) and the setup demo's page while it is unchanged."""
    folder = os.path.join(str(root), "workspace")
    try:
        names = os.listdir(folder)
    except OSError:
        return False
    demo = demo_page_unchanged(root)
    return any(name != ".gitkeep" and not (name == ".agl" and _only_index(os.path.join(folder, name)))
               and name != demo for name in names)


def _clear_homeport_files(root):
    """In a workspace that stays: remove Homeport's index, the unchanged demo page and its mark."""
    folder = os.path.join(root, "workspace")
    doomed = [os.path.join(root, *INDEX_PARTS), os.path.join(folder, ".agl", DEMO_MARK)]
    demo = demo_page_unchanged(root)
    if demo:
        doomed.insert(0, os.path.join(folder, demo))
    for path in doomed:
        try:
            remove_tree(path)
        except OSError:
            pass
    try:
        os.rmdir(os.path.join(folder, ".agl"))  # only when empty
    except OSError:
        pass


def clear_repo(root):
    """Remove the repo folder Homeport was cloned into. workspace/ stays when it holds the user's work, and then
    the folder stays around it. Links are unlinked, never followed. Returns what should be gone but is still
    there (a kept workspace is not in it), so an empty list means done."""
    root = os.path.abspath(str(root))
    keep = "workspace" if workspace_has_work(root) else None
    if keep:  # the user's files stay; Homeport's index, demo page and mark go
        _clear_homeport_files(root)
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
