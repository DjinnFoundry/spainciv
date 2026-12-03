"""The LZW decoder of TIFF (compression 5), in the standard library, for the GeoTIFFs some publishers write with it
(MITECO's renewable-energy zoning rasters).

TIFF 6.0, section 13: codes of 9 to 12 bits written most significant bit first; ClearCode (256) empties the table and
goes back to 9 bits; EndOfInformation (257) ends the strip or tile. The width grows one code early, as libtiff and
GDAL write it: to 10 bits once the table holds 511 entries, to 11 at 1023 and to 12 at 2047. A code one past the end
of the table is the KwKwK case (the previous string and its own first byte). A stream may end without
EndOfInformation; the bits left over, fewer than a code, are padding. A code further past the table raises
ValueError. The pre-6.0 variant, with its codes least significant bit first, is not read. DECISIONS.md A236.
"""

from __future__ import annotations

CLEAR, EOI = 256, 257
FIRST = 258  # the first code the table adds
MAX_WIDTH = 12
MAX_ENTRIES = 1 << MAX_WIDTH


def decompress(data: bytes) -> bytes:
    """The bytes an LZW strip or tile encodes."""
    total = len(data) * 8
    buf = bytes(data) + b"\0\0"  # three bytes always hold a whole code, the last one too
    out = bytearray()
    table = [bytes((i,)) for i in range(256)] + [b"", b""]
    width, mask, limit = 9, 511, 511
    pos, prev = 0, None
    while pos + width <= total:
        at = pos >> 3
        code = (int.from_bytes(buf[at:at + 3], "big") >> (24 - (pos & 7) - width)) & mask
        pos += width
        if code == CLEAR:
            del table[FIRST:]
            width, mask, limit, prev = 9, 511, 511, None
            continue
        if code == EOI:
            break
        n = len(table)
        if code < n and (code < CLEAR or prev is not None):
            entry = table[code]
            if prev is not None and n < MAX_ENTRIES:
                table.append(prev + entry[:1])
        elif code == n and prev is not None:
            entry = prev + prev[:1]
            if n < MAX_ENTRIES:
                table.append(entry)
        else:
            raise ValueError(f"LZW: code {code} past the table of {n} entries at bit {pos - width}")
        out += entry
        prev = entry
        if len(table) >= limit and width < MAX_WIDTH:
            width += 1
            mask = (1 << width) - 1
            limit = mask
    return bytes(out)
