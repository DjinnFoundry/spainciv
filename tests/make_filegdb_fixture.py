"""Regenerate the FileGDB table tests/test_filegdb.py and tests/test_csn_radon.py read:

    uv run python tests/make_filegdb_fixture.py [path/to/potencial_radon.zip]

From the CSN's radon potential map (default: data/raw/csn_radon/potencial_radon.zip, sources/es/csn_radon.py), the
table `unidades_litoestratigraficas_categorias` (a0000000a): only its header and field section are kept byte for byte
(the field names, types and the coordinate system, none of the map's content). Then a deleted row and one row written
here with the class «< 100» and a made-up ring: a regular octagon of 28 km² centred on La Graciosa, placed where the
Canaries' inset would draw it (UTM 28 plus csn_radon.INSET_SHIFT), with its own area as Shape_Area. No CSN geometry is
copied into the repository (DECISIONS A385, F295). Written to tests/fixtures/csn_radon_head.gdbtable.bz2 and
tests/fixtures/csn_radon_head.gdbtablx. Only rerun this on purpose.
"""

from __future__ import annotations

import bz2
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.core.geo import ring_area  # noqa: E402
from pipeline.core.paths import RAW  # noqa: E402
from pipeline.core.utm import lonlat_to_utm  # noqa: E402
from pipeline.sources.es import csn_radon as C  # noqa: E402
from test_filegdb import TABLE, TABLX, enc_varuint, polygon_blob, row_bytes, table_bytes  # noqa: E402

CENTRE = (-13.505, 29.24)  # lon, lat: La Graciosa
AREA_KM2 = 28.0


def octagon() -> list[tuple[float, float]]:
    """A clockwise regular octagon of AREA_KM2 around CENTRE, in the inset's coordinates."""
    e, n = lonlat_to_utm(*CENTRE, 28)
    dx, dy = C.INSET_SHIFT
    r = math.sqrt(AREA_KM2 * 1e6 / (2 * math.sqrt(2)))
    ring = [(e + dx + r * math.cos(-k * math.pi / 4), n + dy + r * math.sin(-k * math.pi / 4)) for k in range(8)]
    return ring + ring[:1]


def main(path: Path) -> None:
    table = C.read_zip(path.read_bytes())
    ring = octagon()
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
