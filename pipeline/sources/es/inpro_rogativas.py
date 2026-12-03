"""INPRO, the INternational Pro pluvia ROgation database: the dated pro pluvia rogations (public prayers for rain)
that historians have found in archives of 11 countries in Europe, the Americas and the Philippines, 1333-1949 (DECISIONS
F214, E528). The Unciv drought's rogation choice cites it (pipeline/build/spain_unciv_drought.py).

* Paper: Domínguez-Castro F. et al., «Dating historical droughts from religious ceremonies, the international pro
  pluvia rogation database», Scientific Data 8, 186 (2021), doi 10.1038/s41597-021-00952-5, CC BY 4.0.
* Dataset: figshare article 14054246 v1, doi 10.6084/m9.figshare.14054246.v1, CC0; one CSV, INPROdataset_FDC.csv.

The file is Windows-1252 (Latin-1 plus the typographic quotes, dashes and ellipsis of 0x80-0x9F, which its sources
use), `;`-separated, with CRLF line ends; a field may hold a bare line feed, so rows are split at CRLF only. Three lines
of preamble (citation, abstract, contact), then the header, typos and trailing spaces included, then one row per
rogation. The last column (the bibliographic source) sometimes holds `;` itself, so a row is split into at most
len(HEADER) fields. `process` refuses a file whose SHA256 is not SHA256 (the dataset is version 1 on figshare; a new
version must be read again) and a header that is not HEADER.

One record per row, every country: which rows fall in Spain is the build's call (spain_unciv_drought.rogations). A row
without a year or coordinates is skipped and counted. Coordinates with a decimal comma are read too.
"""

from __future__ import annotations

from ...core.fetch import sha256_of
from ...core.source import Source, SourceInfo

URL = "https://ndownloader.figshare.com/files/27568307"
FILE = "INPROdataset_FDC.csv"
ENCODING = "cp1252"
SHA256 = "21fb7e1fbc2482513e3e2283c48e72de18773eeca1763fe314aa416eba978c91"
DOI = "10.6084/m9.figshare.14054246.v1"
PAPER_DOI = "10.1038/s41597-021-00952-5"
HEADER = ("Year", "Season", "Month", "Day", "Cause", "Location", "Latatitude", "Longitude", "Type of source",
          "Reliability", "Source")


class InproError(ValueError):
    pass


def number(text: str) -> float | None:
    text = text.strip().replace(",", ".")
    return float(text) if text else None


def whole(text: str) -> int | None:
    text = text.strip()
    return int(text) if text else None


def parse(text: str) -> dict:
    """{records, skipped} from the file's text (decoded, CRLF line ends)."""
    lines = text.split("\r\n")
    start = next((k for k, line in enumerate(lines) if line.startswith("Year;")), None)
    if start is None:
        raise InproError("INPRO: no header line starting with «Year;»")
    header = tuple(h.strip() for h in lines[start].split(";"))
    if header != HEADER:
        raise InproError(f"INPRO: header {header}, expected {HEADER}")
    records, skipped = [], 0
    for line in lines[start + 1:]:
        if not line.strip(";").strip():
            continue
        f = dict(zip(HEADER, (v.strip() for v in line.split(";", len(HEADER) - 1))))
        year, lat, lon = whole(f.get("Year", "")), number(f.get("Latatitude", "")), number(f.get("Longitude", ""))
        if year is None or lat is None or lon is None:
            skipped += 1
            continue
        records.append({"year": year, "month": whole(f["Month"]), "day": whole(f["Day"]), "cause": f["Cause"],
                        "place": f["Location"], "lon": lon, "lat": lat, "reliability": whole(f["Reliability"]),
                        "source_type": f["Type of source"]})
    return {"records": records, "skipped": skipped}


class InproRogativas(Source):
    info = SourceInfo(
        id="inpro_rogativas",
        title="INPRO, the International Pro pluvia Rogation database (dated rogations for rain, 1333-1949)",
        publisher="F. Domínguez-Castro and others (Universidad de Zaragoza, CSIC and other centres), on figshare",
        homepage="https://inpro.csic.es/",
        license="CC0 1.0 (dataset); paper CC BY 4.0",
        description="3,536 records of pro pluvia rogations (public prayers for rain) that historians found in the "
        "archives of towns in 11 countries of Europe, the Americas and the Philippines: the year (and the season, month "
        "or day when known), the place, its coordinates, the "
        "type of source and its reliability (Domínguez-Castro et al., Scientific Data 8, 186, 2021). The records say "
        "when a rogation was held, not whether it rained after it; how many a place has depends on which archives have "
        "been studied.",
        used_for=["Unciv drought: the rogation choice's Civilopedia line, the play page and the README"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        path = self.raw_dir / FILE
        if (digest := sha256_of(path)) != SHA256:
            raise InproError(f"INPRO: {FILE} has SHA256 {digest}, expected {SHA256}: a new version must be read again")
        doc = parse(path.read_bytes().decode(ENCODING))
        print(f"    {len(doc['records'])} records, {doc['skipped']} rows without a year or coordinates")
        return {**doc, "file": FILE, "sha256": SHA256, "doi": DOI, "paper_doi": PAPER_DOI,
                "vintage": "INPRO v1 (2021)", "_files": [FILE]}
