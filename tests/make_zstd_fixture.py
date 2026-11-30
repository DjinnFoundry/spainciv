"""Regenerate tests/fixtures/zstd/, the frames tests/test_zstd.py decodes with pipeline/core/zstd.py.

    uv run python tests/make_zstd_fixture.py

Each input is made here from a fixed seed and compressed with the `zstd` command-line tool (1.5.7 wrote the committed
files); `cases.json` keeps, per file, the sha256 and size of the input, so the test needs neither the inputs nor the
tool. The inputs cover what the decoder must read: text (Huffman literals, FSE sequences, repeat offsets), random bytes
(raw blocks), long runs (RLE blocks), a byte-shuffled float tile like the Global Wind Atlas's (predictor 3), input above
128 KB (several blocks), levels 1 to 19, frames with and without a content checksum, a skippable frame, and two inputs
the decoder must refuse: a frame that names a dictionary and a truncated frame. Only rerun this on purpose.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import struct
import subprocess
from pathlib import Path

DIR = Path(__file__).parent / "fixtures" / "zstd"
WORDS = ("viento sol potencia parque eólico planta solar hidráulica biomasa provincia hexágono media anual "
         "irradiación megavatios Tarifa Zaragoza Fuerteventura Almería cierzo levante poniente").split()


def text(n: int, seed: int) -> bytes:
    rnd = random.Random(seed)
    out = []
    size = 0
    while size < n:
        line = " ".join(rnd.choice(WORDS) for _ in range(rnd.randint(4, 14))) + f" {rnd.randint(0, 99999)}.\n"
        out.append(line)
        size += len(line.encode())
    return "".join(out).encode()[:n]


def floats(width: int, height: int, seed: int) -> bytes:
    """A smooth float32 field shuffled as TIFF predictor 3 stores it: per row the 4 byte planes (most significant
    first), then each byte minus the one before it."""
    rnd = random.Random(seed)
    phase = rnd.random() * 6
    out = bytearray()
    for y in range(height):
        row = [5 + 3 * math.sin(phase + x / 37) * math.cos(y / 23) + rnd.random() * 0.01 for x in range(width)]
        be = struct.pack(f">{width}f", *row)
        planes = bytes(be[k::4][i] for k in range(4) for i in range(width))
        prev = 0
        for b in planes:
            out.append((b - prev) & 255)
            prev = b
    return bytes(out)


def one_literal(seed: int) -> bytes:
    """Random bytes, then 3,000 copies of 12 of them, each after a 'z': at high levels a block's literals are all 'z'
    (RLE literals) and its sequences share codes (RLE and repeated tables)."""
    common = random.Random(seed).randbytes(4000)
    return common + b"".join(b"z" + common[(i * 37) % 3900:(i * 37) % 3900 + 12] for i in range(3000))


INPUTS = {
    "text": lambda: text(60_000, 1),
    "text_big": lambda: text(300_000, 2),  # above 128 KB: several compressed blocks
    "random": lambda: random.Random(3).randbytes(20_000),  # incompressible: raw blocks
    "runs": lambda: b"a" * (3 * 128 * 1024) + bytes(range(256)) * 4,  # one byte over whole blocks: RLE blocks
    "short": lambda: text(300, 9),  # one Huffman stream, predefined tables
    "one_literal": lambda: one_literal(5),
    "floats": lambda: floats(160, 96, 4),
}
# (file, input, zstd arguments)
FRAMES = [
    *((f"text_l{lv}.zst", "text", [f"-{lv}"]) for lv in (1, 3, 9)),
    ("text_l19.zst", "text", ["-19"]),
    ("text_big_l3.zst", "text_big", ["-3"]),
    ("text_big_l19_nocheck.zst", "text_big", ["-19", "--no-check"]),
    ("random_l3.zst", "random", ["-3"]),
    ("runs_l3.zst", "runs", ["-3"]),
    ("floats_l3.zst", "floats", ["-3"]),
    ("short_l3.zst", "short", ["-3"]),
    ("one_literal_l19.zst", "one_literal", ["-19"]),
    ("floats_l19_nocheck.zst", "floats", ["-19", "--no-check"]),
]


def compress(data: bytes, args: list[str]) -> bytes:
    return subprocess.run(["zstd", "-q", "-c", *args], input=data, capture_output=True, check=True).stdout


def main() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    data = {k: f() for k, f in INPUTS.items()}
    cases = {}
    for name, src, args in FRAMES:
        (DIR / name).write_bytes(compress(data[src], args))
        cases[name] = {"input": src, "args": args, "sha256": hashlib.sha256(data[src]).hexdigest(), "size": len(data[src])}
    # A skippable frame (magic 0x184D2A5?) in front of a normal one: it gives nothing.
    skip = struct.pack("<II", 0x184D2A53, 5) + b"skip!" + compress(data["text"], ["-3"])
    (DIR / "skippable.zst").write_bytes(skip)
    cases["skippable.zst"] = {"input": "text", "args": ["skippable frame first"],
                              "sha256": hashlib.sha256(data["text"]).hexdigest(), "size": len(data["text"])}
    # Refused: a frame whose header names dictionary 7 (one raw last block, "hi"), and a frame cut short.
    (DIR / "dictionary.zst").write_bytes(struct.pack("<I", 0xFD2FB528) + bytes([0b00000001, 0x58, 7])
                                         + (1 | 0 << 1 | 2 << 3).to_bytes(3, "little") + b"hi")
    whole = compress(data["text"], ["-3"])
    (DIR / "truncated.zst").write_bytes(whole[:len(whole) // 2])
    cases["dictionary.zst"] = {"refused": "dictionary"}
    cases["truncated.zst"] = {"refused": "truncated"}
    (DIR / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {len(cases)} files to {DIR}")


if __name__ == "__main__":
    main()
