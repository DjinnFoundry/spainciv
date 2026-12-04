"""pipeline/core/lzw.py, TIFF's LZW: streams written by the encoder of tests/make_tiff_fixture.py (libtiff's rules)
decode to their input across the code widths, ClearCodes and KwKwK codes; a stream may end without EndOfInformation;
a code past the table is refused. tests/test_tiff.py reads a file libtiff compressed."""

import random
import sys
import unittest
from pathlib import Path

from pipeline.core import lzw

sys.path.insert(0, str(Path(__file__).parent))
from make_tiff_fixture import lzw_encode  # noqa: E402  (the fixtures' encoder)


def noise(n: int, seed: int) -> bytes:
    rng = random.Random(seed)
    return bytes(rng.randrange(256) for _ in range(n))


def codes(stream: bytes) -> list[tuple[int, int]]:
    """(code, width) of each code of a stream, read with the decoder's width rule, up to EndOfInformation."""
    out, pos, width, size, prev = [], 0, 9, 258, False
    total = len(stream) * 8
    while pos + width <= total:
        code = int.from_bytes(stream, "big") >> (total - pos - width) & ((1 << width) - 1)
        out.append((code, width))
        pos += width
        if code == 257:
            break
        if code == 256:
            width, size, prev = 9, 258, False
            continue
        size += prev
        prev = True
        if size + 1 >= 1 << width and width < 12:
            width += 1
    return out


class LzwTest(unittest.TestCase):
    def roundtrip(self, data: bytes, **kw) -> bytes:
        stream = lzw_encode(data, **kw)
        self.assertEqual(lzw.decompress(stream), data)
        return stream

    def test_round_trips(self):
        rng = random.Random(5)
        cases = {"empty": b"", "one byte": b"\x07", "text": b"TOBEORNOTTOBEORTOBEORNOT#" * 3,
                 "noise": noise(20000, 5),
                 "few symbols": bytes(rng.choice(b"\x00\x01\x02\xff") for _ in range(30000))}
        for name, data in cases.items():
            with self.subTest(name):
                self.roundtrip(data)

    def test_the_width_grows_at_511_1023_and_2047_entries(self):
        # Every code of noise adds an entry, so the n-th code after the ClearCode is read with the table at 256 + n
        # entries: 9 bits up to the 254th code, then 10, 11 from the 766th and 12 from the 1790th.
        stream = self.roundtrip(noise(6000, 1))
        got = codes(stream)[1:]
        widths = [w for _, w in got]
        self.assertEqual([widths.index(w) + 1 for w in (10, 11, 12)], [255, 767, 1791])
        clear = got.index((256, 12))  # the table filled up and was cleared ...
        self.assertEqual(got[clear + 1][1], 9)  # ... and the next code is back to 9 bits

    def test_a_clear_code_starts_a_fresh_table(self):
        data = noise(2000, 2)
        stream = self.roundtrip(data, clear_after=300)
        self.assertGreaterEqual([c for c, _ in codes(stream)].count(256), 7)

    def test_kwkwk_codes(self):
        # «aaaa…»: each new code is the one the decoder is about to add
        stream = self.roundtrip(b"a" * 1000)
        self.assertTrue(any(c == 258 + k - 1 for k, (c, _) in enumerate(codes(stream)[2:], 1)))

    def test_a_stream_without_end_of_information(self):
        data = b"ABRACADABRA" * 20
        stream = lzw_encode(data)
        cut = sum(w for _, w in codes(stream)[:-1])  # every bit up to EndOfInformation
        self.assertEqual(lzw.decompress((int.from_bytes(stream, "big") >> (len(stream) * 8 - cut) << (-cut % 8))
                                        .to_bytes(-(-cut // 8), "big")), data)

    def test_a_code_past_the_table_is_refused(self):
        # ClearCode, «A» (65), then 260: the table holds 258 entries, so only 258 (KwKwK) could come next
        bad = ((256 << 18) | (65 << 9) | 260) << 5
        with self.assertRaisesRegex(ValueError, "code 260 past the table of 258"):
            lzw.decompress(bad.to_bytes(4, "big"))
        first = ((256 << 9) | 258) << 6  # a first code after ClearCode that is not a byte
        with self.assertRaisesRegex(ValueError, "code 258"):
            lzw.decompress(first.to_bytes(3, "big"))


if __name__ == "__main__":
    unittest.main()
