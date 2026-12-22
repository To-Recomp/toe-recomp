# SPDX-License-Identifier: GPL-3.0-or-later
import lzma
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import pytest  # noqa: E402
import zarc  # noqa: E402

BS = 16
ALIGN = 0x80


def build(files):
    """A ZARC with block size 16: files = {path: bytes}."""
    recs, sizes, blobs = [], bytearray(), []
    first_block = 0
    entries = sorted(((zarc.path_hash(p), d) for p, d in files.items()))
    data_start = 0
    layout = []
    for h, d in entries:
        stored = bytearray()
        n = (len(d) + BS - 1) // BS
        for i in range(n):
            blk = d[i * BS:(i + 1) * BS]
            comp = lzma.compress(blk, format=lzma.FORMAT_ALONE)
            if len(comp) < len(blk):
                s, payload = len(comp), comp
            else:
                s, payload = len(blk), blk  # raw
            sizes += struct.pack(">H", 0 if s == BS else s)
            stored += payload
        layout.append((h, d, first_block, bytes(stored)))
        first_block += n
    count = len(entries)
    header_size = 0x28 + count * 0x18 + len(sizes)
    off = (header_size + ALIGN - 1) // ALIGN * ALIGN
    body = bytearray()
    for h, d, fb, stored in layout:
        assert off % ALIGN == 0
        recs.append(h.to_bytes(8, "big") + len(d).to_bytes(5, "big") + (0).to_bytes(4, "big") + fb.to_bytes(3, "big") + (off // ALIGN).to_bytes(4, "big"))
        body += stored
        pad = (-len(stored)) % ALIGN
        body += bytes(pad)
        off += len(stored) + pad
    head = struct.pack(">4sIIIIIIIII", b"ZARC", 2, header_size, 0x18, count, 0, 1, BS, ALIGN, 1)
    table = bytes(head) + b"".join(recs) + bytes(sizes)
    table += bytes((-len(table)) % ALIGN)
    return table + bytes(body)


def test_hash_matches_the_archive_of_the_game():
    # a path the game stores in its DATA.zarc: its hash was read from the archive's own table
    assert zarc.path_hash("border/tips/tips_list.dat") == 0xff31cbf4a2d5433a


def test_round_trip_compressed_raw_and_short_blocks(tmp_path):
    files = {
        "a/zeros.bin": bytes(100),  # compresses
        "a/noise.bin": bytes((i * 167 + 13) % 251 for i in range(37)),  # raw blocks, short last block
        "b/exact.bin": b"0123456789abcdef" * 2,
    }
    p = tmp_path / "t.zarc"
    p.write_bytes(build(files))
    z = zarc.Zarc(p)
    assert z.count == 3
    for path, data in files.items():
        assert z.read(z.by_hash[zarc.path_hash(path)]) == data


def test_extract_refuses_to_leave_the_folder(tmp_path):
    p = tmp_path / "t.zarc"
    p.write_bytes(build({"x/y.bin": b"hello"}))
    names = tmp_path / "n.txt"
    names.write_text("../../escape.bin\n")
    (tmp_path / "n2.txt").write_text("x/y.bin\n")
    assert zarc.main(["zarc", "extract", str(p), str(tmp_path / "out"), "--names", str(tmp_path / "n2.txt")]) == 0
    assert (tmp_path / "out" / "x" / "y.bin").read_bytes() == b"hello"
    p2 = tmp_path / "t2.zarc"
    p2.write_bytes(build({"../../escape.bin": b"x"}))
    with pytest.raises(SystemExit):
        zarc.main(["zarc", "extract", str(p2), str(tmp_path / "out2"), "--names", str(names)])


def test_rejects_other_files(tmp_path):
    p = tmp_path / "x"
    p.write_bytes(b"NOPE" + bytes(100))
    with pytest.raises(ValueError):
        zarc.Zarc(p)
