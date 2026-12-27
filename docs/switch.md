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

## What the plugin needs from its host

From the plugin's dynamic symbols (read with `tools/switch_inspect.py --symbols`): about 100 libc functions (strings, memory, `printf` family, `qsort`, math, `fopen` family, `malloc` family), a small part of libc++ built on the libc++ ABI layout (`std::string` append, assign, insert, destructor, `to_string`, `ostream` and `ostringstream` pieces, `mutex`, `recursive_mutex`, `condition_variable`, `shared_weak_count`), pthreads (create, join, mutex, condition), and 41 `nn::` services (file system including save data and add-on content, `os` ticks and sleep, `hid` controller support, `oe` focus and screenshot switches, `account`, `util` UTF-8/16). The plugin's exports are `UgxGameNative_PreInit`, `_Initialize`, `_Update`, `_Terminate` and a few getters. In the whole-title route below the Unity engine and the Nintendo SDK of the title provide all of it; nothing is written by hand.

## Running the whole title with nxrecomp

`scripts/prepare-switch.sh <exefs> <romfs> [build-dir]` translates the title with `nx-gen` of the `nxrecomp` repository (Horizon kernel, services and NVN run-time) and builds `toe_switch` (about 1.4 GB of C++ and an hour of compilation; the C++ goes to `<build-dir>/generated`, nothing is written into this repository). The plugin is translated as one more module of the program (`nx-gen --nro`, settings in `config/switch.cfg`, `nxrecomp/docs/NRO.md`): Unity loads it through `ldr:ro` at run time, the service maps the translated module at its base and the game's own `nn::ro` code relocates it. On Windows use `CXX=clang++ CMAKE_GENERATOR=Ninja JOBS=8 bash scripts/prepare-switch.sh ...` from an MSYS2 UCRT64 shell.

What this took in `nxrecomp` (all merged there): NRO modules and `ldr:ro`, RELR relocations, thread suspension for Unity's garbage collector, `bsd`/`nifm`/`ssl` (offline), C++ exceptions (landing pads from the LSDA tables, `docs/EH.md`; Unity throws managed exceptions as C++ exceptions), the shared-memory records the SDK-18 `hid` library reads, and a general Maxwell shader translator (control flow, integer, fp16, texture forms; `nx-shader` checks dumped shaders offline).

State of a run on version 2.1.0's base files (Linux, clang; the Windows run is in the last paragraph):

- reached: SDK start-up, Unity's engine initialisation with its ~40 worker threads, garbage collections, managed exceptions thrown and caught, `LoadNro` of `GameNative.nro`, the reads of the asset bundles (textures, fonts, battle textures), the opening movie `op.pmf.dat`, then the title's background assets; ~60 frames per second of 1920x1080 with 40 to 70 draws per frame; audio buffers consumed;
- what the render targets hold (`NXRT_NVN_DUMP_RT`, see `nxrecomp/docs/NVN.md`): the title scene (the Eternia landscape, the tree and house sprites, the "Tales of Eternia Remastered" logo texture, the font atlas) is drawn correctly into the scene target; the textures are the game's own (block-linear data de-swizzled by the NVN layer);
- what is *presented*: the CRIWARE and BANDAI NAMCO splashes, the auto-save notice, the title screen (Eternia landscape, logo), the End User License Agreement and Privacy Policy dialogs (accepted with `--press A`), and the title menu (New Game, Load Game, Customize, Legal). Three `nxrecomp` bugs had kept this frame white, then red, then dark and upside down: constant-buffer operands of half-precision instructions are f32, FMUL's scale field is M8/M4/M2 in that order (the grading LUT builder scaled saturation by 4), and a uniform buffer rewritten inside the command stream was served from a stale upload (the grading pass read another pass's constants). The grading tint is not compared with a real console. Reaching the menu takes 70 to 150 s depending on the machine's load (asset loading, the splash movies); the presses of `--press BUTTON SECONDS DURATION` are timed, so schedule them after the screen they act on has appeared (`PLUS` on the title, then `A` for each dialog).
- after New Game: the opening movie (VP9 on NVDEC, converted by VIC: `nxrecomp` decodes it with libvpx, see `nxrecomp/docs/VIDEO.md`) plays in colour with its subtitles and the `X Skip` / `+ Pause` hint: the dark forest, the lantern, the old man and Farah ("Are you ready?"), the machine, the flash, the title logo; then the first scenes (sky and trees, Reid on the path with his "Huh?" balloon, the hut, Farah's dialogue). Seen on Windows and on Linux, 1920x1080, with no skip. Skipping, if wanted, needs X held (`--press X 200 3`: a 0.3 s tap only fills the start of the gauge). libvpx is needed at run time (Fedora `libvpx`, MSYS2 `mingw-w64-ucrt-x86_64-libvpx`); without it the movies are black. Not compared with the real console frame by frame; no sound was heard.
- walking: Reid moves with the pad (`--stick LX LY SEC HOLD`): left, right, up and down were pushed in turn and he walked each way in the hut scene (screenshots 5 s apart; on Linux and on Windows). The auto-save made on the first scene appears under *Load Game*; loading it (Load Game, A, the confirmation dialog opens on *No*, so `UP` then `A`) put Reid on a forest path where the camera scrolls with him, and walking into an enemy started the first battle (tutorial text, Reid with his HP/TP). The first battle was fought on both systems (pad script: `A` repeatedly, the stick toward the enemy): Reid attacks, damage numbers appear, his HP drops (560 to 425 against the wolf on Windows, to 494 against the boar on Linux), the victory screen shows (12 EXP / 28 GALD, 16 EXP / 40 GALD), the field comes back and the process ran on for several minutes with no error in the log. Not reached: a lost battle, artes and menus in battle, the menus in the field, saving by hand, `UgxGameNative_Initialize` is not known to have run.

What this needed in `nxrecomp` beyond the list above: `NVNtextureView` is 16 bytes (a 40-byte layout overwrote Unity's copy region next to it, the `{x 1, w 128}` upload), BRX jump tables in shaders (switch statements), `/dev/nvhost-ctrl`, nvdec/vic/nvjpg/msenc channels, `mm:u`, `SetMemoryAttribute` on normal memory, and 3D textures of depth 1 treated as 2D (Unity makes every sampled 2D texture that way and samples it with 2D instructions; a GL `sampler2D` on a 3D texture reads zeros, which had turned every sprite black).

Windows (MSYS2 UCRT64, clang, Ninja, NVIDIA GTX 980): the same prepare script generates and builds `toe_switch.exe`; run headless with the same pad script as Linux it reaches the title, the two agreements, the opening, the hut scene and Reid walks with the stick. One Windows-only symptom was a presentation one: screenshots showed the logo black because the blend left alpha 0 there (RGB were right); frames are now presented opaque (nxrecomp#16). The MSVC build of the runtime is covered by `nxrecomp`'s CI only.

Never run: a window with sound on either OS, a real pad (only the `--press`/`--stick` injection), a second region, version 2.0.0 / the update files.

## Menus, saving and Skills

Checked with injected pad input on Linux and Windows unless said otherwise:

- field menu (`X`): Skills, Strategy, Equipment, Customize (Help, Boost Function) and System open (mostly on Windows);
- saving by hand (System, Save) and loading the slot work, and a save made on Windows loads on Linux. The list shows the PC's local date and time; slots written by an `nxrecomp` older than its pull requests 24 and 25 keep their 1970 or UTC date until overwritten;
- Skills: Reid's first Skills are listed in purple while Semi-auto cannot use them; after more fights in *Auto* mode (strategy left to the game) Sonic Blade turned green-yellow with its TP cost. Assigned to `B` in Semi-auto mode, it is cast in battle on both systems (the banner shows, TP drops).

## Playing

Install SDL2 (development files) before building, or the program has no window, sound or controller: CMake warns when it is missing. Then:

    <build-dir>/game/toe_switch <exefs> --romfs <romfs> --save <save folder>

On Linux a window and the game's sound were checked (on a virtual audio output); a real controller, and a window on Windows, were not. Always give `--save`: it is where your saves live. `F11` toggles full screen. A game controller is used by position (the right face button is Switch `A`); without one the keyboard is: arrows = d-pad, `WASD` = left stick, `K` `J` `I` `U` = `A` `B` `X` `Y`, `Q` `E` = `L` `R`, `Enter` = `+`, `Backspace` = `-`. In the field: `A` act, `B` run, `X` menu. In battle: `A` attack, `B` Skill, `Y` guard, `X` battle menu, `R` change target.

## Open

Play further: the story after the first forest, other party members, spells and other Skills, the world map and towns; the other movies (`25.pmf.dat` and the rest were not played); real-time pacing and sound of the movies; frames shown through `show_existing_frame` (never seen in the opening movie). The `a64-gen` front end that once lived in the `ps2recomp` repository duplicated the A64 decoder of `nxrecomp` and was removed (To-Recomp/ps2recomp#51).
