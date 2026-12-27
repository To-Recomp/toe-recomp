# PlayStation: loader and function discovery

Measured with `ps2-analyze` (ps2recomp, branch `feat/ps1-front-end`) on the owner's discs. Reproduce:

```
ps2-analyze functions "<disc>.cue#SLPS_030.50"
ps2-analyze ls "<disc>.cue"
ps2-analyze overlay "<disc>.cue#FIELD/BASE.BIN"
ps2-analyze bios "<disc>.cue#SLPS_030.50"
```

## Resident executable

| Release | Executable | Text | Entry | Functions | Reached | Invalid words | Jump tables / unresolved `jr` / `jalr` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ps1-jp` (all 6 discs) | `SLPS_030.50..52`, `.45..47` | `0x80010000` + `0xc1800` | `0x80076630` | 2086 | 61.9 % | 0 | 66 / 44 / 162 |
| `ps1-us` (3 discs) | `SLUS_013.55/67/68` | `0x80010000` + `0xb6000` | `0x8007608c` | 2088 | 65.8 % | 0 | 66 / 44 / 162 |
| `ps1-jp-demo` | `SLPM_805.86` | `0x80010000` + `0xc1000` | `0x80074634` | 2141 | 62.4 % | 0 | 68 / 44 / 162 |

- Within a release every disc gives identical figures: the program is the same, only the disc number differs. Not compared byte for byte.
- The unreached part is data (the format does not separate text from data) plus code only a table reaches; 44 `jr` through a register are unresolved (the `jr t2` of the BIOS stubs are among them) and need a decision at code generation.
- 39 BIOS call stubs (counted on the Japanese disc 1) (`A0`/`B0`/`C0` + function number) are in the executable; the HLE surface the runtime must provide starts there.

## Overlays

The discs hold code files that the executable loads at run time: `FIELD/*.BIN` (field maps), `SG/*.BIN` (mini-games), `DAT/N.BIN`. Their load address is not stored in the file; the `jal` targets inside agree on one address per release (35 to 170 targets per file):

| Release | Overlay base |
| --- | --- |
| `ps1-jp` | `0x8011e390` |
| `ps1-us` | `0x80112cc8` |
| `ps1-jp-demo` | `0x8011d908` (one file) |

Every overlay of a release resolves to the same base, so they share one address range and replace each other. Each analyses with 0 or 1 invalid words. `DAT/{FC,ST}.BIN` and the other small `DAT/*.BIN` are data. [INFERENCE: the base is the place after the resident program's own buffers, taken from call targets, not from the loader code; confirm against the executable's file-load routine.] Facts: `config/ps1.toml`.

## Next

1. Find the file-load routine in the executable (CD read through BIOS or the game's own driver) and confirm which overlay is loaded when.
2. PS1 code generator: load-delay slots, `lwl/lwr`, GTE (`cop2`), `syscall`/`break`, BIOS `A0/B0/C0` calls as host functions.
3. Runtime: GPU, SPU, CD-ROM (XA), pad, memory card.

## Status (headless runs on the user's discs)

Built with `scripts/prepare-ps1.sh <jp|us> <disc1.cue> [build-dir]`, run with `toe_ps1 --disc <disc1.cue> --memcard-a <file.mcr>` (add `--no-window --frames N --shot-every N:PREFIX --press FRAME:BUTTON:HOLD` for scripted runs).

| Release | Reached | Not tested |
|---|---|---|
| ps1-jp (disc 1) | Namco logo, full opening FMV, title, New Game, intro cutscene, first field map, random battles with damage numbers, game over back to the title, menu, Save to memory card (`BISLPSP03050.TOE`), Load Game from the title back to the saved field | disc swap, discs 2/3 |
| ps1-us "Tales of Destiny II" (disc 1) | same path (English), Rocky Hawk battle, Save (`BASLUS-01355.TOD2`, "Save complete"), Load Game resumes on the saved field | disc swap, discs 2/3 |
| ps1-us disc 2 | boots to the title; Load Game on a disc 1 save asks "Please insert DISC 1."; `--swap-disc 14500:<disc 1 .cue>` then runs the game's own check ("Checking disc") and the save resumes on its field | the opposite way (the prompt "Please insert DISC 2" comes late in the story; a save made on disc 2 is needed), disc 3 |
| ps1-us discs 2 and 3 (simulated) | same method (variables found the same way: required disc `0x800c5f84`, disc in the drive `gp+0x8c` = `0x800c54e0`, `gp = 0x800c5454`): load, Rocky Hawk / Beast Boar / Night Raid battles, Save to card 2 (play time 0:12, `BASLUS-01355.TOD2`), Load of that save | same as the JP row |
| ps1-jp discs 2 and 3 (simulated) | a disc 1 save loaded on disc 2 / disc 3 with the game's "disc in the drive" variable forced to disc 1 (`--poke f:0x800d0e48:0:2` every 3 frames from the load): the field map, random battles (slimes, wolves, escape), menu, Save to memory card 2 (play time 0:12), Load Game of that save, all on the other disc's executable (`SLPS_030.51/.52`) | story-driven disc changes ("insert DISC 2"), the movies on `3.DA`, disc-specific maps: the three discs carry the same data archives (`M.D`, `B.D`, `F.D` at the same sectors), only the executable, `SYSTEM.CNF` and `3.DA` differ, so these runs do not exercise disc 2/3 content |

These runs are headless and blind: `tools/play_script.py` prints the `--press` arguments (START, then the confirm button, then a seeded random walk
that walks into encounters); the same arguments replay the same state, so a menu can be filmed by adding `--press` options and `--shot-every N:PREFIX --shot-from F`.
Menu route to Save (both releases): triangle, down, right x4 (the last tab), confirm; then confirm on slot 1.

The confirm button is circle on the Japanese release and cross on the US one (the game's own convention).
Both releases open a real window with sound on Linux (Wayland; audio recorded from a virtual output, not listened to), and on Windows (MSYS2 UCRT64, clang, Ninja) `prepare-ps1.sh` builds and the opening plays without a window. A window on Windows and a controller are untried; there is no reference emulator in this workspace to compare frames or timings with.

## Debugging generated code

`ps1-gen --dispatch-calls --trace-blocks` builds a variant in which every call goes through the dispatcher and every block reports its registers.
With it, `PS1RT_INTERP_RANGE=0xLO-0xHI` runs a range of functions in the interpreter (bisecting a code generator bug by address),
`PS1RT_FORCE_INTERP=1` runs everything interpreted, and `PS1RT_DIFF_FUNC=0xADDR[,..]` runs each call of the listed functions twice
(generated code, then interpreter, from the same state) and prints the first diverging store and block registers.

## Changing discs

`toe_ps1 --swap-disc FRAME:IMAGE.cue` opens the lid at FRAME and closes it with IMAGE 180 frames later; `--next-disc IMAGE.cue` (repeatable) lists the discs that F9 puts in, in order, in a window.
The lid state is modelled as on the console (shell bit while open, then the motor spinning up for about 1.8 s with disc commands failing), because the game's own check waits for it.
