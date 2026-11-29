"""Regenerate tests/fixtures/infoelectoral_202307.zip, the cut-down election ZIP tests/test_infoelectoral.py reads.

    uv run python tests/make_infoelectoral_fixture.py [path/to/02202307_MUNI.zip]

Keeps from the Ministry's July 2023 ZIP (default: data/raw/infoelectoral/) the lines of three municipalities, as
written: Abla (04001) and Abrucena (04002), and Bilbao (48020), which also has rows for its districts. Files 02 and 07
keep their only line and the national row; files 03 and 08 keep the candidacies with votes in those municipalities
and in the national row, so the national lists' votes no longer add up to file 07's (the parser reports that). Bytes
stay latin-1, one line per record ending in LF, as the Ministry's files do. Only rerun this on purpose.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.core.paths import RAW  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "infoelectoral_202307.zip"
KEEP = ("04001", "04002", "48020")


def main(src: Path) -> None:
    with zipfile.ZipFile(src) as zf:
        files = {n: zf.read(n).decode("latin-1").splitlines() for n in zf.namelist() if n.upper().endswith(".DAT")}
    by = {n[:2]: n for n in files}
    f05 = [l for l in files[by["05"]] if l and l[11:16] in KEEP]
    f06 = [l for l in files[by["06"]] if l and l[9:14] in KEEP]
    cands = {l[16:22] for l in f06}
    f07 = [l for l in files[by["07"]] if l[9:13] == "9999"]
    f08 = [l for l in files[by["08"]] if l[9:13] == "9999" and l[14:20] in cands]
    f03 = [l for l in files[by["03"]] if l and l[8:14] in cands]
    out = {by["02"]: files[by["02"]][:1], by["03"]: f03, by["05"]: f05, by["06"]: f06, by["07"]: f07, by["08"]: f08}
    FIXTURE.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(FIXTURE, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, lines in sorted(out.items()):
            zf.writestr(zipfile.ZipInfo(name, (2023, 12, 27, 10, 30, 0)), ("\n".join(lines) + "\n").encode("latin-1"))
    print(f"{FIXTURE}: {', '.join(f'{n} {len(l)} lines' for n, l in sorted(out.items()))}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RAW / "infoelectoral" / "02202307_MUNI.zip")
