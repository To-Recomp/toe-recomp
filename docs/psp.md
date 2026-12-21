# PSP (`psp-eu`, ULES-00176)

## The module

`PSP_GAME/SYSDIR/BOOT.BIN` is a plain relocatable PRX (ELF type `0xffa0`): the code in `EBOOT.BIN` (encrypted `~PSP`, never read by this repository) is not needed.
`ps2-analyze psp-info BOOT.BIN` (ps2recomp) prints the facts below.

| | |
|---|---|
| module | `Tales_of_Eternia`, attributes 0, version 1.1, gp `0x08af1fc0` at base `0x08804000` |
| segments | text+rodata 0x1a4e38 bytes, data 0x14118c file bytes, memory size 0xd5f75c |
| relocations | 71 925 (`R_MIPS_32` 11 483, `R_MIPS_26` 30 329, `HI16` 12 745, `LO16` 17 368), all applied when the module is loaded at `0x08804000` |
| code | 6 248 functions, 381 666 instructions reached, 0 invalid words, 185 jump tables, 441 indirect calls, no unresolved indirect jump |
| instruction set | integer, FPU (single), no VFPU instruction at all |
| imports | 158 functions in 20 libraries, every NID has a name |

Imported libraries: ThreadManForUser (28), sceMpeg (24), sceSasCore (18), IoFileMgrForUser (13), sceGe_user (10), sceAudio (9), sceUtility (9), sceAtrac3plus (6), sceDisplay (6), UtilsForUser (6), ModuleMgrForUser (5), sceUmdUser (5), and small ones (interrupts, power, controller, stdio, sysmem, impose).

The game loads six `PRX` files from the disc (`kmodule/videocodec.prx`, `mpegbase.prx`, `audiocodec.prx`, `sc_sascore.prx`, `module/mpeg.prx`, `libatrac3plus.prx`): the runtime stands for them (HLE of the imported functions); they are not loaded.

## Media on the disc

110 `.AT3` background tracks (ATRAC3plus, RIFF format tag `0xfffe`) and 18 `.PMF` movies (PSMF: MPEG-PS, H.264 video 480x272, ATRAC3plus audio). Both need decoders in the runtime (`psprt`): see the status below.

## How it is built

`scripts/prepare-psp.sh <image.iso>` builds `psp-gen` (ps2recomp), writes C++ for every function of `BOOT.BIN` into `generated/psp-eu` (never committed) and builds `toe_psp`.
`toe_psp --disc <image.iso> --ms-root <dir>` runs it; `--ms-root` is the host directory behind `ms0:/` (saves go to `<dir>/PSP/SAVEDATA/<game><slot>/`).
Other options: `--frames N`, `--shot PREFIX`, `--shot-every N:PREFIX`, `--press FRAME:BUTTONS:HOLD`. Debug: `PSPRT_TRACE_HLE=1`, `PSPRT_TRACE_IO=1`, and for a build made with `psp-gen --trace-calls`: `PSPRT_TRACE_CALLS=1`.

## Status

Headless runs on the user's UMD image (EU, v2.02), pictures read from the screenshots the runner writes:

| Reached | Not tested |
|---|---|
| "Produced by NAMCO", title screen, New Game, first scenes with English dialogue (cross confirms), background music decoded through sceAtrac3plus, sound effects through sceSasCore, savedata/message dialogs answered | opening movie and cutscenes (sceMpeg), battles, menus, save/load, the SDL window with a real display and sound card, other regions |

- `sceIoGetstat` returns the first sector of each disc file in `st_private[0]` (the game reads by logical block).
- Software GE; ATRAC3plus and H.264/PSMF decoders written for this project (ATRAC3plus matches FFmpeg on all 110 `.at3` files, H.264 matches FFmpeg on all 18 movies).
- The SDL front end builds with `-DPS2RT_FETCH_SDL=ON` and starts with SDL's dummy video/audio drivers; no real window, controller or sound device was tried here.
