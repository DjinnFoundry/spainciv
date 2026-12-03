"""GeoTIFF rasters read with the standard library: classic TIFF and BigTIFF, little-endian.

Enough of the format for the open climate and energy rasters the pipeline reads (the Global Wind Atlas, PVGIS, on a
lon/lat grid; MITECO's renewable-energy zoning, in UTM metres):

* every image file directory (IFD), so a reader can pick one of the overviews GDAL writes after the full image
  (`levels`); masks (NewSubfileType bit 4) are skipped;
* strips and tiles; compression 1 (none), 5 (LZW, core/lzw.py), 8 (deflate, zlib) and 50000 (Zstandard,
  core/zstd.py);
* predictor 1 (none), 2 (horizontal differencing of integer samples) and 3 (floating point: the byte-wise
  differencing is undone along each row, then the 4 or 8 byte planes, most significant first, are put back
  together);
* one sample per pixel, unsigned or signed integers of 8, 16 or 32 bits and IEEE floats of 32 or 64 bits;
* GDAL_NODATA (tag 42113), ModelPixelScale (33550) and ModelTiepoint (33922). An overview has no geotags of its own:
  it covers the full image's extent, so its pixel size is the full one times width ÷ overview width (GDAL's rule),
  and an overview without GDAL_NODATA takes the full image's;
* GTRasterTypeGeoKey (1025, in the GeoKeyDirectory, 34735): with RasterPixelIsPoint the tiepoint is the centre of
  its pixel, so the edges are half a pixel further out (what GDAL does); `epsg` gives the ProjectedCSTypeGeoKey
  (3072), or else the GeographicTypeGeoKey (2048);
* sparse blocks (offset or byte count 0, GDAL's SPARSE_OK): all nodata, or 0 when the file has none (GDAL's rule).

Big-endian files ("MM") are refused, as are other compressions, predictors and sample layouts: ValueError. Nodata
pixels and NaN come back as None.

`read_window` seeks only the strips or tiles a lon/lat window needs. Used by pipeline/sources/es/global_wind_atlas.py
and pvgis_irradiacion.py; DECISIONS.md A71. `pixel_reader` reads one pixel at a time, in the raster's own grid (for
a projected raster, which read_window's lon/lat box does not fit), keeping the last blocks it decoded. Used by
pipeline/sources/es/miteco_zonificacion.py; DECISIONS.md A236.
"""

from __future__ import annotations

import math
import struct
import sys
import zlib
from collections import OrderedDict
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path

from . import lzw, zstd

TYPES = {1: ("B", 1), 2: ("s", 1), 3: ("H", 2), 4: ("I", 4), 6: ("b", 1), 7: ("B", 1), 8: ("h", 2), 9: ("i", 4),
         11: ("f", 4), 12: ("d", 8), 16: ("Q", 8), 17: ("q", 8), 18: ("Q", 8), 5: ("II", 8), 10: ("ii", 8)}
COMPRESSIONS = {1: "none", 5: "lzw", 8: "deflate", 32946: "deflate", 50000: "zstd"}
# (SampleFormat, BitsPerSample) → struct code
SAMPLES = {(1, 8): "B", (1, 16): "H", (1, 32): "I", (2, 8): "b", (2, 16): "h", (2, 32): "i", (3, 32): "f",
           (3, 64): "d"}


@dataclass
class Image:
    """One IFD: its size, layout and, for the full image, its georeferencing."""
    width: int
    height: int
    code: str  # struct code of a sample
    size: int  # bytes per sample
    compression: int
    predictor: int
    block_w: int
    block_h: int
    offsets: list[int]
    counts: list[int]
    tiled: bool
    nodata: float | None
    scale: tuple[float, float] | None
    tiepoint: tuple[float, ...] | None
    pixel_is_point: bool = False

    @property
    def across(self) -> int:
        return -(-self.width // self.block_w)


def _check_header(head: bytes) -> tuple[bool, int]:
    """(BigTIFF?, offset of the first IFD)."""
    if head[:2] == b"MM":
        raise ValueError("TIFF: big-endian files (MM) are not supported")
    if head[:2] != b"II":
        raise ValueError("TIFF: not a TIFF file")
    version = struct.unpack_from("<H", head, 2)[0]
    if version == 42:
        return False, struct.unpack_from("<I", head, 4)[0]
    if version == 43:
        if struct.unpack_from("<HH", head, 4) != (8, 0):
            raise ValueError("TIFF: unexpected BigTIFF offset size")
        return True, struct.unpack_from("<Q", head, 8)[0]
    raise ValueError(f"TIFF: unknown version {version}")


def _ifds(f) -> list[dict[int, tuple]]:
    """Every IFD's tags: {tag: values}."""
    f.seek(0)
    big, offset = _check_header(f.read(16))
    out, seen = [], set()
    count_fmt, entry_size, next_fmt = ("<Q", 20, "<Q") if big else ("<H", 12, "<I")
    inline = 8 if big else 4
    while offset and offset not in seen:
        seen.add(offset)
        f.seek(offset)
        n = struct.unpack(count_fmt, f.read(struct.calcsize(count_fmt)))[0]
        raw = f.read(n * entry_size + struct.calcsize(next_fmt))
        tags = {}
        for k in range(n):
            e = raw[k * entry_size:(k + 1) * entry_size]
            tag, typ = struct.unpack_from("<HH", e)
            count = struct.unpack_from("<Q" if big else "<I", e, 4)[0]
            if typ not in TYPES:
                continue
            code, size = TYPES[typ]
            nbytes = size * count
            if nbytes <= inline:
                data = e[4 + (8 if big else 4):][:nbytes]
            else:
                pos = struct.unpack_from("<Q" if big else "<I", e, 4 + (8 if big else 4))[0]
                here = f.tell()
                f.seek(pos)
                data = f.read(nbytes)
                f.seek(here)
            if typ == 2:
                tags[tag] = (data.rstrip(b"\0").decode("latin-1"),)
            elif typ in (5, 10):
                v = struct.unpack(f"<{count * 2}{code[0]}", data)
                tags[tag] = tuple(v[i] / v[i + 1] for i in range(0, len(v), 2))
            else:
                tags[tag] = struct.unpack(f"<{count}{code}", data)
        out.append(tags)
        offset = struct.unpack_from(next_fmt, raw, n * entry_size)[0]
    return out


def _image(tags: dict[int, tuple]) -> Image:
    width, height = tags[256][0], tags[257][0]
    if tags.get(277, (1,))[0] != 1:
        raise ValueError("TIFF: only one sample per pixel is supported")
    bits, fmt = tags.get(258, (1,))[0], tags.get(339, (1,))[0]
    if (fmt, bits) not in SAMPLES:
        raise ValueError(f"TIFF: sample format {fmt} with {bits} bits is not supported")
    compression = tags.get(259, (1,))[0]
    if compression not in COMPRESSIONS:
        raise ValueError(f"TIFF: compression {compression} is not supported")
    predictor = tags.get(317, (1,))[0]
    if predictor not in (1, 2, 3) or (predictor == 2 and fmt == 3) or (predictor == 3 and fmt != 3):
        raise ValueError(f"TIFF: predictor {predictor} is not supported for sample format {fmt}")
    tiled = 322 in tags
    if tiled:
        bw, bh, offsets, counts = tags[322][0], tags[323][0], tags[324], tags[325]
    else:
        bw, bh, offsets, counts = width, min(tags.get(278, (height,))[0], height), tags[273], tags[279]
    nodata = None
    if 42113 in tags:
        text = tags[42113][0].strip()
        nodata = float(text) if text else None
    return Image(width, height, SAMPLES[(fmt, bits)], bits // 8, compression, predictor, bw, bh, list(offsets),
                 list(counts), tiled, nodata, tags[33550][:2] if 33550 in tags else None,
                 tags[33922] if 33922 in tags else None, _geokey(tags, 1025) == 2)


def _geokey(tags: dict[int, tuple], key: int) -> int | None:
    """A short GeoKey's value from the GeoKeyDirectory (header of 4 shorts, then key, location, count, value)."""
    keys = tags.get(34735, ())
    for k in range(4, len(keys) - 3, 4):
        if keys[k] == key and keys[k + 1] == 0:
            return keys[k + 3]
    return None


def levels(path: Path) -> list[Image]:
    """The full image and its overviews, largest first (mask IFDs left out); an overview without its own nodata
    takes the full image's."""
    with open(path, "rb") as f:
        images = [_image(t) for t in _ifds(f) if not t.get(254, (0,))[0] & 4]
    for img in images[1:]:
        if img.nodata is None:
            img.nodata = images[0].nodata
    return images


def geotransform(images: list[Image], level: int) -> tuple[float, float, float, float]:
    """(west edge, north edge, pixel width, pixel height) in degrees of `images[level]`, from the full image's tags."""
    full = images[0]
    if not full.scale or not full.tiepoint:
        raise ValueError("TIFF: no ModelPixelScale or ModelTiepoint")
    i, j, _, x, y, _ = full.tiepoint[:6]
    sx, sy = full.scale
    if full.pixel_is_point:
        i, j = i + 0.5, j + 0.5
    west, north = x - i * sx, y + j * sy
    img = images[level]
    return west, north, sx * full.width / img.width, sy * full.height / img.height


def epsg(path: Path) -> int | None:
    """The EPSG code of the raster's coordinates: its ProjectedCSTypeGeoKey (3072), else its GeographicTypeGeoKey
    (2048); None without either (or a user-defined 32767)."""
    with open(path, "rb") as f:
        tags = _ifds(f)[0]
    for key in (3072, 2048):
        code = _geokey(tags, key)
        if code is not None and code != 32767:
            return code
    return None


def _inflate(img: Image, raw: bytes, rows: int) -> bytes:
    """One strip or tile's bytes, decompressed, at least `rows` rows of block width (the predictor still applied)."""
    if img.compression == 8 or img.compression == 32946:
        raw = zlib.decompress(raw)
    elif img.compression == 50000:
        raw = zstd.decompress(raw)
    elif img.compression == 5:
        raw = lzw.decompress(raw)
    if len(raw) < rows * img.block_w * img.size:
        raise ValueError("TIFF: block shorter than its rows")
    return raw


def _decode(img: Image, raw: bytes, rows: int) -> list:
    """One strip or tile's samples, `rows` rows of block width."""
    raw = _inflate(img, raw, rows)
    width, size = img.block_w, img.size
    row_bytes = width * size
    if img.predictor == 1:
        return list(struct.unpack(f"<{rows * width}{img.code}", raw[:rows * row_bytes]))
    out: list = []
    if img.predictor == 2:
        mod = 1 << (8 * size)
        signed = img.code.islower()
        unsigned_code = img.code.upper()
        for r in range(rows):
            vals = struct.unpack(f"<{width}{unsigned_code}", raw[r * row_bytes:(r + 1) * row_bytes])
            acc = [v % mod for v in accumulate(vals)]
            if signed:
                half = mod >> 1
                acc = [v - mod if v >= half else v for v in acc]
            out += acc
        return out
    mask = (255).__and__
    for r in range(rows):
        row = bytes(map(mask, accumulate(raw[r * row_bytes:(r + 1) * row_bytes])))
        be = bytearray(row_bytes)
        for k in range(size):
            be[k::size] = row[k * width:(k + 1) * width]
        out += struct.unpack(f">{width}{img.code}", be)
    return out


def read_window(path: Path, level: int, west: float, south: float, east: float, north: float) -> dict:
    """The pixels of image `level` (0 = full, 1.. = overviews) that overlap the lon/lat box, as
    {lon0: west edge of the first column, lat0: north edge of the first row, dlon and dlat: pixel width and height
    in degrees (an overview's can differ slightly: 2,450 columns over the 9,801 of the full image), width, height,
    values: row-major from the north, None for nodata and NaN}."""
    images = levels(path)
    if not 0 <= level < len(images):
        raise ValueError(f"TIFF: no level {level} (the file has {len(images)})")
    img = images[level]
    lon0, lat0, sx, sy = geotransform(images, level)
    c0 = max(0, math.floor((west - lon0) / sx))
    c1 = min(img.width, math.ceil((east - lon0) / sx))
    r0 = max(0, math.floor((lat0 - north) / sy))
    r1 = min(img.height, math.ceil((lat0 - south) / sy))
    if c1 <= c0 or r1 <= r0:
        raise ValueError("TIFF: the window is outside the raster")
    width, height = c1 - c0, r1 - r0
    values: list = [None] * (width * height)
    nodata = img.nodata
    with open(path, "rb") as f:
        for br in range(r0 // img.block_h, (r1 - 1) // img.block_h + 1):
            cols = range(c0 // img.block_w, (c1 - 1) // img.block_w + 1) if img.tiled else range(1)
            for bc in cols:
                k = br * img.across + bc if img.tiled else br
                rows = img.block_h if img.tiled else min(img.block_h, img.height - br * img.block_h)
                if not img.offsets[k] or not img.counts[k]:  # sparse
                    block = [nodata if nodata is not None else 0] * (rows * img.block_w)
                else:
                    f.seek(img.offsets[k])
                    block = _decode(img, f.read(img.counts[k]), rows)
                y0, x0 = br * img.block_h, bc * img.block_w
                for y in range(max(r0, y0), min(r1, y0 + rows)):
                    xs, xe = max(c0, x0), min(c1, x0 + img.block_w)
                    row = block[(y - y0) * img.block_w + xs - x0:(y - y0) * img.block_w + xe - x0]
                    at = (y - r0) * width + xs - c0
                    values[at:at + len(row)] = [None if v != v or v == nodata else v for v in row]
    return {"lon0": lon0 + c0 * sx, "lat0": lat0 - r0 * sy, "dlon": sx, "dlat": sy, "width": width, "height": height,
            "values": values}


class PixelReader:
    """value(col, row) of one image of a TIFF, in its own pixel grid: None outside it, for nodata and for NaN. The
    last `cache` blocks decoded stay in memory (least recently used out first), as typed arrays where the samples need
    no predictor, so a walk across the raster decodes each block about once."""

    def __init__(self, path: Path, level: int = 0, cache: int = 2000):
        images = levels(path)
        if not 0 <= level < len(images):
            raise ValueError(f"TIFF: no level {level} (the file has {len(images)})")
        self.image = images[level]
        self.transform = geotransform(images, level) if images[0].scale and images[0].tiepoint else None
        self._f = open(path, "rb")
        self._blocks: OrderedDict[int, object] = OrderedDict()
        self._cache = cache
        self._last = (-1, None)
        self.decoded = 0  # blocks decoded so far

    def _block(self, k: int, rows: int):
        img = self.image
        if not img.offsets[k] or not img.counts[k]:  # sparse
            fill = img.nodata if img.nodata is not None else 0
            return [fill] * (rows * img.block_w)
        self._f.seek(img.offsets[k])
        raw = self._f.read(img.counts[k])
        self.decoded += 1
        if img.predictor == 1 and sys.byteorder == "little":
            return memoryview(_inflate(img, raw, rows))[:rows * img.block_w * img.size].cast(img.code)
        return _decode(img, raw, rows)

    def __call__(self, col: int, row: int):
        img = self.image
        if not (0 <= col < img.width and 0 <= row < img.height):
            return None
        br, bc = row // img.block_h, col // img.block_w
        k = br * img.across + bc if img.tiled else br
        last_k, block = self._last
        if k != last_k:
            block = self._blocks.get(k)
            if block is None:
                rows = img.block_h if img.tiled else min(img.block_h, img.height - br * img.block_h)
                block = self._blocks[k] = self._block(k, rows)
                if len(self._blocks) > self._cache:
                    self._blocks.popitem(last=False)
            else:
                self._blocks.move_to_end(k)
            self._last = (k, block)
        v = block[(row - br * img.block_h) * img.block_w + col - bc * img.block_w]
        return None if v != v or v == img.nodata else v

    def close(self) -> None:
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def pixel_reader(path: Path, level: int = 0, cache: int = 2000) -> PixelReader:
    """A PixelReader of image `level`: call it with (col, row); `.transform` is geotransform's (west, north, pixel
    width, pixel height) in the raster's own units (degrees, or metres for a projected raster). Close it, or use it in
    a `with`."""
    return PixelReader(path, level, cache)
