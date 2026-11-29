"""Regenerate tests/fixtures/tiff/, the small GeoTIFFs tests/test_tiff.py reads with pipeline/core/tiff.py.

    uv run python tests/make_tiff_fixture.py

Written here byte by byte (TIFF 6.0, BigTIFF and the GeoTIFF tags), with the `zstd` command-line tool for the
Zstandard tiles, so the test needs neither the tool nor GDAL:

* `big.tif`: like the Global Wind Atlas file. Little-endian BigTIFF, 40 × 24 float32 pixels of 0.25° from 10° W,
  45° N, in 16 × 16 tiles, Zstandard (50000) with the floating-point predictor (3), NaN where the column and row are
  both multiples of 7, GDAL_NODATA "nan"; then a 20 × 12 overview (NewSubfileType 1, no geotags), each pixel the mean
  of the 2 × 2 under it.
* `strips.tif` and `strips_deflate.tif`: like PVGIS. Classic TIFF, 12 × 10 float64 pixels of 0.5° from 20° W, 30° N,
  three rows per strip (the last strip shorter), uncompressed and deflate, −9999 in row 4, GDAL_NODATA "-9999".
* `mm.tif` (big-endian) and `lzw.tif` (compression 5): refused.

Pixel (col, row) of the full images is `value(col, row)`. Only rerun this on purpose.
"""

from __future__ import annotations

import math
import struct
import subprocess
import zlib
from pathlib import Path

DIR = Path(__file__).parent / "fixtures" / "tiff"
SHORT, LONG, DOUBLE, ASCII, LONG8 = 3, 4, 12, 2, 16


def value(col: int, row: int) -> float:
    return col + 100 * row + 0.5


def big_value(col: int, row: int) -> float:
    return math.nan if col % 7 == 0 and row % 7 == 0 else value(col, row)


def ifd_bytes(entries: dict, at: int, big: bool, next_at: int) -> tuple[bytes, bytes]:
    """(the IFD, its out-of-line values) for an IFD written at `at`, the values right after it."""
    inline = 8 if big else 4
    count_fmt, off_fmt = ("<Q", "<Q") if big else ("<H", "<I")
    size = struct.calcsize(count_fmt) + len(entries) * (20 if big else 12) + struct.calcsize(off_fmt)
    extra = bytearray()
    out = bytearray(struct.pack(count_fmt, len(entries)))
    codes = {SHORT: "H", LONG: "I", DOUBLE: "d", LONG8: "Q"}
    for tag in sorted(entries):
        typ, vals = entries[tag]
        raw = (vals.encode() + b"\0") if typ == ASCII else struct.pack(f"<{len(vals)}{codes[typ]}", *vals)
        count = len(raw) if typ == ASCII else len(vals)
        out += struct.pack("<HH", tag, typ) + struct.pack("<Q" if big else "<I", count)
        if len(raw) <= inline:
            out += raw.ljust(inline, b"\0")
        else:
            out += struct.pack("<Q" if big else "<I", at + size + len(extra))
            extra += raw + b"\0" * (len(raw) % 2)
    out += struct.pack(off_fmt, next_at)
    return bytes(out), bytes(extra)


def write(path: Path, big: bool, images: list[tuple[dict, list[bytes]]]) -> None:
    """images: (tags without the block offsets, blocks); the block offsets go in tag 324 (tiles) or 273 (strips)."""
    data = bytearray(b"II" + (struct.pack("<HHHQ", 43, 8, 0, 0) if big else struct.pack("<HI", 42, 0)))
    first_ptr = 8 if big else 4
    prev_next = None
    for tags, blocks in images:
        offsets = []
        for b in blocks:
            offsets.append(len(data))
            data += b
        if len(data) % 2:
            data += b"\0"
        tiled = 322 in tags
        typ = LONG8 if big else LONG
        tags = {**tags, (324 if tiled else 273): (typ, offsets), (325 if tiled else 279): (typ, [len(b) for b in blocks])}
        at = len(data)
        ifd, extra = ifd_bytes(tags, at, big, 0)
        if prev_next is None:
            struct.pack_into("<Q" if big else "<I", data, first_ptr, at)
        else:
            struct.pack_into("<Q" if big else "<I", data, prev_next, at)
        prev_next = at + len(ifd) - (8 if big else 4)
        data += ifd + extra
    path.write_bytes(bytes(data))


def predict3(samples: list[float], width: int, code: str, size: int) -> bytes:
    """Rows of floats as predictor 3 stores them: byte planes, most significant first, then horizontal differences."""
    out = bytearray()
    for r in range(len(samples) // width):
        be = struct.pack(f">{width}{code}", *samples[r * width:(r + 1) * width])
        planes = bytes(be[k::size][i] for k in range(size) for i in range(width))
        prev = 0
        for b in planes:
            out.append((b - prev) & 255)
            prev = b
    return bytes(out)


def zstd(raw: bytes) -> bytes:
    return subprocess.run(["zstd", "-q", "-c", "-3"], input=raw, capture_output=True, check=True).stdout


def tiles(width: int, height: int, tile: int, pixel) -> list[bytes]:
    out = []
    for ty in range(0, height, tile):
        for tx in range(0, width, tile):
            samples = [pixel(tx + c, ty + r) if tx + c < width and ty + r < height else 0.0
                       for r in range(tile) for c in range(tile)]
            out.append(zstd(predict3(samples, tile, "f", 4)))
    return out


def big_tif() -> None:
    w, h, tile = 40, 24, 16
    base = {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [32]), 259: (SHORT, [50000]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 317: (SHORT, [3]), 322: (SHORT, [tile]), 323: (SHORT, [tile]), 339: (SHORT, [3]),
            42113: (ASCII, "nan")}
    full = {**base, 33550: (DOUBLE, [0.25, 0.25, 0.0]), 33922: (DOUBLE, [0, 0, 0, -10.0, 45.0, 0])}

    def mean(c, r):
        vals = [big_value(2 * c + i, 2 * r + j) for i in (0, 1) for j in (0, 1)]
        vals = [v for v in vals if v == v]
        return sum(vals) / len(vals)
    ov = {**base, 254: (LONG, [1]), 256: (SHORT, [w // 2]), 257: (SHORT, [h // 2])}
    write(DIR / "big.tif", True, [(full, tiles(w, h, tile, big_value)), (ov, tiles(w // 2, h // 2, tile, mean))])


def strips_tif(name: str, compression: int) -> None:
    w, h, rows = 12, 10, 3
    pix = lambda c, r: -9999.0 if r == 4 else value(c, r)
    strips = []
    for y in range(0, h, rows):
        raw = struct.pack(f"<{w * min(rows, h - y)}d", *(pix(c, r) for r in range(y, min(y + rows, h)) for c in range(w)))
        strips.append(zlib.compress(raw) if compression == 8 else raw)
    tags = {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [64]), 259: (SHORT, [compression]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 278: (SHORT, [rows]), 339: (SHORT, [3]), 33550: (DOUBLE, [0.5, 0.5, 0.0]),
            33922: (DOUBLE, [0, 0, 0, -20.0, 30.0, 0]), 42113: (ASCII, "-9999")}
    write(DIR / name, False, [(tags, strips)])


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    big_tif()
    strips_tif("strips.tif", 1)
    strips_tif("strips_deflate.tif", 8)
    lzw = bytearray((DIR / "strips.tif").read_bytes())
    (DIR / "mm.tif").write_bytes(b"MM" + bytes(lzw[2:]))
    # the same file with compression 5 (LZW): patch tag 259's inline value
    ifd = struct.unpack_from("<I", lzw, 4)[0]
    for k in range(struct.unpack_from("<H", lzw, ifd)[0]):
        e = ifd + 2 + 12 * k
        if struct.unpack_from("<H", lzw, e)[0] == 259:
            struct.pack_into("<H", lzw, e + 8, 5)
    (DIR / "lzw.tif").write_bytes(bytes(lzw))
    print(f"wrote {DIR}")


if __name__ == "__main__":
    main()
