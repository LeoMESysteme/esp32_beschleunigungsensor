"""Keeps slow results of the build in site/cache, named by everything they depend on. Deleting the folder is always safe."""
import hashlib
import json
from pathlib import Path

CACHE = Path(__file__).resolve().parent / "cache"


def stored(kind, inputs, modules, make):
    """make() as JSON. inputs: strings, bytes and lists of them; modules: files whose code decides about the result."""
    key = hashlib.sha256()
    for part in [*inputs, *(Path(m).read_bytes() for m in modules)]:
        data = part if isinstance(part, bytes) else json.dumps(part, ensure_ascii=False).encode()
        key.update(b"%d:" % len(data) + data)
    file = CACHE / kind / f"{key.hexdigest()[:32]}.json"
    try:
        return json.loads(file.read_text("utf8"))
    except (FileNotFoundError, ValueError):
        pass
    value = make()
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(f".{id(value)}.part")
    part.write_text(json.dumps(value, ensure_ascii=False), "utf8")
    part.replace(file)
    return value
