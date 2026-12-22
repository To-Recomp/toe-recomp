#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads the ZARC archives of the Switch Remastered (`Data/StreamingAssets/Archive/DATA.zarc`).

  tools/zarc.py list DATA.zarc [--names NAMES.txt]
  tools/zarc.py extract DATA.zarc OUTDIR [--names NAMES.txt] [--only HASH_OR_PATH ...]
  tools/zarc.py hash PATH

The format was read from the game plugin's own `ZArchive*` / `ZArcFsArchive` code (nothing is encrypted; blocks are LZMA):
  header (0x28 bytes, big endian u32): "ZARC", version 2, header size (whole table), content record size (0x18), content count,
                                       ?, ?, block size (0x10000), data alignment (0x80), ?
  contents (count x 0x18, sorted by hash): hash u64 | size u40 | mtime u32 | first block index u24 | data offset u32 (in alignment units)
  block table: one big-endian u16 per block, the stored size of that block (0 = a whole block); a block stored smaller than its
               uncompressed length is an LZMA stream with the 13-byte `.lzma` header, otherwise it is raw.
  A content's data is at offset*alignment, its blocks follow one another.
The archive holds hashes, not names: hash = (CRC32(poly 0x10215681) << 32) | CRC32(poly 0x56811021) of the path (reflected, init and
final xor 0xffffffff). Names come from a text file of one path per line (--names); a path not in the list is written as `<hash>.bin`.
Needs only python3. Nothing here is specific to a title beyond that header.
"""
import argparse
import lzma
import struct
import sys
from pathlib import Path

POLY_A = 0x10215681
POLY_B = ((POLY_A >> 16) | (POLY_A << 16)) & 0xffffffff


def _table(poly):
    t = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (poly if c & 1 else 0)
        t.append(c)
    return t


_TA, _TB = _table(POLY_A), _table(POLY_B)


def path_hash(path):
    a = b = 0xffffffff
    for ch in path.encode():
        a = (a >> 8) ^ _TA[(a ^ ch) & 0xff]
        b = (b >> 8) ^ _TB[(b ^ ch) & 0xff]
    return ((~a & 0xffffffff) << 32) | (~b & 0xffffffff)


class Content:
    __slots__ = ("hash", "size", "mtime", "block", "offset")

    def __init__(self, hash_, size, mtime, block, offset):
        self.hash, self.size, self.mtime, self.block, self.offset = hash_, size, mtime, block, offset


class Zarc:
    def __init__(self, path):
        self.f = open(path, "rb")
        h = self.f.read(0x28)
        if len(h) < 0x28 or h[:4] != b"ZARC":
            raise ValueError("%s: not a ZARC archive" % path)
        (_m, self.version, self.header_size, rec, self.count, _a, _b, self.block_size, self.align, _c) = struct.unpack(">10I", h)
        if self.version != 2 or rec != 0x18:
            raise ValueError("unsupported ZARC (version %d, record size %d)" % (self.version, rec))
        body = self.f.read(self.header_size - 0x28)
        self.contents = []
        for i in range(self.count):
            e = body[i * rec:(i + 1) * rec]
            self.contents.append(Content(int.from_bytes(e[0:8], "big"), int.from_bytes(e[8:13], "big"), int.from_bytes(e[13:17], "big"),
                                         int.from_bytes(e[17:20], "big"), int.from_bytes(e[20:24], "big")))
        self.sizes = body[self.count * rec:]  # u16 per block
        self.by_hash = {c.hash: c for c in self.contents}

    def blocks(self, c):
        n = (c.size + self.block_size - 1) // self.block_size
        for i in range(n):
            j = (c.block + i) * 2
            s = struct.unpack(">H", self.sizes[j:j + 2])[0] or self.block_size
            yield i, s

    def read(self, c):
        out = bytearray()
        self.f.seek(c.offset * self.align)
        for i, stored in self.blocks(c):
            want = min(self.block_size, c.size - i * self.block_size)
            stored = min(stored, want)  # a short last block stored whole is as long as its data
            raw = self.f.read(stored)
            if stored < want:
                raw = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(raw, max_length=want)
            if len(raw) != want:
                raise ValueError("block %d of %016x: %d bytes, expected %d" % (i, c.hash, len(raw), want))
            out += raw
        return bytes(out)


def load_names(path):
    names = {}
    if path:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if line:
                names[path_hash(line)] = line
    return names


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("list", "extract"):
        p = sub.add_parser(n)
        p.add_argument("archive")
        p.add_argument("--names")
        if n == "extract":
            p.add_argument("out")
            p.add_argument("--only", nargs="*", help="hashes (hex) or paths to extract")
    sub.add_parser("hash").add_argument("path")
    a = ap.parse_args(argv[1:])
    if a.cmd == "hash":
        print("%016x" % path_hash(a.path))
        return 0
    z = Zarc(a.archive)
    names = load_names(a.names)
    if a.cmd == "list":
        for c in z.contents:
            print("%016x %10d %s" % (c.hash, c.size, names.get(c.hash, "")))
        print("%d contents, %d named" % (z.count, sum(1 for c in z.contents if c.hash in names)), file=sys.stderr)
        return 0
    want = None
    if a.only:
        want = set()
        for o in a.only:
            try:
                want.add(int(o, 16) if len(o) == 16 else path_hash(o))
            except ValueError:
                want.add(path_hash(o))
    out = Path(a.out)
    n = 0
    for c in z.contents:
        if want is not None and c.hash not in want:
            continue
        name = names.get(c.hash, "%016x.bin" % c.hash)
        dst = out / name
        if out.resolve() not in dst.resolve().parents:
            raise SystemExit("refusing to write outside %s: %s" % (out, name))
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(z.read(c))
        n += 1
    print("%d files written" % n, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
