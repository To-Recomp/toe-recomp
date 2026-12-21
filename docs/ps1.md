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
