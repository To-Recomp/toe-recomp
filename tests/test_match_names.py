# SPDX-License-Identifier: GPL-3.0-or-later
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import match_names as mn  # noqa: E402
import pytest  # noqa: E402


def fn(size=100, strings=(), blobs=(), consts=(), imms=(), calls=(), named=True):
    return dict(addr=0, size=size, strings=set(strings), blobs=set(blobs), consts=set(consts), imms=set(imms), calls=list(calls), named=named)


def test_read_cstr_needs_a_string_start():
    img = mn.Image()
    img.add(0x1000, b"\0hello world\0ab\0")
    assert img.read_cstr(0x1001) == "hello world"
    assert img.read_cstr(0x1003) is None  # middle of a string
    assert img.read_cstr(0x100d) is None  # too short


def test_blob_ignores_fill():
    img = mn.Image()
    img.add(0, bytes(64) + bytes(range(1, 33)))
    assert img.blob(0) is None
    assert img.blob(64) == bytes(range(1, 25))


def test_seed_needs_one_function_on_each_side():
    psp = {"p1": fn(strings=["only here"]), "p2": fn(strings=["shared"]), "p3": fn(strings=["shared"])}
    sw = {"a": fn(strings=["only here"]), "b": fn(strings=["shared"])}
    pairs = mn.seeds(psp, sw)
    assert pairs == {"p1": ("a", ["string 'only here'"])}


def test_seed_conflict_drops_the_function():
    psp = {"p": fn(strings=["x one", "y two"])}
    sw = {"a": fn(strings=["x one"]), "b": fn(strings=["y two"])}
    assert mn.seeds(psp, sw) == {}


def test_two_functions_cannot_claim_the_same_symbol():
    psp = {"p": fn(blobs=[b"1" * 24]), "q": fn(blobs=[b"2" * 24])}
    sw = {"a": fn(blobs=[b"1" * 24, b"2" * 24])}
    assert mn.seeds(psp, sw) == {}


def test_propagation_through_a_shared_callee_pair():
    psp = {"p": fn(calls=["pc"]), "pc": fn(size=40)}
    sw = {"s": fn(size=400, calls=["sc"]), "sc": fn(size=160)}
    pairs = mn.propagate(psp, sw, {"p": ("s", ["string"])})
    assert pairs["pc"][0] == "sc"


def test_propagation_refuses_implausible_size():
    psp = {"p": fn(calls=["pc"]), "pc": fn(size=2)}
    sw = {"s": fn(calls=["sc"]), "sc": fn(size=40000)}
    assert "pc" not in mn.propagate(psp, sw, {"p": ("s", ["string"])})


def test_profile_pairs_a_distinctive_immediate_set():
    psp = {"p": fn(imms=[0x1234, 0x2345, 0x3456, 0x4567]), "other": fn(imms=[0x11, 0x12, 0x13, 0x14])}
    sw = {"s": fn(size=400, imms=[0x1234, 0x2345, 0x3456, 0x4567]), "t": fn(size=400, imms=[0x21, 0x22, 0x23, 0x24])}
    out = mn.profile_matches(psp, sw, {})
    assert out["p"][0] == "s" and "other" not in out


def test_psx_exe_loads_at_its_header_address(tmp_path):
    import struct
    exe = bytearray(0x800 + 64)
    exe[:8] = b"PS-X EXE"
    struct.pack_into("<II", exe, 0x18, 0x80010000, 64)
    exe[0x800:0x800 + 12] = b"\0hello world"
    (tmp_path / "SLPS_000.00").write_bytes(exe)
    img = mn.load_psx_image(tmp_path / "SLPS_000.00")
    assert img.read_cstr(0x80010001) == "hello world"
    with pytest.raises(SystemExit):
        (tmp_path / "bad").write_bytes(b"\0" * 0x900)
        mn.load_psx_image(tmp_path / "bad")


def test_size_ok_counts_instructions_when_given():
    assert mn.size_ok(fn(size=100), dict(fn(size=400), insns=100))  # generated lines on both sides
    assert not mn.size_ok(fn(size=100), fn(size=4000))  # Switch bytes: 1000 instructions


def test_read_names_and_rank(tmp_path):
    t = tmp_path / "n.tsv"
    t.write_text("address\tswitch_symbol\tconfidence\tfunction\tevidence\n0x08804418\trandomMT\tlikely\tf_08804418\timmediates 0.35\n")
    assert mn.read_names(t) == {"f_08804418": ("randomMT", "likely")}
    assert max("certain", "likely", key=mn.RANK.get) == "likely"  # the weaker of two pairings
