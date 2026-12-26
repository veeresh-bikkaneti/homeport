import json
from pathlib import Path

DEFAULTS = {"greeting": "Hello", "name": "World", "repeat": 1}


def load():
    path = Path(__file__).with_name("config.json")
    if not path.is_file():
        return dict(DEFAULTS)
    return {**DEFAULTS, **json.loads(path.read_text(encoding="utf-8"))}


def main():
    cfg = load()
    for _ in range(cfg["repeat"]):
        print("%s, %s!" % (cfg["greeting"], cfg["name"]))


if __name__ == "__main__":
    main()
