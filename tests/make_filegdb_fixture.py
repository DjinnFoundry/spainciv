"""Regenerate the FileGDB table tests/test_filegdb.py and tests/test_csn_radon.py read:

    uv run python tests/make_filegdb_fixture.py [path/to/potencial_radon.zip]

From the CSN's radon potential map (default: data/raw/csn_radon/potencial_radon.zip, sources/es/csn_radon.py), the
table `unidades_litoestratigraficas_categorias` (a0000000a): its header and field section kept byte for byte, then a
deleted row and one row re-encoded with the class «< 100» and a single ring, La Graciosa as the Canaries' inset draws
it (simplified to SIMPLIFY metres, so the file stays small), with its own area as Shape_Area. Written to
tests/fixtures/csn_radon_head.gdbtable.bz2 and tests/fixtures/csn_radon_head.gdbtablx. Only rerun this on purpose.
"""

from __future__ import annotations

import bz2
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.core.geo import ring_area, simplify  # noqa: E402
from pipeline.core.paths import RAW  # noqa: E402
from pipeline.sources.es import csn_radon as C  # noqa: E402
from test_filegdb import TABLE, TABLX, enc_varuint, polygon_blob, row_bytes, table_bytes  # noqa: E402

SIMPLIFY = 25.0  # metres
GRACIOSA = (-13.6, 29.18, -13.4, 29.30)  # lon, lat box of the island, after un-shifting the inset


def graciosa(table) -> list[tuple[float, float]]:
    for row in table.rows():
        if row["cat_radon"] != "< 100":
            continue
        for ring in table.rings(row["Shape"]):
            if len(ring) > 1000 and C.in_inset(ring):
                lon0, lat0, lon1, lat1 = GRACIOSA
                if all(lon0 <= lon <= lon1 and lat0 <= lat <= lat1 for lon, lat in C.unproject(ring, True)):
                    return ring
    raise SystemExit("no ring of La Graciosa in the table")


def main(path: Path) -> None:
    table = C.read_zip(path.read_bytes())
    ring = simplify(graciosa(table), SIMPLIFY)
    g = table.geometry
    blob = polygon_blob([ring], g.x_origin, g.y_origin, g.xy_scale)
    area = abs(ring_area(ring))
    length = sum(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
    label = "< 100".encode()
    row = row_bytes([False] * 5, [enc_varuint(len(blob)) + blob, struct.pack("<h", 1),
                                  enc_varuint(len(label)) + label, struct.pack("<dd", length, area)])
    head = table.b[:table.data_start]
    body, x = table_bytes(head, [None, row])
    TABLE.write_bytes(bz2.compress(body, 9))
    TABLX.write_bytes(x)
    print(f"{TABLE.name}: {len(ring)} points, {area / 1e6:.1f} km²; {TABLX.name}: {len(x)} bytes")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else RAW / "csn_radon" / C.ZIP)
