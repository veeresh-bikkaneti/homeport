import json

out = {}
with open("notes.txt", encoding="utf-8") as handle:
    for line in handle:
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        name, value = line.split(":", 1)
        out[name.strip().lower()] = value.strip()
print(json.dumps(out))
