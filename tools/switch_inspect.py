#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads the already decrypted, already extracted program of a Switch title: the files of its `exefs` folder.

  tools/switch_inspect.py [--symbols] <exefs-dir | main | main.npdm | plugin.nro>

No decryption is done or possible here: NCA/PFS0 containers are refused with a message. The player produces the plain folders with
third-party tools on their own machine (docs/switch.md). What is read: the NSO segments (LZ4 block decompression, SHA-256 of each segment
checked against the header), the build id, the MOD0 offset, and the `main.npdm` metadata with the services the program may open
(that list is the scope of the HLE a port needs). `.nro` files (the plugins of a RomFS, e.g. Plugins/GameNative.nro) are read the same way;
`--symbols` lists the function and data symbols a module exports (its dynamic symbol table, reached through MOD0).
"""
import hashlib
import struct
import sys
from pathlib import Path


class SwitchError(Exception):
    pass


def lz4_block_decompress(src: bytes, size: int) -> bytes:
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        token = src[i]
        i += 1
        lit = token >> 4
        if lit == 15:
            while True:
                b = src[i]
                i += 1
                lit += b
                if b != 255:
                    break
        out += src[i:i + lit]
        i += lit
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off == 0 or off > len(out):
            raise SwitchError("LZ4 block: bad match offset")
        ml = token & 15
        if ml == 15:
            while True:
                b = src[i]
                i += 1
                ml += b
                if b != 255:
                    break
        ml += 4
        for _ in range(ml):
            out.append(out[-off])
    if len(out) != size:
        raise SwitchError("LZ4 block: decompressed %d bytes, header says %d" % (len(out), size))
    return bytes(out)


def parse_nso(data: bytes) -> dict:
    if data[:4] in (b"NCA3", b"NCA2") or data[:4] == b"PFS0":
        raise SwitchError("this is an encrypted/packed container, not an extracted NSO: extract and decrypt it with third-party tools first")
    if len(data) < 0x100 or data[:4] != b"NSO0":
        raise SwitchError("not an NSO (magic %r)" % data[:4])
    version, _res, flags = struct.unpack_from("<III", data, 4)
    segs = []
    names = ("text", "rodata", "data")
    comp_sizes = struct.unpack_from("<III", data, 0x60)
    hashes = [data[0xa0 + 32 * k:0xa0 + 32 * (k + 1)] for k in range(3)]
    for k, name in enumerate(names):
        file_off, mem_off, size = struct.unpack_from("<III", data, 0x10 + 0x10 * k)
        compressed = bool(flags & (1 << k))
        check_hash = bool(flags & (1 << (3 + k)))
        raw = data[file_off:file_off + (comp_sizes[k] if compressed else size)]
        if len(raw) != (comp_sizes[k] if compressed else size):
            raise SwitchError("%s segment is cut short" % name)
        body = lz4_block_decompress(raw, size) if compressed else raw
        digest = hashlib.sha256(body).digest()
        segs.append(dict(name=name, file_offset=file_off, memory_offset=mem_off, size=size, compressed=compressed,
                         hash_checked=check_hash, hash_ok=(digest == hashes[k]), data=body))
        if check_hash and digest != hashes[k]:
            raise SwitchError("%s segment: SHA-256 does not match the header" % name)
    bss = struct.unpack_from("<I", data, 0x3c)[0]
    image = build_image(segs)
    return dict(version=version, flags=flags, build_id=data[0x40:0x60].hex(), bss_size=bss, segments=segs, mod0_offset=find_mod0(image),
                image=image)


def build_image(segs) -> bytes:
    """The memory image of a module: the segments at their memory offsets (zero between them)."""
    end = max(s["memory_offset"] + len(s["data"]) for s in segs)
    img = bytearray(end)
    for s in segs:
        img[s["memory_offset"]:s["memory_offset"] + len(s["data"])] = s["data"]
    return bytes(img)


def find_mod0(image: bytes):
    """Offset of the MOD0 header: the second word of the module, in text, points at it."""
    if len(image) >= 8:
        off = struct.unpack_from("<I", image, 4)[0]
        if off + 4 <= len(image) and image[off:off + 4] == b"MOD0":
            return off
    return None


def parse_nro(data: bytes) -> dict:
    """NRO0: a plugin with text/rodata/data laid out contiguously, file offset = memory offset."""
    if len(data) < 0x70 or data[0x10:0x14] != b"NRO0":
        raise SwitchError("not an NRO (magic %r)" % data[0x10:0x14])
    version, size, flags = struct.unpack_from("<III", data, 0x14)
    segs = []
    for k, name in enumerate(("text", "rodata", "data")):
        off, sz = struct.unpack_from("<II", data, 0x20 + 8 * k)
        if off + sz > len(data):
            raise SwitchError("%s segment is cut short" % name)
        segs.append(dict(name=name, memory_offset=off, size=sz, data=data[off:off + sz]))
    bss, = struct.unpack_from("<I", data, 0x38)
    build_id = data[0x40:0x60].hex()
    image = data[:max(s["memory_offset"] + s["size"] for s in segs)]
    return dict(version=version, flags=flags, build_id=build_id, bss_size=bss, segments=segs, mod0_offset=find_mod0(image), image=image)


def dynamic_symbols(image: bytes, mod0: int):
    """The exported/imported symbols of a module: [(name, value, size, kind, defined)] read from its dynamic section."""
    if mod0 is None:
        raise SwitchError("no MOD0 header")
    dyn_off, = struct.unpack_from("<i", image, mod0 + 4)
    pos = mod0 + dyn_off
    tags = {}
    while pos + 16 <= len(image):
        tag, val = struct.unpack_from("<QQ", image, pos)
        pos += 16
        if tag == 0:
            break
        tags.setdefault(tag, val)
    symtab, strtab, strsz = tags.get(6), tags.get(5), tags.get(10)
    syment = tags.get(11, 24)
    if symtab is None or strtab is None or syment != 24:
        raise SwitchError("no dynamic symbol table")
    if 4 in tags and tags[4] + 8 <= len(image):  # DT_HASH: nchain is the number of symbols
        nsym = struct.unpack_from("<II", image, tags[4])[1]
    elif strtab > symtab:  # the symbol table is usually right before the string table
        nsym = (strtab - symtab) // 24
    else:
        raise SwitchError("cannot size the symbol table")
    out = []
    for i in range(1, nsym):
        o = symtab + 24 * i
        if o + 24 > len(image):
            break
        name_off, info, _other, shndx, value, size = struct.unpack_from("<IBBHQQ", image, o)
        if strsz is not None and name_off >= strsz:
            continue
        end = image.find(b"\0", strtab + name_off)
        name = image[strtab + name_off:end].decode("ascii", "replace")
        out.append((name, value, size, "func" if (info & 15) == 2 else "object" if (info & 15) == 1 else "other", shndx != 0))
    return out


def parse_npdm(data: bytes) -> dict:
    if len(data) < 0x80 or data[:4] != b"META":
        raise SwitchError("not a main.npdm (magic %r)" % data[:4])
    flags, = struct.unpack_from("<B", data, 0x0c)
    prio, core = data[0x0e], data[0x0f]
    version, stack = struct.unpack_from("<II", data, 0x20)
    name = data[0x28:0x38].split(b"\0")[0].decode("ascii", "replace")
    aci_off, aci_size = struct.unpack_from("<II", data, 0x70)
    aci = data[aci_off:aci_off + aci_size]
    if aci[:4] != b"ACI0":
        raise SwitchError("main.npdm: ACI0 not found")
    title_id, = struct.unpack_from("<Q", aci, 0x10)
    sac_off, sac_size = struct.unpack_from("<II", aci, 0x20 + 8)
    sac = aci[sac_off:sac_off + sac_size]
    services = []
    i = 0
    while i < len(sac):
        h = sac[i]
        n = (h & 7) + 1
        services.append(sac[i + 1:i + 1 + n].decode("ascii", "replace"))
        i += 1 + n
    return dict(name=name, title_id="%016x" % title_id, is_64bit=bool(flags & 1), main_thread_priority=prio, main_thread_core=core,
                main_thread_stack=stack, version=version, services=services)


def print_module(f: Path, r: dict, kind: str, symbols: bool):
    print("%s: %s v%d build id %s bss 0x%x MOD0 %s" % (f.name, kind, r["version"], r["build_id"], r["bss_size"],
                                                     "none" if r["mod0_offset"] is None else "0x%x" % r["mod0_offset"]))
    for s in r["segments"]:
        extra = "%s hash %s" % ("lz4" if s["compressed"] else "raw", "ok" if s["hash_ok"] else "BAD") if "compressed" in s else ""
        print("  %-6s memory 0x%08x size 0x%x %s" % (s["name"], s["memory_offset"], s["size"], extra))
    if symbols:
        try:
            syms = dynamic_symbols(r["image"], r["mod0_offset"])
        except SwitchError as e:
            print("  symbols: %s" % e)
            return
        defined = [x for x in syms if x[4]]
        print("  symbols: %d defined, %d imported" % (len(defined), len(syms) - len(defined)))
        for name, value, size, k, _ in sorted(defined, key=lambda x: x[1]):
            print("  0x%08x %6d %-6s %s" % (value, size, k, name))


def main(argv):
    args = argv[1:]
    symbols = "--symbols" in args
    args = [a for a in args if a != "--symbols"]
    if len(args) != 1:
        print(__doc__)
        return 2
    p = Path(args[0])
    files = [p] if p.is_file() else [q for q in sorted(p.iterdir()) if q.is_file()]
    for f in files:
        data = f.read_bytes()
        try:
            if f.name.endswith(".npdm"):
                r = parse_npdm(data)
                print("%s: %s title %s %s-bit, main thread priority %d core %d stack 0x%x, %d services" % (
                    f.name, r["name"], r["title_id"], "64" if r["is_64bit"] else "32", r["main_thread_priority"], r["main_thread_core"], r["main_thread_stack"], len(r["services"])))
                print("  services: " + " ".join(sorted(r["services"])))
            elif data[:4] == b"NSO0" or f.name in ("main", "rtld") or f.name.startswith("subsdk"):
                print_module(f, parse_nso(data), "NSO", symbols)
            elif data[0x10:0x14] == b"NRO0" or f.suffix == ".nro":
                print_module(f, parse_nro(data), "NRO", symbols)
        except SwitchError as e:
            print("%s: %s" % (f.name, e))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
