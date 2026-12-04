"""results.json next to this file: each script writes its own top-level key, so they can run in any order."""

from __future__ import annotations

import json
from pathlib import Path

PATH = Path(__file__).with_name("results.json")


def update(key: str, value) -> None:
    doc = json.loads(PATH.read_text()) if PATH.exists() else {}
    doc[key] = value
    PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    # python results.py <key> <file.json>: stores a JSON file (bench.mjs output) under <key>
    import sys

    update(sys.argv[1], json.loads(Path(sys.argv[2]).read_text()))
