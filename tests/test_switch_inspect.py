# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import pytest  # noqa: E402
import switch_inspect as si  # noqa: E402


def lz4_literals(raw: bytes) -> bytes:
    """A valid LZ4 block holding only literals."""
    n = len(raw)
    out = bytearray()
    if n < 15:
        out.append(n << 4)
    else:
        out.append(15 << 4)
        r = n - 15
        while r >= 255:
            out.append(255)
            r -= 255
        out.append(r)
    return bytes(out) + raw


def lz4_with_match() -> tuple:
    raw = b"abcd" + b"abcdabcdabcd" + b"xy"
    # literals "abcd", match offset 4 length 12, then last literals "xy"
    block = bytes([(4 << 4) | (12 - 4)]) + b"abcd" + struct.pack("<H", 4) + bytes([2 << 4]) + b"xy"
    return raw, block


def make_nso(segments, compress=(True, True, False), bad_hash=False) -> bytes:
    header = bytearray(0x100)
    header[0:4] = b"NSO0"
    flags = 0
    bodies = []
    for k, seg in enumerate(segments):
        if compress[k]:
            flags |= 1 << k
        flags |= 1 << (3 + k)
        bodies.append(lz4_literals(seg) if compress[k] else seg)
    struct.pack_into("<III", header, 4, 0, 0, flags)
    off = 0x100
    mem = 0
    for k, seg in enumerate(segments):
        struct.pack_into("<III", header, 0x10 + 0x10 * k, off, mem, len(seg))
        struct.pack_into("<I", header, 0x60 + 4 * k, len(bodies[k]))
        digest = hashlib.sha256(seg).digest()
        if bad_hash and k == 1:
            digest = bytes(32)
        header[0xa0 + 32 * k:0xa0 + 32 * (k + 1)] = digest
        off += len(bodies[k])
        mem += (len(seg) + 0xfff) & ~0xfff
    struct.pack_into("<I", header, 0x3c, 0x2000)
    header[0x40:0x60] = bytes(range(32))
    return bytes(header) + b"".join(bodies)


def test_lz4_literals_and_match():
    raw = bytes(range(200)) * 2
    assert si.lz4_block_decompress(lz4_literals(raw), len(raw)) == raw
    raw2, block = lz4_with_match()
    assert si.lz4_block_decompress(block, len(raw2)) == raw2
    with pytest.raises(si.SwitchError):
        si.lz4_block_decompress(block, len(raw2) + 1)


def test_nso_segments_hash_and_mod0():
    text = b"\x00\x00\x00\x14" + struct.pack("<I", 0x10) + bytes(8) + b"MOD0" + bytes(12)
    nso = si.parse_nso(make_nso([text, b"ro" * 100, b"data" * 8]))
    assert [s["name"] for s in nso["segments"]] == ["text", "rodata", "data"]
    assert nso["segments"][0]["data"] == text and nso["segments"][0]["compressed"] and not nso["segments"][2]["compressed"]
    assert all(s["hash_ok"] for s in nso["segments"])
    assert nso["mod0_offset"] == 0x10 and nso["bss_size"] == 0x2000 and nso["build_id"] == bytes(range(32)).hex()


def test_bad_hash_and_containers_are_refused():
    with pytest.raises(si.SwitchError, match="SHA-256"):
        si.parse_nso(make_nso([b"t" * 20, b"r" * 20, b"d" * 20], bad_hash=True))
    with pytest.raises(si.SwitchError, match="encrypted"):
        si.parse_nso(b"NCA3" + bytes(0x400))
    with pytest.raises(si.SwitchError, match="encrypted"):
        si.parse_nso(b"PFS0" + bytes(0x400))
    with pytest.raises(si.SwitchError, match="NSO"):
        si.parse_nso(b"hello" * 100)


def test_npdm_services():
    services = [b"fs:", b"hid", b"nvdrv:a"]
    sac = b"".join(bytes([len(s) - 1]) + s for s in services)
    aci = bytearray(0x40)
    aci[0:4] = b"ACI0"
    struct.pack_into("<Q", aci, 0x10, 0x0100123456780000)
    struct.pack_into("<II", aci, 0x28, 0x40, len(sac))
    aci += sac
    meta = bytearray(0x80)
    meta[0:4] = b"META"
    meta[0x0c] = 1
    meta[0x0e], meta[0x0f] = 44, 3
    struct.pack_into("<II", meta, 0x20, 1, 0x100000)
    meta[0x28:0x28 + 4] = b"Game"
    struct.pack_into("<II", meta, 0x70, 0x80, len(aci))
    r = si.parse_npdm(bytes(meta) + bytes(aci))
    assert r["name"] == "Game" and r["title_id"] == "0100123456780000" and r["is_64bit"]
    assert r["main_thread_priority"] == 44 and r["main_thread_core"] == 3 and r["main_thread_stack"] == 0x100000
    assert r["services"] == ["fs:", "hid", "nvdrv:a"]
