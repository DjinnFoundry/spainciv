"""Regenerate tests/fixtures/tiff/, the small GeoTIFFs tests/test_tiff.py reads with pipeline/core/tiff.py.

    uv run python tests/make_tiff_fixture.py

Written here byte by byte (TIFF 6.0, BigTIFF and the GeoTIFF tags), with the `zstd` command-line tool for the
Zstandard tiles and libtiff's `tiffcp` for one LZW file, so the test needs neither the tools nor GDAL:

* `big.tif`: like the Global Wind Atlas file. Little-endian BigTIFF, 40 × 24 float32 pixels of 0.25° from 10° W,
  45° N, in 16 × 16 tiles, Zstandard (50000) with the floating-point predictor (3), NaN where the column and row are
  both multiples of 7, GDAL_NODATA "nan"; then a 20 × 12 overview (NewSubfileType 1, no geotags), each pixel the mean
  of the 2 × 2 under it.
* `strips.tif` and `strips_deflate.tif`: like PVGIS. Classic TIFF, 12 × 10 float64 pixels of 0.5° from 20° W, 30° N,
  three rows per strip (the last strip shorter), uncompressed and deflate, −9999 in row 4, GDAL_NODATA "-9999".
* `point.tif`: `strips.tif` with a GeoKeyDirectory saying RasterPixelIsPoint (the tiepoint is a pixel's centre).
* `overview_nodata.tif`: `strips.tif` and a 6 × 5 overview of the top-left pixel of each 2 × 2, with no GDAL_NODATA
  of its own (its row 2 is −9999, from row 4 of the full image).
* `sparse.tif`: `strips.tif` with its second strip (rows 3 to 5) sparse: offset and byte count 0.
* `lzw.tif`: like MITECO's zoning. Classic TIFF, 100 × 70 uint16 pixels of 0.25° from 10° W, 45° N, in 64 × 64
  tiles, LZW (5) written by `lzw_encode` below, GDAL_NODATA "65535" (`lzw_value`). The first tile's code table grows
  past 511, 1023 and 2047 entries and fills up (a ClearCode where it reaches 4094); the second tile has a ClearCode
  after its first 300 codes; row 3 is all zeros, a run that writes KwKwK codes.
* `lzw_libtiff.tif`: `lzw.tif`'s pixels written uncompressed and then LZW-compressed by libtiff (`tiffcp -c lzw`), so
  the decoder is held to another encoder than the one here; tiffcp drops the geotags.
* `utm.tif`: 12 × 10 uint16 pixels of 25 m in UTM zone 30 (ProjectedCSTypeGeoKey 3072 = EPSG 25830), uncompressed,
  three rows per strip, from easting 400000, northing 4500000 (`utm_value`).
* `mm.tif` (big-endian) and `packbits.tif` (compression 32773): refused.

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


def lzw_value(col: int, row: int) -> int:
    if row == 3:
        return 0
    return 65535 if col % 9 == 0 and row % 5 == 0 else (col * 31 + row * 1009 + col * row * 7) % 5000


def utm_value(col: int, row: int) -> int:
    return 65535 if (col, row) == (5, 4) else col % 5 + 10 * row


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
    """images: (tags without the block offsets, blocks); the block offsets go in tag 324 (tiles) or 273 (strips). A block
    of None is sparse: offset and byte count 0."""
    data = bytearray(b"II" + (struct.pack("<HHHQ", 43, 8, 0, 0) if big else struct.pack("<HI", 42, 0)))
    first_ptr = 8 if big else 4
    prev_next = None
    for tags, blocks in images:
        offsets = []
        for b in blocks:
            offsets.append(len(data) if b is not None else 0)
            data += b or b""
        if len(data) % 2:
            data += b"\0"
        tiled = 322 in tags
        typ = LONG8 if big else LONG
        tags = {**tags, (324 if tiled else 273): (typ, offsets), (325 if tiled else 279): (typ, [len(b or b"") for b in blocks])}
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


def lzw_encode(data: bytes, clear_after: int | None = None) -> bytes:
    """TIFF's LZW (compression 5) as libtiff writes it: a ClearCode first, codes of 9 to 12 bits most significant bit
    first, the width growing one code early (at 511, 1023 and 2047 entries), a ClearCode when the table reaches 4094
    entries or after `clear_after` codes, EndOfInformation last."""
    codes: list[tuple[int, int]] = []  # (code, width)
    width = 9

    def fresh():
        return {bytes((i,)): i for i in range(256)}, 258
    table, next_code = fresh()
    codes.append((256, width))
    word, emitted = b"", 0

    def grow():
        nonlocal width
        if next_code > (1 << width) - 1 and width < 12:
            width += 1
    for b in data:
        longer = word + bytes((b,))
        if longer in table:
            word = longer
            continue
        codes.append((table[word], width))
        emitted += 1
        table[longer] = next_code
        next_code += 1
        grow()
        if next_code >= 4094 or emitted == clear_after:
            codes.append((256, width))
            (table, next_code), width, emitted = fresh(), 9, 0
        word = bytes((b,))
    if word:
        codes.append((table[word], width))
        next_code += 1  # the entry the decoder adds on reading it
        grow()
    codes.append((257, width))
    acc, bits = 0, 0
    for code, w in codes:
        acc, bits = (acc << w) | code, bits + w
    pad = -bits % 8
    return (acc << pad).to_bytes((bits + pad) // 8, "big")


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


def strip_pixel(c: int, r: int) -> float:
    return -9999.0 if r == 4 else value(c, r)


def strips_of(w: int, h: int, rows: int, pix, compression: int = 1) -> list[bytes]:
    out = []
    for y in range(0, h, rows):
        raw = struct.pack(f"<{w * min(rows, h - y)}d", *(pix(c, r) for r in range(y, min(y + rows, h)) for c in range(w)))
        out.append(zlib.compress(raw) if compression == 8 else raw)
    return out


def strip_tags(w: int, h: int, rows: int, compression: int = 1) -> dict:
    return {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [64]), 259: (SHORT, [compression]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 278: (SHORT, [rows]), 339: (SHORT, [3])}


GEO = {33550: (DOUBLE, [0.5, 0.5, 0.0]), 33922: (DOUBLE, [0, 0, 0, -20.0, 30.0, 0]), 42113: (ASCII, "-9999")}


def strips_tif(name: str, compression: int) -> None:
    write(DIR / name, False, [({**strip_tags(12, 10, 3, compression), **GEO}, strips_of(12, 10, 3, strip_pixel, compression))])


def edge_case_tifs() -> None:
    """point.tif, overview_nodata.tif and sparse.tif."""
    full = {**strip_tags(12, 10, 3), **GEO}
    # GeoKeyDirectory: version 1.1.0 with 1 key, GTRasterTypeGeoKey (1025) = RasterPixelIsPoint (2)
    write(DIR / "point.tif", False, [({**full, 34735: (SHORT, [1, 1, 0, 1, 1025, 0, 1, 2])},
                                      strips_of(12, 10, 3, strip_pixel))])
    overview = {**strip_tags(6, 5, 5), 254: (LONG, [1])}
    write(DIR / "overview_nodata.tif", False, [(full, strips_of(12, 10, 3, strip_pixel)),
                                               (overview, strips_of(6, 5, 5, lambda c, r: strip_pixel(2 * c, 2 * r)))])
    blocks = strips_of(12, 10, 3, strip_pixel)
    write(DIR / "sparse.tif", False, [(full, [blocks[0], None, *blocks[2:]])])


def lzw_tif() -> None:
    w, h, tile = 100, 70, 64
    raw = []
    for ty in range(0, h, tile):
        for tx in range(0, w, tile):
            samples = [lzw_value(tx + c, ty + r) if tx + c < w and ty + r < h else 0 for r in range(tile) for c in range(tile)]
            raw.append(struct.pack(f"<{tile * tile}H", *samples))
    tags = {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [16]), 259: (SHORT, [5]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 322: (SHORT, [tile]), 323: (SHORT, [tile]), 339: (SHORT, [1]),
            33550: (DOUBLE, [0.25, 0.25, 0.0]), 33922: (DOUBLE, [0, 0, 0, -10.0, 45.0, 0]), 42113: (ASCII, "65535")}
    write(DIR / "lzw.tif", False, [(tags, [lzw_encode(b, clear_after=300 if k == 1 else None) for k, b in enumerate(raw)])])
    plain = DIR / "lzw_plain.tif"
    write(plain, False, [({**tags, 259: (SHORT, [1])}, raw)])
    try:
        subprocess.run(["tiffcp", "-c", "lzw", str(plain), str(DIR / "lzw_libtiff.tif")], check=True)
    finally:
        plain.unlink()


def class_tif(path: Path, epsg: int, west: float, north: float, size: float, w: int, h: int, pixel, tile: int = 16) -> None:
    """A raster like MITECO's classified zoning, for tests that write their own: uint16 in tile × tile LZW tiles,
    `size` m pixels from (west, north) in UTM metres, ProjectedCSTypeGeoKey `epsg`, GDAL_NODATA 65535;
    pixel(col, row) gives each value (65535 off the image)."""
    blocks = []
    for ty in range(0, h, tile):
        for tx in range(0, w, tile):
            samples = [pixel(tx + c, ty + r) if tx + c < w and ty + r < h else 65535 for r in range(tile) for c in range(tile)]
            blocks.append(lzw_encode(struct.pack(f"<{tile * tile}H", *samples)))
    tags = {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [16]), 259: (SHORT, [5]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 322: (SHORT, [tile]), 323: (SHORT, [tile]), 339: (SHORT, [1]),
            33550: (DOUBLE, [size, size, 0.0]), 33922: (DOUBLE, [0, 0, 0, west, north, 0]),
            34735: (SHORT, [1, 1, 0, 2, 1024, 0, 1, 1, 3072, 0, 1, epsg]), 42113: (ASCII, "65535")}
    write(path, False, [(tags, blocks)])


def utm_tif() -> None:
    w, h, rows = 12, 10, 3
    strips = [struct.pack(f"<{w * min(rows, h - y)}H", *(utm_value(c, r) for r in range(y, min(y + rows, h)) for c in range(w)))
              for y in range(0, h, rows)]
    tags = {256: (SHORT, [w]), 257: (SHORT, [h]), 258: (SHORT, [16]), 259: (SHORT, [1]), 262: (SHORT, [1]),
            277: (SHORT, [1]), 278: (SHORT, [rows]), 339: (SHORT, [1]),
            33550: (DOUBLE, [25.0, 25.0, 0.0]), 33922: (DOUBLE, [0, 0, 0, 400000.0, 4500000.0, 0]),
            # GeoKeyDirectory 1.1.0, 3 keys: projected model (1024 = 1), PixelIsArea (1025 = 1), EPSG 25830 (3072)
            34735: (SHORT, [1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 25830]), 42113: (ASCII, "65535")}
    write(DIR / "utm.tif", False, [(tags, strips)])


def refused_tifs() -> None:
    """mm.tif and packbits.tif, from strips.tif."""
    raw = bytearray((DIR / "strips.tif").read_bytes())
    (DIR / "mm.tif").write_bytes(b"MM" + bytes(raw[2:]))
    # the same file with compression 32773 (PackBits): patch tag 259's inline value
    ifd = struct.unpack_from("<I", raw, 4)[0]
    for k in range(struct.unpack_from("<H", raw, ifd)[0]):
        e = ifd + 2 + 12 * k
        if struct.unpack_from("<H", raw, e)[0] == 259:
            struct.pack_into("<H", raw, e + 8, 32773)
    (DIR / "packbits.tif").write_bytes(bytes(raw))


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    big_tif()
    strips_tif("strips.tif", 1)
    strips_tif("strips_deflate.tif", 8)
    edge_case_tifs()
    lzw_tif()
    utm_tif()
    refused_tifs()
    print(f"wrote {DIR}")


if __name__ == "__main__":
    main()
