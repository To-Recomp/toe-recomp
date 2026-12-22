#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Relates the functions of the PSP or PS1 build of a game to the named functions of its Switch plugin.

  tools/match_names.py --target psp --image BOOT.BIN --gen generated/psp-eu --nro GameNative.nro [--base 0x08804000] [--out names.tsv]
  tools/match_names.py --target ps1 --image generated/ps1-jp/SLPS_030.50 --gen generated/ps1-jp --nro GameNative.nro [--out names.tsv]
  tools/match_names.py --target ps1 ... --via-psp psp-names.tsv --psp-image BOOT.BIN --psp-gen generated/psp-eu

Both programs are the same game source built for two processors, so what survives the change of ISA is data: the C strings a function
reads, its calls to other functions, its large constants. The tool
  1. lists the PSP/PS1 functions (the `f_XXXXXXXX` of the generated code) and the Switch functions (dynamic symbols of the NRO, with sizes);
  2. finds, in each, the addresses it forms (PSP/PS1: lui/addiu pairs seen in the generated code; Switch: ADRP + ADD/LDR) that point at a C string;
  3. pairs functions that are the only ones on each side to read the same string, then spreads the pairing through the call graph
     (a pair's callers/callees that are unique candidates for each other).
A PS1 build is much older than the Remaster, so few of its functions share anything with the plugin. With `--via-psp NAMES.TSV --psp-image BOOT.BIN --psp-gen generated/psp-eu`
the PS1 functions are also paired with the functions of the PSP build (same MIPS family, same game source, far closer than the Switch code); a PS1 function paired with a PSP function
that the table of `--target psp` names takes that name. No Switch file is needed for that run (`--nro` may be left out); pairs found directly against the Switch win on conflict.
Nothing is written into the repository: the output is a table on the player's machine (address, Switch name, confidence, function, evidence); `psp-gen --names` / `ps1-gen --names`
reads it to write the names as comments in the generated code.
Needs the decrypted plain files (docs/switch.md) and the generated code of `prepare-psp.sh`; python3 and the `capstone` module.
"""
import argparse
import collections
import math
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_inspect as si  # noqa: E402

try:
    import capstone
except ImportError:  # pragma: no cover
    capstone = None

MIN_STR = 5
ADDR = (0x08800000, 0x0a000000)  # where the program's data lives in the guest address space (set by --target)
TARGETS = {"psp": (0x08800000, 0x0a000000), "ps1": (0x80010000, 0x80200000)}


# ---------------------------------------------------------------- memory images

BLOB = 24  # bytes of data read at an address a function forms: the key that ties functions across the two builds


class Image:
    """Bytes at addresses (segments), with a C string reader."""

    def __init__(self):
        self.segs = []  # (start, bytes)

    def add(self, start, data):
        self.segs.append((start, data))

    def blob(self, addr):
        """BLOB bytes at addr when they look like data worth keying on (not zero/constant fill, not code-like all 0xff), else None."""
        for start, data in self.segs:
            if start <= addr < start + len(data):
                b = data[addr - start:addr - start + BLOB]
                if len(b) == BLOB and len(set(b)) >= 4:
                    return bytes(b)
                return None
        return None

    def read_cstr(self, addr):
        for start, data in self.segs:
            if start <= addr < start + len(data):
                o = addr - start
                end = data.find(b"\0", o)
                if end < 0:
                    return None
                s = data[o:end]
                if len(s) >= MIN_STR and all(32 <= b < 127 for b in s):
                    # a string starts at a boundary: the byte before is NUL (or the segment start)
                    if o == 0 or data[o - 1] == 0:
                        return s.decode("ascii")
                return None
        return None


def load_psx_image(path):
    """A PS-X EXE: the text segment at the load address of its header."""
    d = Path(path).read_bytes()
    if d[:8] != b"PS-X EXE":
        raise SystemExit("%s: not a PS-X EXE" % path)
    addr, size = struct.unpack_from("<II", d, 0x18)
    img = Image()
    img.add(addr, d[0x800:0x800 + size])
    return img


def ps1_overlay_images(disc, config, exe_image):
    """[(name, Image)] for the `overlay NAME PATH [ADDR]` lines of a ps1 config: the executable plus the overlay file at its load address."""
    import dump_identify as di
    disc = Path(disc)
    if disc.suffix.lower() == ".cue":  # the first FILE of the cue sheet
        m = re.search(r'FILE\s+"([^"]+)"', disc.read_text(errors="replace"))
        if not m:
            raise SystemExit("%s: no FILE line" % disc)
        disc = disc.parent / m.group(1)
    iso = di.Iso9660(disc)
    base = None
    out = []
    for line in Path(config).read_text().splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2 and parts[0] == "base":
            base = int(parts[1], 0)
        elif len(parts) >= 3 and parts[0] == "overlay":
            data = iso.read_file(parts[2])
            addr = int(parts[3], 0) if len(parts) > 3 else base
            if data is None or addr is None:
                print("overlay %s: not on the disc or without an address, skipped" % parts[1], file=sys.stderr)
                continue
            img = Image()
            img.segs = list(exe_image.segs)
            img.add(addr, data)
            out.append((parts[1], img))
    return out


def load_psp_image(path, base):
    d = Path(path).read_bytes()
    if d[:4] != b"\x7fELF":
        raise SystemExit("%s: not an ELF/PRX (the plain BOOT.BIN is needed)" % path)
    phoff, = struct.unpack_from("<I", d, 0x1c)
    n, = struct.unpack_from("<H", d, 0x2c)
    img = Image()
    for i in range(n):
        t, off, va, _pa, fs, ms, _fl, _al = struct.unpack_from("<8I", d, phoff + 32 * i)
        if t == 1 and fs:
            img.add(base + va, d[off:off + fs])
    return img


# ------------------------------------------------------------------- PSP side

FUNC_RE = re.compile(r"^void (f_[0-9a-f]{8})\(Cpu& c\) \{")
CALL_RE = re.compile(r"\b(f_[0-9a-f]{8})\(c\)")
LUI_RE = re.compile(r"c\.r\[(\d+)\] = (0x[0-9a-f]{8})u;")
ADD_RE = re.compile(r"c\.r\[(\d+)\] = c\.r\[(\d+)\] ([+-]) (\d+)u;")
MEM_RE = re.compile(r"\b(?:lw|lb|lbu|lh|lhu|sw|sb|sh|lwc1|swc1)\(c, c\.r\[(\d+)\](?: ([+-]) (\d+)u)?")
ASSIGN_RE = re.compile(r"c\.r\[(\d+)\] = ")


def u32(x):
    return x & 0xffffffff


IMM_RE = re.compile(r"\b0x0000([0-9a-f]{4})u\b")
CONST_RE = re.compile(r"\b0x([0-9a-f]{8})u\b")
COMMON_CONSTS = {0x3f800000, 0xffffffff, 0x7fffffff, 0x80000000, 0x0000ffff, 0x00ff00ff, 0xff00ff00, 0xffff0000, 0xff000000, 0x00ffffff}


def psp_functions(gen_dir, img, pattern="game_*.cpp", prefix="", exe=None):
    """{name: dict(addr, strings=set, calls=list, consts=set)} from the generated C++.
    prefix names the functions of a PS1 overlay (`field_base:f_8011e5a0`: the overlays reuse addresses); exe holds the program's functions,
    which an overlay calls by their plain name."""
    funcs = {}
    cur = None
    regs = {}
    for f in sorted(Path(gen_dir).glob(pattern)):
        for line in f.read_text(errors="replace").split("\n"):
            m = FUNC_RE.match(line)
            if m:
                cur = dict(addr=int(m.group(1)[2:], 16), strings=set(), calls=[], size=0, blobs=set(), consts=set(), imms=set(), ov=prefix.rstrip(":"))
                funcs[prefix + m.group(1)] = cur
                regs = {}
                continue
            if cur is None:
                continue
            cur["size"] += 1
            for c in CALL_RE.findall(line):
                if int(c[2:], 16) != cur["addr"]:
                    cur["calls"].append(c if exe is not None and c in exe else prefix + c)
            for im in IMM_RE.finditer(line):
                v = int(im.group(1), 16)
                if 0x10 <= v <= 0xfffe:
                    cur["imms"].add(v)
            for cm in CONST_RE.finditer(line):
                v = int(cm.group(1), 16)
                if v >= 0x10000 and not (ADDR[0] <= v < ADDR[1]) and v not in COMMON_CONSTS and (v & 0xffff) != 0:
                    cur["consts"].add(v)
            m = LUI_RE.search(line)
            if m:
                v = int(m.group(2), 16)
                b = img.blob(v) if ADDR[0] <= v < ADDR[1] else None
                if b:
                    cur["blobs"].add(b)
                regs[int(m.group(1))] = v if ADDR[0] <= v < ADDR[1] else None
                # a constant that is the address itself (ori/addiu folded into one) is also tried
                s = img.read_cstr(v)
                if s:
                    cur["strings"].add(s)
                continue
            m = ADD_RE.search(line)
            if m:
                d, s, sign, n = int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4))
                base = regs.get(s)
                if base is not None:
                    a = u32(base + n if sign == "+" else base - n)
                    t = img.read_cstr(a)
                    if t:
                        cur["strings"].add(t)
                    b = img.blob(a)
                    if b:
                        cur["blobs"].add(b)
                    regs[d] = a
                else:
                    regs.pop(d, None)
                continue
            for m in MEM_RE.finditer(line):
                base = regs.get(int(m.group(1)))
                if base is not None:
                    off = int(m.group(3) or 0) * (-1 if m.group(2) == "-" else 1)
                    t = img.read_cstr(u32(base + off))
                    if t:
                        cur["strings"].add(t)
                    b = img.blob(u32(base + off))
                    if b:
                        cur["blobs"].add(b)
            m = ASSIGN_RE.match(line.strip())
            if m and not ADD_RE.search(line):
                regs.pop(int(m.group(1)), None)
    return funcs


# ---------------------------------------------------------------- Switch side

def switch_functions(nro_path):
    """Named functions of the NRO (dynamic symbols) plus the anonymous ones its BL instructions reach (`sub_XXXXXXXX`: static functions)."""
    if capstone is None:
        raise SystemExit("the capstone python module is needed (pip install capstone)")
    r = si.parse_nro(Path(nro_path).read_bytes())
    image = r["image"]
    text_end = r["segments"][0]["size"]
    img = Image()
    img.add(0, image)
    syms = si.dynamic_symbols(image, r["mod0_offset"])
    starts = {}  # address -> name
    for name, value, size, kind, defined in syms:
        if defined and kind == "func" and size >= 8 and value < text_end and value not in starts:
            starts[value] = name
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    funcs = {}

    def scan(addr, name, size):
        f = dict(addr=addr, size=size, strings=set(), calls=[], blobs=set(), consts=set(), imms=set(), named=not name.startswith("sub_"))
        regs = {}
        for ins in md.disasm(image[addr:addr + size], addr):
            op, ops = ins.mnemonic, ins.op_str
            if op == "adrp":
                m = re.match(r"(x\d+), #(0x[0-9a-f]+)", ops)
                if m:
                    regs[m.group(1)] = int(m.group(2), 16)
            elif op in ("add", "ldr", "ldrb", "ldrh", "ldrsw"):
                m = re.match(r"\w+, (x\d+), #(0x[0-9a-f]+|\d+)$", ops) if op == "add" else re.match(r"\w+, \[(x\d+), #(0x[0-9a-f]+|\d+)\]", ops)
                if m and m.group(1) in regs:
                    a = regs[m.group(1)] + int(m.group(2), 0)
                    t = img.read_cstr(a)
                    if t:
                        f["strings"].add(t)
                    b = img.blob(a)
                    if b:
                        f["blobs"].add(b)
            elif op in ("movz", "movk", "mov"):
                m = re.match(r"([wx]\d+), #(0x[0-9a-f]+|-?\d+)(?:, lsl #(\d+))?$", ops)
                if m:
                    rg = "x" + m.group(1)[1:]
                    v = int(m.group(2), 0) & 0xffffffffffffffff
                    sh = int(m.group(3) or 0)
                    if op == "movk":
                        v = (regs.get("k" + rg, 0) & ~(0xffff << sh)) | ((v & 0xffff) << sh)
                    elif op == "movz":
                        v = (v & 0xffff) << sh
                    regs["k" + rg] = v
                    v32 = v & 0xffffffff
                    if v32 >= 0x10000 and (v32 & 0xffff) != 0 and v32 not in COMMON_CONSTS and (op == "movk" or v32 > 0xffff):
                        f["consts"].add(v32)
            if op in ("mov", "movz", "cmp", "cmn", "subs", "sub", "and", "orr", "tst", "ccmp"):
                mi = re.search(r"#(0x[0-9a-f]+|\d+)(?:, lsl #(\d+))?$", ops)
                if mi:
                    v = int(mi.group(1), 0) << int(mi.group(2) or 0)
                    if 0x10 <= v <= 0xfffe:
                        f["imms"].add(v)
            if op in ("bl", "b"):
                m = re.match(r"#(0x[0-9a-f]+)$", ops)
                if m:
                    t = int(m.group(1), 16)
                    if op == "bl" or not (addr <= t < addr + size):
                        if t != addr and 0 < t < text_end:
                            f["calls"].append(t)
        funcs[addr] = f
        return f

    todo = sorted(starts)
    seen = set()
    sizes = {}
    for sa in todo:
        sizes[sa] = None
    # size of a named function is its symbol size
    for name, value, size, kind, defined in syms:
        if value in starts and defined and kind == "func" and size >= 8 and sizes.get(value) is None:
            sizes[value] = size
    queue = list(sizes)
    while queue:
        a = queue.pop()
        if a in seen:
            continue
        seen.add(a)
        size = sizes.get(a)
        if size is None:  # anonymous: up to the next known start (or 4 KB at most), cut at the first RET
            nxt = min([x for x in sizes if x > a] + [text_end])
            size = min(nxt - a, 0x1000)
            for ins in md.disasm(image[a:a + size], a):
                if ins.mnemonic == "ret":
                    size = ins.address + 4 - a
                    break
            sizes[a] = size
        f = scan(a, starts.get(a, "sub_%08x" % a), size)
        for t in f["calls"]:
            if t not in sizes:
                sizes[t] = None
            queue.append(t)
    # names: callers refer to addresses; convert
    names = {a: starts.get(a, "sub_%08x" % a) for a in funcs}
    out = {}
    for a, f in funcs.items():
        f["calls"] = [names[c] for c in f["calls"] if c in names]
        out[names[a]] = f
    return out


# ------------------------------------------------------------------- matching

def seeds(psp, sw):
    """Pairs from features that exactly one function has on each side: C strings, data blobs read, rare constants."""
    pairs = {}
    conflicts = set()

    def add(p, q, ev):
        cur = pairs.get(p)
        if cur is None:
            pairs[p] = (q, [ev])
        elif cur[0] == q:
            cur[1].append(ev)
        else:
            conflicts.add(p)

    for key, label in (("strings", "string"), ("blobs", "data"), ("consts", "constant")):
        pi, si_ = collections.defaultdict(set), collections.defaultdict(set)
        for n, f in psp.items():
            for k in f[key]:
                pi[k].add(n)
        for n, f in sw.items():
            for k in f[key]:
                si_[k].add(n)
        for k, a in pi.items():
            b = si_.get(k)
            if b and len(a) == 1 and len(b) == 1:
                add(next(iter(a)), next(iter(b)), "%s %s" % (label, (repr(k[:30]) if isinstance(k, str) else (k.hex()[:12] if isinstance(k, bytes) else hex(k)))))
    for p in conflicts:
        pairs.pop(p, None)
    # a Switch function claimed by several PSP functions is not a safe pairing
    claim = collections.Counter(v[0] for v in pairs.values())
    return {p: v for p, v in pairs.items() if claim[v[0]] == 1}


def size_ok(pf, sf):
    """PSP counts C++ lines of the generated code (about one per instruction); the Switch size is in bytes (4 per instruction)."""
    a, b = max(pf["size"], 1), max(sf.get("insns", sf["size"] // 4), 1)
    return 0.25 <= a / b <= 4.0


def propagate(psp, sw, pairs):
    """Spreads pairs through the call graph: an unpaired PSP function whose paired callees (or callers) are all called (or calling) by one
    unpaired Switch function, with a plausible size, is that function; more shared neighbours beat fewer."""
    psp_callers = collections.defaultdict(set)
    sw_callers = collections.defaultdict(set)
    for n, f in psp.items():
        for c in set(f["calls"]):
            psp_callers[c].add(n)
    for n, f in sw.items():
        for c in set(f["calls"]):
            sw_callers[c].add(n)
    pmap = {p: q for p, (q, _e) in pairs.items()}
    used = set(pmap.values())
    rounds = 0
    while True:
        rounds += 1
        cand = collections.defaultdict(lambda: collections.Counter())  # psp -> Counter(switch -> shared neighbours)
        for p, q in pmap.items():
            for pc in set(psp[p]["calls"]):
                if pc in psp and pc not in pmap:
                    for sc in set(sw[q]["calls"]):
                        if sc in sw and sc not in used:
                            cand[pc][sc] += 1
            for pc in psp_callers[p]:
                if pc not in pmap:
                    for sc in sw_callers[q]:
                        if sc not in used:
                            cand[pc][sc] += 1
        new = {}
        for p, cnt in cand.items():
            best = [(n, s) for s, n in cnt.items() if size_ok(psp[p], sw[s])]
            if not best:
                continue
            best.sort(reverse=True)
            n0, s0 = best[0]
            second = best[1][0] if len(best) > 1 else 0
            # a clear winner: strictly more shared neighbours than the runner-up, and at least two unless it is the only candidate
            if n0 > second and (n0 >= 2 or len(best) == 1):
                new[p] = (s0, n0)
        # a Switch function chosen by two PSP functions is dropped for this round
        claim = collections.Counter(s for s, _n in new.values())
        added = 0
        for p, (s, n) in sorted(new.items(), key=lambda kv: -kv[1][1]):
            if claim[s] == 1 and s not in used:
                pmap[p] = s
                pairs[p] = (s, ["call graph (%d shared neighbours, round %d)" % (n, rounds)])
                used.add(s)
                added += 1
        if not added:
            break
    return pairs


def profile_matches(psp, sw, pairs, threshold=0.3, margin=0.1):
    """Functions that share a distinctive set of small immediates (loop bounds, flags, table sizes): weighted Jaccard, accepted when the best
    candidate is clearly ahead of the runner-up and the choice is mutual. About nine in ten of the pairs that strings/data prove are found
    again this way (see the test of the tool), so these pairs are marked `likely`; pairs spread through the call graph are `inferred` and unverified."""
    df = collections.Counter()
    for f in list(psp.values()) + list(sw.values()):
        for v in f["imms"]:
            df[v] += 1

    def w(v):
        return 1.0 / math.log(2 + df[v])

    def score(a, b):
        inter = sum(w(v) for v in a & b)
        uni = sum(w(v) for v in a | b)
        return inter / uni if uni else 0.0

    pi = {n: f for n, f in psp.items() if len(f["imms"]) >= 3 and n not in pairs}
    used = {v[0] for v in pairs.values()}
    si_ = {n: f for n, f in sw.items() if len(f["imms"]) >= 3 and n not in used}
    inv = collections.defaultdict(list)
    for n, f in si_.items():
        for v in f["imms"]:
            inv[v].append(n)
    best_for = {}
    best_psp_for = collections.defaultdict(lambda: (0.0, None))
    for p, f in pi.items():
        cands = collections.Counter()
        for v in f["imms"]:
            for n in inv.get(v, ()):
                cands[n] += 1
        scored = sorted(((score(f["imms"], si_[n]["imms"]), n) for n in cands if size_ok(f, si_[n])), reverse=True)[:2]
        if not scored:
            continue
        sec = scored[1][0] if len(scored) > 1 else 0.0
        if scored[0][0] >= threshold and scored[0][0] - sec >= margin:
            best_for[p] = (scored[0][1], scored[0][0])
            if scored[0][0] > best_psp_for[scored[0][1]][0]:
                best_psp_for[scored[0][1]] = (scored[0][0], p)
    out = {}
    for p, (q, sc) in best_for.items():
        if best_psp_for[q][1] == p:
            out[p] = (q, ["immediates %.2f" % sc])
    return out


def match(psp, sw):
    pairs = seeds(psp, sw)
    n0 = len(pairs)
    certain = set(pairs)
    for p, v in profile_matches(psp, sw, pairs).items():
        pairs[p] = v
    n1 = len(pairs) - n0
    pairs = propagate(psp, sw, pairs)
    return pairs, n0, n1, certain


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", choices=sorted(TARGETS), default="psp", help="the build to name: psp (BOOT.BIN) or ps1 (the PS-X EXE)")
    ap.add_argument("--image", required=True, help="PSP: the plain BOOT.BIN; PS1: the PS-X EXE (generated/ps1-*/SLPS_*)")
    ap.add_argument("--gen", required=True, help="the generated code folder of that build (generated/psp-eu, generated/ps1-jp, ...)")
    ap.add_argument("--nro", help="the plugin (GameNative.nro); optional with --via-psp")
    ap.add_argument("--via-psp", metavar="TSV", help="PS1: the table written by --target psp; PS1 functions take the name of the PSP function they are paired with")
    ap.add_argument("--psp-image", help="with --via-psp: the plain BOOT.BIN")
    ap.add_argument("--psp-gen", help="with --via-psp: the generated code folder of the PSP build")
    ap.add_argument("--psp-base", default="0x08804000", help="with --via-psp: load address of the PSP module")
    ap.add_argument("--base", default="0x08804000", help="PSP load address of the module")
    ap.add_argument("--disc", help="PS1: the disc 1 image (.cue or .bin) to read the overlays from (with --config)")
    ap.add_argument("--config", help="PS1: config/ps1-<region>.cfg (its overlay lines)")
    ap.add_argument("--out")
    a = ap.parse_args(argv[1:])
    global ADDR
    ADDR = TARGETS[a.target]
    img = load_psp_image(a.image, int(a.base, 0)) if a.target == "psp" else load_psx_image(a.image)
    psp = psp_functions(a.gen, img)
    if a.disc or a.config:
        if a.target != "ps1" or not (a.disc and a.config):
            raise SystemExit("--disc and --config go together and are for --target ps1")
        exe_names = set(psp)
        for name, oimg in ps1_overlay_images(a.disc, a.config, img):
            psp.update(psp_functions(a.gen, oimg, "ov_%s_[0-9]*.cpp" % name, name + ":", exe_names))
    if a.via_psp and a.target != "ps1":
        raise SystemExit("--via-psp is for --target ps1")
    if not a.nro and not a.via_psp:
        raise SystemExit("--nro is required (or --via-psp for a PS1 build)")
    rows = {}  # function key -> (switch symbol, confidence, evidence)
    certain_keys = set()
    if a.nro:
        sw = switch_functions(a.nro)
        print("%s: %d functions, %d read a string; Switch: %d functions, %d read a string" % (
            a.target.upper(), len(psp), sum(1 for f in psp.values() if f["strings"]), len(sw), sum(1 for f in sw.values() if f["strings"])))
        pairs, n0, n1, certain = match(psp, sw)
        # The C++ layer of the Switch plugin (ImGui, threads, dialogs, the `Border*` wrappers) is the Remaster's own code: a PSP function cannot be
        # one of those unless strings or data prove it, so immediates and the call graph only name the plain C functions of the original game.
        named = {k: v for k, v in pairs.items() if sw[v[0]]["named"] and (k in certain or not v[0].startswith("_Z"))}
        print("paired: %d (%d from strings/data/constants, %d from immediates, %d through the call graph); %d with a Switch symbol name" % (
            len(pairs), n0, n1, len(pairs) - n0 - n1, len(named)))
        for k, v in named.items():
            rows[k] = (v[0], "certain" if k in certain else ("inferred" if v[1][0].startswith("call graph") else "likely"), "; ".join(v[1][:3]))
    if a.via_psp:
        if not (a.psp_image and a.psp_gen):
            raise SystemExit("--via-psp needs --psp-image and --psp-gen")
        direct = len(rows)
        for k, v in via_psp(psp, a).items():
            if k not in rows:
                rows[k] = v
        print("through the PSP build: %d more names (%d directly from the Switch plugin)" % (len(rows) - direct, direct))
    lines = ["%s0x%08x\t%s\t%s\t%s\t%s" % (psp[k]["ov"] + ":" if psp[k]["ov"] else "", psp[k]["addr"], v[0], v[1], k, v[2])
             for k, v in sorted(rows.items(), key=lambda kv: (psp[kv[0]]["ov"], psp[kv[0]]["addr"]))]
    if a.out:
        Path(a.out).write_text("address\tswitch_symbol\tconfidence\tfunction\tevidence\n" + "\n".join(lines) + "\n")
    else:
        print("\n".join(lines[:50]))
    return 0


def read_names(path):
    """{function key: (symbol, confidence)} of a table written by this tool (the PSP build: keys are `f_XXXXXXXX`)."""
    out = {}
    for line in Path(path).read_text().splitlines()[1:]:
        c = line.split("\t")
        if len(c) >= 4:
            out[c[3]] = (c[1], c[2])
    return out


RANK = {"certain": 0, "likely": 1, "inferred": 2}


def via_psp(ps1, a):
    """{PS1 function key: (symbol, confidence, evidence)}: the PS1 functions paired with PSP functions that already have a Switch name.
    A name is `certain` only when both pairings are; otherwise it takes the weaker of the two."""
    global ADDR
    names = read_names(a.via_psp)
    ADDR = TARGETS["psp"]
    pimg = load_psp_image(a.psp_image, int(a.psp_base, 0))
    psp = psp_functions(a.psp_gen, pimg)
    for f in psp.values():
        f["insns"] = f["size"]  # both sides count generated lines: one per instruction
    ADDR = TARGETS["ps1"]
    pairs, n0, n1, certain = match(ps1, psp)
    print("PS1 functions paired with PSP functions: %d (%d strings/data/constants, %d immediates, %d call graph); %d of them named" % (
        len(pairs), n0, n1, len(pairs) - n0 - n1, sum(1 for v in pairs.values() if v[0] in names)))
    out = {}
    for k, (q, ev) in pairs.items():
        if q not in names:
            continue
        sym, conf = names[q]
        mine = "certain" if k in certain else ("inferred" if ev[0].startswith("call graph") else "likely")
        out[k] = (sym, max(conf, mine, key=RANK.get), "via PSP %s (%s): %s" % (q, conf, "; ".join(ev[:2])))
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv))
