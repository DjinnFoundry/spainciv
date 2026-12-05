"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say.

A country with `source_files` (Spain) writes each entry without its "files" and with "retrieved", the newest
retrieval of its files, and the lists by source id in sources/files.json, which the Almanac loads when «Fuentes» opens: the
lists are most of sources.json (2.9 MB of 3.1 for Spain) and the first paint waits for sources.json (DECISIONS A306).
Each file there keeps only what «Fuentes» shows (SHOWN): the file name and its hash stay in the manifests and the source
zip (DECISIONS A465).
"""

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web, write_web_raw
from ..countries import active
from ..sources import sources_for
from . import texts_es

# A country whose interface is not in English gives its sources' Almanac texts in its language (by source id).
LOCAL = {"es": texts_es.source}

REQUIRES: list[str] = []
PRODUCES = ["sources.json"]
RUN_LAST = True

FILES = "sources/files.json"  # in a folder of data/: numbers and addresses, the same in every language, so no overlay
SHOWN = ("url", "retrieved", "bytes")  # what «Fuentes» shows of a file (web/js/ui/pedia.js), all FILES keeps


def newest(files: list[dict]) -> str | None:
    """The latest `retrieved` of a source's files (ISO dates and times sort as text); None without files."""
    return max((f["retrieved"] for f in files), default=None)


def build() -> None:
    out, by_id = [], {}
    for s in sources_for(active().id):
        if s.held:  # licence undecided: not in the Almanac until it is (core/source.Source.held)
            continue
        try:
            payload = load_interim_payload(s.id)
        except FileNotFoundError:
            payload = {}
        manifest = read_manifest(s.id)
        used = payload.get("files")  # raw files the latest process() said it used, else cite them all
        names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
        if used is not None and len(names) < len(used):
            print(f"    ! {s.id}: {len(used) - len(names)} used file(s) missing from manifest")
        files = [
            {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
            for name in names
            for m in [manifest[name]]
        ]
        vintage = payload.get("vintage")
        entry = LOCAL.get(active().id, lambda e: e)({**s.info.to_dict(), "vintage": vintage, "files": s.cite(files)})
        if active().source_files:
            by_id[s.id] = [{k: f[k] for k in SHOWN} for f in entry.pop("files")]
            entry["retrieved"] = newest(by_id[s.id])
        out.append(entry)
    write_web("sources.json", out)
    if active().source_files:
        write_web_raw(FILES, by_id)
