"""Turn text into a URL-friendly slug."""
import re
import unicodedata


def slugify(text):
    """Lowercase, keep a-z and 0-9, and join each run of anything else with one hyphen."""
    # Accented letters split into a base letter plus a mark; keep only ASCII.
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text) if ord(ch) < 128)
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
