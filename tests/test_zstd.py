"""pipeline/core/zstd.py on the frames of tests/fixtures/zstd (written by the zstd tool, tests/make_zstd_fixture.py):
each decodes to the input whose sha256 cases.json keeps, together they reach every block, literal and sequence mode
the decoder reads, and the refused inputs raise ValueError."""

import hashlib
import json
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from pipeline.core import zstd

DIR = Path(__file__).parent / "fixtures" / "zstd"
CASES = json.loads((DIR / "cases.json").read_text())


class ZstdTest(unittest.TestCase):
    def test_every_frame_decodes_to_its_input(self):
        for name, case in CASES.items():
            if "refused" in case:
                continue
            with self.subTest(name):
                out = zstd.decompress((DIR / name).read_bytes())
                self.assertEqual((len(out), hashlib.sha256(out).hexdigest()), (case["size"], case["sha256"]))

    def test_the_fixtures_reach_every_mode(self):
        """Literals raw, RLE, Huffman (1 and 4 streams, tree written directly or FSE-compressed) and treeless; sequence
        tables predefined, RLE, FSE and repeated; raw, RLE and compressed blocks."""
        seen = Counter()
        literals, table_for, fse_weights, frame = zstd._literals, zstd._table_for, zstd._fse_weights, zstd._frame

        def lit(block, f):
            kind, size_format = block[0] & 3, (block[0] >> 2) & 3
            seen["literals", ("raw", "rle", "huffman", "treeless")[kind],
                 1 if kind < 2 or size_format == 0 else 4] += 1
            return literals(block, f)

        def tab(kind, mode, *a):
            seen["table", ("predefined", "rle", "fse", "repeat")[mode]] += 1
            return table_for(kind, mode, *a)

        def weights(data):
            seen["weights", "fse"] += 1
            return fse_weights(data)

        def blocks(data, pos, out):
            p = pos + 1 + (0 if data[pos] & 0x20 else 1) + (0, 1, 2, 4)[data[pos] & 3]
            p += ((1 if data[pos] & 0x20 else 0), 2, 4, 8)[data[pos] >> 6]
            while True:
                h = int.from_bytes(data[p:p + 3], "little")
                seen["block", ("raw", "rle", "compressed")[(h >> 1) & 3]] += 1
                p += 3 + (1 if (h >> 1) & 3 == 1 else h >> 3)
                if h & 1:
                    break
            return frame(data, pos, out)

        with mock.patch.object(zstd, "_literals", lit), mock.patch.object(zstd, "_table_for", tab), \
                mock.patch.object(zstd, "_fse_weights", weights), mock.patch.object(zstd, "_frame", blocks):
            for name, case in CASES.items():
                if "refused" not in case:
                    zstd.decompress((DIR / name).read_bytes())
        want = {("literals", "raw", 1), ("literals", "rle", 1), ("literals", "huffman", 1), ("literals", "huffman", 4),
                ("literals", "treeless", 4), ("table", "predefined"), ("table", "rle"), ("table", "fse"),
                ("table", "repeat"), ("weights", "fse"), ("block", "raw"), ("block", "rle"), ("block", "compressed")}
        self.assertEqual(want - set(seen), set(), dict(seen))

    def test_a_frame_that_needs_a_dictionary_is_refused(self):
        with self.assertRaisesRegex(ValueError, "dictionary"):
            zstd.decompress((DIR / "dictionary.zst").read_bytes())

    def test_truncated_and_malformed_input_raise_value_error(self):
        whole = (DIR / "text_l3.zst").read_bytes()
        for bad in ((DIR / "truncated.zst").read_bytes(), whole[:-1], whole[:3], b"", b"\x00\x01\x02\x03rest",
                    bytes.fromhex("28b52ffd0058") + (1 | 3 << 1).to_bytes(3, "little")):  # a reserved block type
            with self.subTest(bad[:8]):
                with self.assertRaises(ValueError):
                    zstd.decompress(bad)

    def test_two_frames_in_a_row_concatenate(self):
        one = (DIR / "runs_l3.zst").read_bytes()
        self.assertEqual(len(zstd.decompress(one + one)), 2 * CASES["runs_l3.zst"]["size"])


if __name__ == "__main__":
    unittest.main()
