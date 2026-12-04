"""The European Parliament's records of Spain's MEPs → pipeline/sources/es/data/eurodiputados_pe.csv.

Not part of the pipeline: the table backs the European family of the territorial parties in bloques.csv (DECISIONS
E611), and this script lets anyone redo it. Run it by hand, with the standard library only:

    python3 -I pipeline/sources/es/tools/eurodiputados_pe.py /tmp/pe pipeline/sources/es/data/eurodiputados_pe.csv

It reads the list of every MEP who has represented Spain (the open data API, country-of-representation=ES), then each
MEP's record, and keeps two kinds of membership: the national party the MEP was elected for (NATIONAL_POLITICAL_GROUP,
`tipo` partido) and the group of the Parliament the MEP sat in (EU_POLITICAL_GROUP, `tipo` grupo), each with its dates
and the short label of its corporate body. A claim in bloques.csv that no MEP was elected under a party's name is
checked against the `partido` labels of this table. The first argument is a cache folder: a record already there is not
fetched again, so a run cut short by the API's rate limit can resume.

Source: European Parliament open data, https://data.europarl.europa.eu (reuse allowed with the source acknowledged,
https://www.europarl.europa.eu/legal-notice/en/). Each row cites its MEP's record by id.
"""

from __future__ import annotations

import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

API = "https://data.europarl.europa.eu/api/v2/"
FORMAT = "format=application%2Fld%2Bjson"
KINDS = {"NATIONAL_POLITICAL_GROUP": "partido", "EU_POLITICAL_GROUP": "grupo"}
PAUSE = 0.3  # seconds between requests, to stay under the API's rate limit
COLUMNS = ("eurodiputado", "nombre", "tipo", "organizacion", "etiqueta", "desde", "hasta")


def get(path: str, cache: Path) -> dict:
    """A JSON-LD document of the API, from `cache` when it is there; a 429 waits and retries."""
    file = cache / (path.split("?")[0].replace("/", "_") + ".json")
    if file.exists():
        return json.loads(file.read_text(encoding="utf-8"))
    for attempt in range(8):
        try:
            req = urllib.request.Request(f"{API}{path}", headers={"Accept": "application/ld+json",
                                                                 "User-Agent": "spainciv-eurodiputados"})
            with urllib.request.urlopen(req, timeout=60) as r:
                doc = json.load(r)
            file.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            time.sleep(PAUSE)
            return doc
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"{path}: still rate limited, run again later (the cache keeps what was fetched)")


def rows(cache: Path) -> list[dict]:
    meps = get(f"meps?country-of-representation=ES&{FORMAT}&limit=1000", cache)["data"]
    labels, out = {}, []
    for m in meps:
        mid = m["identifier"]
        record = get(f"meps/{mid}?{FORMAT}", cache)["data"][0]
        for ms in record.get("hasMembership", []):
            kind = KINDS.get(ms.get("membershipClassification", "").split("/")[-1])
            if not kind:
                continue
            org = ms["organization"].split("/")[-1]
            if org not in labels:
                body = get(f"corporate-bodies/{org}?{FORMAT}", cache)["data"][0]
                labels[org] = body.get("label") or (body.get("altLabel") or {}).get("en") or ""
            when = ms.get("memberDuring") or {}
            out.append({"eurodiputado": mid, "nombre": record["label"], "tipo": kind, "organizacion": org,
                        "etiqueta": labels[org], "desde": when.get("startDate", ""), "hasta": when.get("endDate", "")})
    return sorted(out, key=lambda r: (int(r["eurodiputado"]), r["desde"], r["tipo"], r["organizacion"]))


def main(cache: str, out: str) -> None:
    Path(cache).mkdir(parents=True, exist_ok=True)
    table = rows(Path(cache))
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(f"# Spain's MEPs in the European Parliament's open data (https://data.europarl.europa.eu, reuse with the "
                f"source acknowledged), read on {date.today().isoformat()} by\n# pipeline/sources/es/tools/"
                "eurodiputados_pe.py: per MEP, the national party (tipo partido) and the Parliament group (tipo grupo) "
                "of each membership,\n# with its dates. Record of MEP n: "
                f"{API}meps/n?{FORMAT}. Used by bloques.csv (DECISIONS E611).\n")
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    print(f"{len({r['eurodiputado'] for r in table})} MEPs, {len(table)} memberships → {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
