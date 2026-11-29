"""A Zstandard decoder in the standard library (RFC 8878), for the GeoTIFFs some publishers compress with it.

Python 3.11 has no zstd module (`compression.zstd` arrives in 3.14), and the pipeline installs nothing, so this reads
the format itself: frames of raw, RLE and compressed blocks; literals raw, RLE or Huffman-coded in one or four streams,
with the Huffman weights written directly or FSE-compressed, and treeless blocks that reuse the previous table;
sequences with predefined, RLE, FSE-compressed or repeated tables and the three repeat offsets. Skippable frames are
skipped. A frame's content checksum (XXH64) is read past and not verified: the caller pins the whole file's sha256 in
the raw manifest, which is the stronger check. A frame that needs a dictionary (a non-zero Dictionary_ID) is refused,
and malformed or truncated input raises ValueError.

It is written for clarity first and speed second (the hot loops, Huffman literals and sequence execution, are
inlined): a 1 MB float tile decodes in about a second. DECISIONS.md A48.
"""

from __future__ import annotations

MAGIC = 0xFD2FB528
SKIPPABLE = 0x184D2A50  # 0x184D2A50..0x184D2A5F
MAX_BLOCK = 128 * 1024

# Literals-length and match-length codes: (baseline, extra bits), RFC 8878 3.1.1.3.2.1.1.
LL_CODES = [(i, 0) for i in range(16)] + [
    (16, 1), (18, 1), (20, 1), (22, 1), (24, 2), (28, 2), (32, 3), (40, 3), (48, 4), (64, 6), (128, 7), (256, 8),
    (512, 9), (1024, 10), (2048, 11), (4096, 12), (8192, 13), (16384, 14), (32768, 15), (65536, 16)]
ML_CODES = [(i + 3, 0) for i in range(32)] + [
    (35, 1), (37, 1), (39, 1), (41, 1), (43, 2), (47, 2), (51, 3), (59, 3), (67, 4), (83, 4), (99, 5), (131, 7),
    (259, 8), (515, 9), (1027, 10), (2051, 11), (4099, 12), (8195, 13), (16387, 14), (32771, 15), (65539, 16)]
# Predefined distributions (RFC 8878 3.1.1.3.2.2): (normalized counts, accuracy log).
LL_DEFAULT = ([4, 3, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2, 2, 3, 2, 1, 1, 1, 1, 1,
               -1, -1, -1, -1], 6)
ML_DEFAULT = ([1, 4, 3, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
               1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1], 6)
OF_DEFAULT = ([1, 1, 1, 1, 1, 1, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1], 5)
MAX_LOG = {"ll": 9, "ml": 9, "of": 8}
MAX_SYMBOL = {"ll": 35, "ml": 52, "of": 31}
HUF_MAX_BITS = 11


def decompress(data: bytes) -> bytes:
    """The concatenated content of every frame in `data` (skippable frames give nothing)."""
    data = bytes(data)
    out = bytearray()
    pos = 0
    if not data:
        raise ValueError("zstd: empty input")
    while pos < len(data):
        if len(data) - pos < 4:
            raise ValueError("zstd: truncated frame magic")
        magic = int.from_bytes(data[pos:pos + 4], "little")
        if magic & 0xFFFFFFF0 == SKIPPABLE:
            if len(data) - pos < 8:
                raise ValueError("zstd: truncated skippable frame")
            size = int.from_bytes(data[pos + 4:pos + 8], "little")
            pos += 8 + size
            if pos > len(data):
                raise ValueError("zstd: truncated skippable frame")
            continue
        if magic != MAGIC:
            raise ValueError(f"zstd: bad magic number {magic:#010x}")
        pos = _frame(data, pos + 4, out)
    return bytes(out)


# --- frames and blocks -------------------------------------------------------------------------------------------

class _Frame:
    """The state a frame's blocks share: the output so far, the repeat offsets, the last tables."""

    def __init__(self, out: bytearray):
        self.out = out
        self.start = len(out)
        self.rep = [1, 4, 8]
        self.huffman = None  # (table, max_bits) of the last Huffman-coded literals
        self.tables = {"ll": None, "ml": None, "of": None}


def _frame(data: bytes, pos: int, out: bytearray) -> int:
    if pos >= len(data):
        raise ValueError("zstd: truncated frame header")
    fhd = data[pos]
    pos += 1
    fcs_flag, single, checksum, did_flag = fhd >> 6, (fhd >> 5) & 1, (fhd >> 2) & 1, fhd & 3
    if fhd & 0x08:
        raise ValueError("zstd: reserved bit set in the frame header")
    if not single:
        pos += 1  # Window_Descriptor: the whole frame is kept in memory, so the window size does not matter
    did_size = (0, 1, 2, 4)[did_flag]
    fcs_size = (1 if single else 0, 2, 4, 8)[fcs_flag]
    if pos + did_size + fcs_size > len(data):
        raise ValueError("zstd: truncated frame header")
    if did_size and int.from_bytes(data[pos:pos + did_size], "little"):
        raise ValueError("zstd: the frame needs a dictionary, which this decoder does not support")
    pos += did_size
    content_size = None
    if fcs_size:
        content_size = int.from_bytes(data[pos:pos + fcs_size], "little") + (256 if fcs_size == 2 else 0)
        pos += fcs_size
    frame = _Frame(out)
    while True:
        if pos + 3 > len(data):
            raise ValueError("zstd: truncated block header")
        header = int.from_bytes(data[pos:pos + 3], "little")
        pos += 3
        last, kind, size = header & 1, (header >> 1) & 3, header >> 3
        if kind == 0:  # raw
            if pos + size > len(data):
                raise ValueError("zstd: truncated raw block")
            out += data[pos:pos + size]
            pos += size
        elif kind == 1:  # RLE: one byte, `size` times
            if pos >= len(data):
                raise ValueError("zstd: truncated RLE block")
            out += bytes([data[pos]]) * size
            pos += 1
        elif kind == 2:
            if size > MAX_BLOCK:
                raise ValueError("zstd: compressed block larger than 128 KB")
            if pos + size > len(data):
                raise ValueError("zstd: truncated compressed block")
            _block(data[pos:pos + size], frame)
            pos += size
        else:
            raise ValueError("zstd: reserved block type")
        if last:
            break
    if checksum:
        if pos + 4 > len(data):
            raise ValueError("zstd: truncated content checksum")
        pos += 4  # XXH64 of the content, not verified (see the module docstring)
    if content_size is not None and len(out) - frame.start != content_size:
        raise ValueError(f"zstd: frame decoded to {len(out) - frame.start} bytes, its header says {content_size}")
    return pos


def _block(block: bytes, frame: _Frame) -> None:
    literals, pos = _literals(block, frame)
    _sequences(block, pos, literals, frame)


# --- bit readers -------------------------------------------------------------------------------------------------

class _Forward:
    """Little-endian bits read forward from `data[start:]` (FSE table descriptions)."""

    def __init__(self, data: bytes, start: int):
        self.data, self.bit = data, start * 8

    def peek(self, n: int) -> int:
        b = self.bit
        chunk = self.data[b >> 3:(b + n + 7 >> 3) + 1]
        return (int.from_bytes(chunk, "little") >> (b & 7)) & ((1 << n) - 1)

    def skip(self, n: int) -> None:
        self.bit += n
        if self.bit > len(self.data) * 8:
            raise ValueError("zstd: FSE table description runs past its block")

    def byte_pos(self) -> int:
        return (self.bit + 7) >> 3


class _Backward:
    """Bits read from the end of `data` towards its start, after the final byte's padding: FSE and sequence streams.
    Bits wanted before the start read as zero and set `overflow`."""

    def __init__(self, data: bytes):
        if not data or data[-1] == 0:
            raise ValueError("zstd: bitstream without its end marker")
        self.data = data
        self.pos = len(data) * 8 - (8 - data[-1].bit_length()) - 1  # bits left to read

    def read(self, n: int) -> int:
        if n == 0:
            return 0
        pos = self.pos - n
        self.pos = pos
        if pos >= 0:
            chunk = self.data[pos >> 3:(pos + n + 7) >> 3]
            return (int.from_bytes(chunk, "little") >> (pos & 7)) & ((1 << n) - 1)
        if pos + n <= 0:
            return 0
        chunk = self.data[0:(pos + n + 7) >> 3]
        return (int.from_bytes(chunk, "little") << -pos) & ((1 << n) - 1)

    @property
    def overflow(self) -> bool:
        return self.pos < 0


# --- FSE ---------------------------------------------------------------------------------------------------------

def _read_counts(data: bytes, start: int, max_log: int, max_symbol: int) -> tuple[list[int], int, int]:
    """An FSE table description (RFC 8878 4.1.1): (normalized counts, accuracy log, position after it)."""
    bits = _Forward(data, start)
    log = bits.peek(4) + 5
    bits.skip(4)
    if log > max_log:
        raise ValueError(f"zstd: FSE accuracy log {log} above the maximum {max_log}")
    remaining = (1 << log) + 1
    threshold = 1 << log
    nbits = log + 1
    counts: list[int] = []
    previous_zero = False
    while remaining > 1:
        if previous_zero:
            while True:
                flag = bits.peek(2)
                bits.skip(2)
                counts.extend([0] * flag)
                if flag != 3:
                    break
            if len(counts) > max_symbol:
                raise ValueError("zstd: FSE table description has too many symbols")
        biggest = 2 * threshold - 1 - remaining
        low = bits.peek(nbits - 1)
        if low < biggest:
            count = low
            bits.skip(nbits - 1)
        else:
            count = bits.peek(nbits)
            if count >= threshold:
                count -= biggest
            bits.skip(nbits)
        count -= 1
        remaining -= -count if count < 0 else count
        counts.append(count)
        if len(counts) > max_symbol + 1:
            raise ValueError("zstd: FSE table description has too many symbols")
        previous_zero = count == 0
        while remaining < threshold:
            nbits -= 1
            threshold >>= 1
    if remaining != 1:
        raise ValueError("zstd: FSE counts do not add up to the table size")
    return counts, log, bits.byte_pos()


def _fse_table(counts: list[int], log: int) -> tuple[list[int], list[int], list[int]]:
    """Decoding table of a distribution: per state, (symbol, bits to read, baseline of the next state)."""
    size = 1 << log
    symbols = [0] * size
    high = size - 1
    following = [0] * len(counts)
    for s, c in enumerate(counts):
        if c == -1:
            symbols[high] = s
            high -= 1
            following[s] = 1
        else:
            following[s] = c
    step = (size >> 1) + (size >> 3) + 3
    mask = size - 1
    pos = 0
    for s, c in enumerate(counts):
        for _ in range(c if c > 0 else 0):
            symbols[pos] = s
            pos = (pos + step) & mask
            while pos > high:
                pos = (pos + step) & mask
    if pos != 0:
        raise ValueError("zstd: FSE table spread did not end where it started")
    nbits, base = [0] * size, [0] * size
    for u in range(size):
        s = symbols[u]
        x = following[s]
        following[s] += 1
        nb = log - (x.bit_length() - 1)
        nbits[u] = nb
        base[u] = (x << nb) - size
    return symbols, nbits, base


def _rle_table(symbol: int) -> tuple[list[int], list[int], list[int]]:
    return [symbol], [0], [0]


DEFAULT_TABLES = {"ll": _fse_table(*LL_DEFAULT), "ml": _fse_table(*ML_DEFAULT), "of": _fse_table(*OF_DEFAULT)}
DEFAULT_LOGS = {"ll": LL_DEFAULT[1], "ml": ML_DEFAULT[1], "of": OF_DEFAULT[1]}


# --- literals ----------------------------------------------------------------------------------------------------

def _literals(block: bytes, frame: _Frame) -> tuple[bytes, int]:
    """The literals section at the start of a compressed block: (literals, position after the section)."""
    if not block:
        raise ValueError("zstd: empty compressed block")
    b0 = block[0]
    kind, size_format = b0 & 3, (b0 >> 2) & 3
    if kind in (0, 1):
        if size_format in (0, 2):
            regenerated, pos = b0 >> 3, 1
        elif size_format == 1:
            if len(block) < 2:
                raise ValueError("zstd: truncated literals header")
            regenerated, pos = (b0 >> 4) + (block[1] << 4), 2
        else:
            if len(block) < 3:
                raise ValueError("zstd: truncated literals header")
            regenerated, pos = (b0 >> 4) + (block[1] << 4) + (block[2] << 12), 3
        if kind == 0:
            if pos + regenerated > len(block):
                raise ValueError("zstd: truncated raw literals")
            return block[pos:pos + regenerated], pos + regenerated
        if pos >= len(block):
            raise ValueError("zstd: truncated RLE literals")
        return bytes([block[pos]]) * regenerated, pos + 1
    header_size, field_bits = ((3, 10), (3, 10), (4, 14), (5, 18))[size_format]
    if len(block) < header_size:
        raise ValueError("zstd: truncated literals header")
    h = int.from_bytes(block[:header_size], "little") >> 4
    mask = (1 << field_bits) - 1
    regenerated, compressed = h & mask, (h >> field_bits) & mask
    streams = 1 if size_format == 0 else 4
    pos = header_size
    end = pos + compressed
    if end > len(block):
        raise ValueError("zstd: truncated compressed literals")
    if kind == 2:
        table, max_bits, pos = _huffman_table(block, pos, end)
        frame.huffman = (table, max_bits)
    elif frame.huffman is None:
        raise ValueError("zstd: treeless literals with no previous Huffman table")
    table, max_bits = frame.huffman
    if streams == 1:
        return _huffman_stream(block[pos:end], regenerated, table, max_bits), end
    if pos + 6 > end:
        raise ValueError("zstd: truncated jump table")
    sizes = [int.from_bytes(block[pos + 2 * k:pos + 2 * k + 2], "little") for k in range(3)]
    pos += 6
    sizes.append(end - pos - sum(sizes))
    if sizes[3] < 0:
        raise ValueError("zstd: jump table larger than the literals")
    each = (regenerated + 3) // 4
    counts = [each, each, each, regenerated - 3 * each]
    if counts[3] < 0:
        raise ValueError("zstd: bad literal stream sizes")
    parts = []
    for size, n in zip(sizes, counts):
        parts.append(_huffman_stream(block[pos:pos + size], n, table, max_bits))
        pos += size
    return b"".join(parts), end


def _huffman_table(block: bytes, pos: int, end: int) -> tuple[list[int], int, int]:
    """A Huffman tree description (RFC 8878 4.2.1): (decoding table indexed by the next `max_bits` bits, each entry
    symbol | bits << 8; max_bits; position after the description)."""
    if pos >= end:
        raise ValueError("zstd: truncated Huffman tree description")
    hb = block[pos]
    pos += 1
    if hb < 128:
        if pos + hb > end:
            raise ValueError("zstd: truncated FSE-compressed Huffman weights")
        weights = _fse_weights(block[pos:pos + hb])
        pos += hb
    else:
        n = hb - 127
        nbytes = (n + 1) // 2
        if pos + nbytes > end:
            raise ValueError("zstd: truncated Huffman weights")
        weights = []
        for b in block[pos:pos + nbytes]:
            weights += [b >> 4, b & 15]
        weights = weights[:n]
        pos += nbytes
    if len(weights) > 255:
        raise ValueError("zstd: more than 255 Huffman weights")
    total = sum(1 << (w - 1) for w in weights if w)
    if total == 0:
        raise ValueError("zstd: Huffman weights all zero")
    max_bits = total.bit_length()
    rest = (1 << max_bits) - total
    if rest & (rest - 1) or max_bits > HUF_MAX_BITS:
        raise ValueError("zstd: Huffman weights do not complete a tree")
    weights.append(rest.bit_length())
    size = 1 << max_bits
    table = [0] * size
    start = 0
    for w in range(1, max_bits + 1):
        span = 1 << (w - 1)
        bits = max_bits + 1 - w
        for s, sw in enumerate(weights):
            if sw == w:
                entry = s | bits << 8
                table[start:start + span] = [entry] * span
                start += span
    if start != size:
        raise ValueError("zstd: Huffman table not full")
    return table, max_bits, pos


def _fse_weights(data: bytes) -> list[int]:
    """Huffman weights compressed with FSE: two interleaved states over one backward stream (RFC 8878 4.2.1.2)."""
    counts, log, pos = _read_counts(data, 0, 6, 255)
    symbols, nbits, base = _fse_table(counts, log)
    bits = _Backward(data[pos:])
    s1, s2 = bits.read(log), bits.read(log)
    weights: list[int] = []
    while True:
        weights.append(symbols[s1])
        s1 = base[s1] + bits.read(nbits[s1])
        if bits.overflow:
            weights.append(symbols[s2])
            break
        weights.append(symbols[s2])
        s2 = base[s2] + bits.read(nbits[s2])
        if bits.overflow:
            weights.append(symbols[s1])
            break
        if len(weights) > 255:
            raise ValueError("zstd: more than 255 Huffman weights")
    return weights


def _huffman_stream(stream: bytes, n: int, table: list[int], max_bits: int) -> bytes:
    """`n` literals of one Huffman stream, read backward with a container of whole bytes."""
    if not stream or stream[-1] == 0:
        raise ValueError("zstd: Huffman stream without its end marker")
    out = bytearray(n)
    mask = (1 << max_bits) - 1
    byte = len(stream)  # bytes not yet loaded into the container, from the start
    cont, cbits = 0, 0
    # load, then drop the padding and the end-marker bit
    take = byte if byte < 7 else 7
    byte -= take
    cont = int.from_bytes(stream[byte:byte + take], "little")
    cbits = take * 8 - (8 - stream[-1].bit_length()) - 1
    cont &= (1 << cbits) - 1
    from_bytes = int.from_bytes
    for i in range(n):
        if cbits < max_bits and byte:
            take = byte if byte < 7 else 7
            byte -= take
            cont = ((cont & ((1 << cbits) - 1)) << (take * 8)) | from_bytes(stream[byte:byte + take], "little")
            cbits += take * 8
        if cbits >= max_bits:
            e = table[(cont >> (cbits - max_bits)) & mask]
        else:
            e = table[(cont << (max_bits - cbits)) & mask]
        out[i] = e & 0xFF
        cbits -= e >> 8
        if cbits < 0:
            raise ValueError("zstd: Huffman stream ended early")
    if cbits or byte:
        raise ValueError("zstd: Huffman stream has bits left over")
    return bytes(out)


# --- sequences ---------------------------------------------------------------------------------------------------

def _table_for(kind: str, mode: int, block: bytes, pos: int, frame: _Frame) -> tuple[tuple, int, int]:
    """(table, accuracy log, position after its description) for one of the three sequence codes."""
    if mode == 0:
        table, log = DEFAULT_TABLES[kind], DEFAULT_LOGS[kind]
    elif mode == 1:
        if pos >= len(block):
            raise ValueError("zstd: truncated RLE sequence code")
        symbol = block[pos]
        if symbol > MAX_SYMBOL[kind]:
            raise ValueError(f"zstd: {kind} code {symbol} out of range")
        table, log = _rle_table(symbol), 0
        pos += 1
    elif mode == 2:
        counts, log, pos = _read_counts(block, pos, MAX_LOG[kind], MAX_SYMBOL[kind])
        table = _fse_table(counts, log)
    else:
        if frame.tables[kind] is None:
            raise ValueError(f"zstd: repeat mode with no previous {kind} table")
        table, log = frame.tables[kind]
    frame.tables[kind] = (table, log)
    return table, log, pos


def _sequences(block: bytes, pos: int, literals: bytes, frame: _Frame) -> None:
    out = frame.out
    if pos >= len(block):
        raise ValueError("zstd: truncated sequences section")
    b0 = block[pos]
    if b0 == 0:
        if pos + 1 != len(block):
            raise ValueError("zstd: bytes after an empty sequences section")
        out += literals
        return
    if b0 < 128:
        count, pos = b0, pos + 1
    elif b0 < 255:
        if pos + 2 > len(block):
            raise ValueError("zstd: truncated sequence count")
        count, pos = ((b0 - 128) << 8) + block[pos + 1], pos + 2
    else:
        if pos + 3 > len(block):
            raise ValueError("zstd: truncated sequence count")
        count, pos = block[pos + 1] + (block[pos + 2] << 8) + 0x7F00, pos + 3
    if pos >= len(block):
        raise ValueError("zstd: truncated compression modes")
    modes = block[pos]
    pos += 1
    if modes & 3:
        raise ValueError("zstd: reserved bits set in the compression modes")
    (ll_sym, ll_nb, ll_base), ll_log, pos = _table_for("ll", modes >> 6, block, pos, frame)
    (of_sym, of_nb, of_base), of_log, pos = _table_for("of", (modes >> 4) & 3, block, pos, frame)
    (ml_sym, ml_nb, ml_base), ml_log, pos = _table_for("ml", (modes >> 2) & 3, block, pos, frame)
    bits = _Backward(block[pos:])
    read = bits.read
    ll_state, of_state, ml_state = read(ll_log), read(of_log), read(ml_log)
    rep = frame.rep
    lit = 0
    start = frame.start
    for k in range(count):
        of_code, ll_code, ml_code = of_sym[of_state], ll_sym[ll_state], ml_sym[ml_state]
        if of_code > 31:
            raise ValueError("zstd: offset code out of range")
        offset_value = (1 << of_code) + read(of_code)
        ml_baseline, ml_bits = ML_CODES[ml_code]
        match = ml_baseline + read(ml_bits)
        ll_baseline, ll_bits = LL_CODES[ll_code]
        length = ll_baseline + read(ll_bits)
        if offset_value > 3:
            offset = offset_value - 3
            rep[2], rep[1], rep[0] = rep[1], rep[0], offset
        else:
            idx = offset_value - 1 + (length == 0)
            if idx == 0:
                offset = rep[0]
            elif idx == 3:
                offset = rep[0] - 1
                rep[2], rep[1], rep[0] = rep[1], rep[0], offset
            elif idx == 1:
                offset = rep[1]
                rep[1], rep[0] = rep[0], offset
            else:
                offset = rep[2]
                rep[2], rep[1], rep[0] = rep[1], rep[0], offset
        if k + 1 < count:
            ll_state = ll_base[ll_state] + read(ll_nb[ll_state])
            ml_state = ml_base[ml_state] + read(ml_nb[ml_state])
            of_state = of_base[of_state] + read(of_nb[of_state])
        if lit + length > len(literals):
            raise ValueError("zstd: sequence asks for more literals than the block has")
        out += literals[lit:lit + length]
        lit += length
        if offset <= 0 or offset > len(out) - start:
            raise ValueError("zstd: match offset before the start of the frame")
        src = len(out) - offset
        if match <= offset:
            out += out[src:src + match]
        else:  # overlapping copy: the last `offset` bytes repeat
            chunk = out[src:]
            reps, extra = divmod(match, offset)
            out += chunk * reps + chunk[:extra]
    if bits.pos != 0:
        raise ValueError("zstd: sequence bitstream not fully consumed")
    out += literals[lit:]
