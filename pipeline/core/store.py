"""Reading/writing interim and web output files.

All writes are atomic (temp file + os.replace), so an interrupted run never
leaves a truncated JSON file for the next step or the browser to choke on.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import lang

# Cloudflare Pages refuses a deploy with any file over 25 MiB: `package` stops before that happens and `check` reports
# a lens file over it (A105, A180).
FILE_LIMIT = 25 * 1024 * 1024
LENSES = "lenses.json"  # its lenses may read their values from files of their own (with_lens_values)


def interim_dir() -> Path:
    """data/interim (or the active country's own folder): see pipeline/countries."""
    from ..countries import active

    return active().interim_dir


def web_dir() -> Path:
    """web/data (or the active country's own folder): what the browser loads."""
    from ..countries import active

    return active().web_data_dir


def atomic_write_text(path: Path, text: str) -> None:
    """Write `text` to `path` via a sibling temp file and os.replace."""
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_bytes(path: Path, body: bytes) -> None:
    """Write `body` to `path` via a sibling temp file and os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(body)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save_interim(name: str, data: dict, *, vintage: str | None = None) -> None:
    """Save data/interim/<name>.json. A "_files" key (raw files used) is stored as payload["files"]."""
    data = dict(data)
    files = data.pop("_files", None)
    payload = {
        "name": name,
        "processed": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "vintage": vintage,
        "data": data,
    }
    if files is not None:
        payload["files"] = sorted(str(f) for f in files)
    atomic_write_text(interim_dir() / f"{name}.json", json.dumps(payload, separators=(",", ":")))


class MissingInterim(FileNotFoundError):
    """data/interim/<name>.json was never processed here (data/interim is not in git, so CI has none)."""

    def __init__(self, name: str):
        super().__init__(f"interim '{name}' missing – run: uv run python -m pipeline process {name}")
        self.name = name


def load_interim_payload(name: str) -> dict:
    path = interim_dir() / f"{name}.json"
    if not path.exists():
        raise MissingInterim(name)
    return json.loads(path.read_text())


def load_interim(name: str) -> Any:
    return load_interim_payload(name)["data"]


def _dump(data: Any) -> str:
    return json.dumps(data, separators=(",", ":"), allow_nan=False)


def write_web(name: str, data: Any, echo: bool = True) -> None:
    """Write web data/<name>. For a country in several languages (core/lang.py), its texts go in the first language
    and <name minus .json>.<lang>.json gets the other languages' overlay, written even when empty so the browser can
    always ask for it. `echo`: print a line for it (a builder writing many files prints its own summary)."""
    from ..countries import active

    langs = active().langs
    base, overlays = lang.split(data, langs) if len(langs) > 1 else (data, {})
    extra = ""
    for code, overlay in overlays.items():
        o = _dump(overlay)
        atomic_write_text(web_dir() / lang.overlay_name(name, code), o)
        extra += f", {code} {len(o) / 1e3:.0f} kB"
    write_web_raw(name, base, extra, echo)


def write_web_raw(name: str, data: Any, extra: str = "", echo: bool = True) -> None:
    """Write web data/<name> as it is, with no language overlay: for a file with no texts (sources/files.json)."""
    text = _dump(data)
    atomic_write_text(web_dir() / name, text)
    if echo:
        print(f"    → {web_dir().parent.name}/{web_dir().name}/{name} ({len(text) / 1e3:.0f} kB{extra})")


def write_web_folder(folder: str, docs: dict[str, Any]) -> None:
    """Write web data/<folder>/<name>.json for each name of `docs`: numbers only, with no language overlay (the browser
    fetches them as they are, app.loadNumbers). A file of a name no longer in `docs` is removed."""
    path = web_dir() / folder
    path.mkdir(parents=True, exist_ok=True)
    for stale in path.glob("*.json"):
        if stale.stem not in docs:
            stale.unlink()
    for name, doc in docs.items():
        atomic_write_text(path / f"{name}.json", _dump(doc))


def load_web(name: str, optional: bool = False, texts: bool = False) -> Any:
    """Read a web data file another builder wrote (None if `optional` and it does not exist): its texts in the country's
    first language, or with `texts` as lang.Text in every language (for a builder that writes the file again)."""
    from ..countries import active

    return read_web(web_dir(), name, active().langs if texts else (), optional)


def read_web(folder: Path, name: str, langs: tuple[str, ...] = (), optional: bool = False) -> Any:
    """A web data file of `folder` with the overlays of langs[1:] joined back as lang.Text (none: as it is). lenses.json
    comes with every lens's values, those its lenses read from a file of their own (`values_from`) included."""
    path = Path(folder) / name
    if optional and not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if len(langs) >= 2:
        overlays = {code: json.loads((Path(folder) / lang.overlay_name(name, code)).read_text(encoding="utf-8")) for code in langs[1:]}
        data = lang.join(data, overlays, langs[0])
    return with_lens_values(data, path.parent, langs) if name == LENSES else data


def with_lens_values(doc: Any, folder: Path, langs: tuple[str, ...] = ()) -> Any:
    """Put back, in place, the values (and labels and names, when the file has them; the names with the overlays of
    langs[1:], as read_web) of every lens of a lenses.json doc that reads them from a file of its own
    (`"values_from": "lenses/<id>"`, pipeline/build/lens_files.py). Raises FileNotFoundError when a file is missing."""
    for lens in doc.get("lenses", []) if isinstance(doc, dict) else []:
        if isinstance(lens, dict) and "values_from" in lens:
            lens.update(read_web(folder, f"{lens['values_from']}.json", langs))
    return doc
