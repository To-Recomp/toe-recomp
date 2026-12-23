# Switch Remastered (`switch-remastered`)

## What is in the library

Three NSPs (base, update 2.0.0, update 2.1.0): PFS0 containers with a ticket, a certificate and NCAs. Every NCA is encrypted, so nothing of the program (executable, assets, engine) can be read from them here. This repository neither bundles nor calls decryption code (ADR 0001): the Switch port starts from folders the player extracts and decrypts with third-party tools on their own machine (for example the `exefs` and `romfs` folders of the base title with the updates applied; the repository does not call those tools).

## Plain input the port accepts

- `exefs/main` (and `rtld`, `sdk`, `subsdk*` when present): NSO files.
- `exefs/main.npdm`: the program's metadata and the services it may open.
- `romfs/`: the game's assets.

`tools/switch_inspect.py [--symbols] <exefs folder | file>` checks that input without any other dependency: it decompresses the NSO segments (LZ4 block format, which is compression, not encryption), compares each segment with the SHA-256 in the header, prints the build id and the MOD0 offset, and lists the services of `main.npdm`. It reads `.nro` plugins the same way, and `--symbols` lists the symbols a module defines (dynamic symbol table, reached through MOD0). An NCA or PFS0 given by mistake is refused with a message. `python3 -m pytest tests` covers it with synthetic files.

## Producing the plain folders (third-party tools, run by the player)

Seen to work on the three NSPs of the library (retail keys of the player, key generation 22): `nstool` extracts the `exefs`; for the `romfs`, `nstool` 1.9.2 refused this title (hash layer errors, RomFS tables beyond the data layer) while `hactoolnet` from the Ryubing LibHac fork (`git.ryujinx.app/projects/LibHac`, built with .NET 8) read it. The update's RomFS is a patch over the base one and needs the base NCA (`-t nca --titlekey … --basenca … --basetitlekey …`, title keys from the tickets). None of this is in this repository.

## What the title is (read from the plain folders, version 2.1.0)

- Unity (IL2CPP) shell: `exefs/main` is the engine and managed code (`Data/Managed/Metadata/global-metadata.dat`, Unity 2022 format, version 31).
- The game itself is native: `romfs/Plugins/GameNative.nro`, an AArch64 plugin of 9 MB that keeps its symbols (8,178 defined). About 3,860 are plain C functions with the original game's names (menus, battle, field, events, save data, `gte*` GTE helpers) and the rest is a C++ layer (`Border*`/`internal::*`, a debug UI). It imports only libc/libc++, pthreads and `nn::fs`/`os`/`hid`/`oe`/`account`/`aoc`; nothing graphical or audio. Drawing, sound (CRI ADX2: `.acb`/`.awb`) and movies (`vp9switch/*.pmf.dat`) are done by the Unity side through a small export table (`Ugx*`).
- Data: `StreamingAssets/Archive/DATA.zarc` (917 MB, custom `ZARC` container, read by `tools/zarc.py`, see below), CRI sound banks named after the PSP ones (`toe_psp_se_bank_*`), and the movies.

See ADR 0002 for what this means for the port.

## DATA.zarc

`tools/zarc.py list|extract DATA.zarc ...` reads the archive (python3 only). The format comes from the plugin's own `ZArchive*`/`ZArcFsArchive` code: a 0x28-byte header, a table of 0x18-byte records sorted by a 64-bit path hash (two CRC-32 of the path, polynomials 0x10215681 and 0x56811021), a table of 16-bit stored block sizes, and 64 KiB blocks that are LZMA (`.lzma` header) or stored raw. All 1,183 contents of the base title's archive decode, and their sizes add up to the archive's own table (1,115,040,160 bytes). The archive keeps hashes, not names: `--names FILE` (one path per line) names what it can, otherwise a file is written as `<hash>.bin`. The hash function was checked on the 8 paths found as plain strings in the plugin (for instance `border/tips/tips_list.dat`).

What the contents are, by their first bytes: `TOER` containers (31, including the asset list), `PSMF` movies (17), `PIM!` images, `PMD!` models, RIFF audio (110), `SEEs` sound-effect data (60), and several hundred small tables. These are the formats of the PSP game: the Remaster ships the PSP game's data files.

## Naming PSP and PS1 functions from the Switch plugin

`tools/match_names.py --target psp --image BOOT.BIN --gen generated/psp-eu --nro Plugins/GameNative.nro --out names.tsv` pairs the functions of the PSP build with symbols of the plugin; for a PS1 release add the disc so that the overlays are read too: `--target ps1 --image generated/ps1-jp/SLPS_030.50 --gen generated/ps1-jp --disc "<disc 1>.cue" --config config/ps1-jp.cfg ...` (needs python3 and `capstone`). The PS1 build shares little with the Remaster, so `--via-psp psp-names.tsv --psp-image BOOT.BIN --psp-gen generated/psp-eu` also pairs the PS1 functions with the PSP build (same MIPS family) and gives them the Switch name of their PSP counterpart; `--nro` is then optional. On the JP build this adds 31 names to the 83 found directly (114). Run without `--nro`, it finds 81, of which 48 of the 50 also found directly agree. Strings are rare in code (the game text is in data files) and the plugin's structures changed (64-bit pointers, the Remaster's C++ layer), so the pairing rests on what survives the change of processor: data tables a function reads, rare constants, small immediates (weighted Jaccard, mutual best), then the call graph. Each row of the table says how sure it is: `certain` (a string or data table that only that function reads on both sides), `likely` (the same distinctive immediates; about nine in ten of the `certain` pairs are found again this way), `inferred` (spread through the call graph, not checked).

On the library's builds (of ~3,860 named C functions in the plugin): PSP EU 354 (203 certain, 142 likely, 9 inferred); PS1 JP 85 and PS1 US 83 (the PS1 code is older and further from the Remaster's, and most of it is in overlays whose data tables are few). The table stays on the player's machine; nothing derived from the game is committed.

The generators read the table: `psp-gen ... --names names.tsv` and `ps1-gen ... --names names.tsv` write `// name` above each listed function (rows `ADDRESS<TAB>NAME`, `OVERLAY:ADDRESS<TAB>NAME` for a PS1 overlay). Comments only: the generated code is otherwise identical.

## Recompiling the plugin

`a64-gen` of the `ps2recomp` repository turns `Plugins/GameNative.nro` into C++ (8,399 functions, 1.14 million instructions, about a second; compiling the result takes about ten minutes with gcc). `a64rt::load_module` maps the NRO, applies its 70,288 relocations and binds its imports to a host table. Guest pointers are host pointers (ps2recomp ADR 0006). The generated functions were compared with Unicorn running the real plugin code on the same memory: 6,936 functions, 9,178 runs, no difference (most random calls stop early in Unicorn on an unmapped pointer, because no game state exists). Nothing of the plugin has run for real yet: the host does not exist.

What a host has to provide (from the plugin's dynamic symbols): about 100 libc functions (strings, memory, `printf` family, `qsort`, math, `fopen` family, `malloc` family), a small part of libc++ built on the libc++ ABI layout (`std::string` append, assign, insert, destructor, `to_string`, `ostream` and `ostringstream` pieces, `mutex`, `recursive_mutex`, `condition_variable`, `shared_weak_count`), pthreads (create, join, mutex, condition), and 41 `nn::` services (file system including save data and add-on content, `os` ticks and sleep, `hid` controller support, `oe` focus and screenshot switches, `account`, `util` UTF-8/16). The plugin's exports are `UgxGameNative_PreInit`, `_Initialize`, `_Update`, `_Terminate` and a few getters.

## Running the whole title with nxrecomp

`scripts/prepare-switch.sh <exefs> <romfs>` translates the title with `nx-gen` of the `nxrecomp` repository (Horizon kernel, services and NVN run-time) and builds `toe_switch`. The plugin is translated as one more module of the program (`nx-gen --nro`, settings in `config/switch.cfg`, `nxrecomp/docs/NRO.md`): Unity loads it through `ldr:ro` at run time, the service maps the translated module at its base and the game's own `nn::ro` code relocates it.

State of a run on Linux (headless and with a window), measured on version 2.1.0's base files:

- reached: SDK start-up (rtld, sdk, subsdk0), all of Unity's service sessions (`sm`, `appletOE`, `fsp-srv`, `hid`, `vi`, `nvdrv`, `bsd`, `nifm`, `ssl`, `time`, `aoc`, ...), the read of `global-metadata.dat`, `ScriptingAssemblies.json` and `catalog.bin` from the romfs, `LoadNro` of `GameNative.nro` (mapped by the service, relocated by the game's own `nn::ro` code; the title carries on afterwards), the NVN device on the host's OpenGL;
- stops at: `nvnProgramSetShaders`, because the Maxwell shader translator of `nxrecomp` covers only straight-line shaders and a subset of the integer and conversion opcodes (the first Unity shader needs `I2F`, integer arithmetic and branches). Nothing is drawn, no scene is reached, no sound, no input read.

Never run: Windows (the run-time builds and its tests pass with MinGW, the translated title was not built there), any second region.

## Open

The shader translator is the blocker for everything that follows (scene load, `UgxGameNative_Initialize`, audio, input, save data). It belongs to `nxrecomp`, not to this repository. The `a64-gen` route above (plugin only) stays valid for studying the plugin; it was written before `nxrecomp` existed and duplicates its AArch64 decoder.
