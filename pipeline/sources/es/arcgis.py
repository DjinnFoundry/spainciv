"""ArcGIS Online feature-service queries for the Spanish sources that read one (embalses.py, miteco_escasez.py): the answer
is cached next to its returnCountOnly answer and must be complete, or the cached file is discarded and the fetch
fails."""

from __future__ import annotations

import json
import urllib.parse


def check_layer(doc: dict, count: dict, what: str) -> list[dict]:
    """The features of an ArcGIS query answer, after checking it is complete: no error, no `exceededTransferLimit`,
    and as many features as the layer's returnCountOnly answer says."""
    if "error" in doc or "error" in count:
        raise ValueError(f"{what}: the service answered an error ({doc.get('error') or count.get('error')})")
    feats = doc.get("features") or []
    if doc.get("exceededTransferLimit") or len(feats) != count.get("count"):
        raise ValueError(f"{what}: {len(feats)} features for a count of {count.get('count')}"
                         f"{' (exceededTransferLimit)' if doc.get('exceededTransferLimit') else ''}")
    return feats


def count_file(file: str) -> str:
    """Where the returnCountOnly answer of a cached query `file` is kept."""
    return file.replace(".json", "_count.json")


def fetch_layer(source, layer: str, params: dict, file: str, force: bool) -> None:
    """Download a whole layer query (`layer` ends in /query) and its count into `source`'s raw folder."""
    base = {"where": "1=1", "f": "json"}
    path = source.download(f"{layer}?{urllib.parse.urlencode({**base, **params})}", file, force=force)
    count = source.download(f"{layer}?{urllib.parse.urlencode({**base, 'returnCountOnly': 'true'})}",
                            count_file(file), force=force)
    try:
        check_layer(json.loads(path.read_text()), json.loads(count.read_text()), file)
    except ValueError:
        source.discard(file)
        raise


def read_layer(raw_dir, file: str) -> list[dict]:
    """The features of a cached layer query, checked again against its count."""
    return check_layer(json.loads((raw_dir / file).read_text()), json.loads((raw_dir / count_file(file)).read_text()),
                       file)
