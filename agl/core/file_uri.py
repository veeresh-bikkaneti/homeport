"""Turn a file:// URI from the model into a local path. Pure string work: urllib is not allowed in this layer."""

import re


def local_path(uri):
    """The path a plain local file:/// URI names, decoded once, or None for any other URI (a server, a query)."""
    if not uri.startswith("file:///") or "?" in uri or "#" in uri:
        return None
    raw = uri[len("file://"):].encode("utf-8")
    path = re.sub(rb"%([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), raw).decode("utf-8", "replace")
    if re.match(r"/[A-Za-z]:[\\/]", path):
        return path[1:]
    return None if path.startswith(("//", "/\\")) else path
