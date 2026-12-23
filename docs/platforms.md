# Platforms and findings

Inventory of the owner's library (`/mnt/library/games/Tales of/Eternia/`), checked with `tools/dump_identify.py`. Hashes: `dumps.toml`.

| Release | Input | Verified against | CPU | Executable on disc |
| --- | --- | --- | --- | --- |
| `ps1-jp` | 3 × `.cue` + `.bin`, Mode 2/2352, plus the Premium Box set | none kept (Redump-style names) | R3000A | `SLPS_030.50/51/52`, `PS-X EXE`, 794 624 B, text `0x80010000` + `0xc1800`, pc `0x80076630`; Premium Box `SLPS_030.45/46/47`, same sizes and header |
| `ps1-us` | 3 × `.cue` + `.bin`, titled "Tales of Destiny II (USA)" | Redump 2710, 2711, 2713 | R3000A | `SLUS_013.55/67/68`, `PS-X EXE`, 747 520 B, text `0x80010000` + `0xb6000`, pc `0x8007608c` |
| `ps1-jp-demo` | `.cue` + `.bin`, volume `TOEPREVIEW` | none | R3000A | `SLPM_805.86`, `PS-X EXE`, 792 576 B, pc `0x80074634` |
| `psp-eu` | `.iso`, 666 894 336 B | Redump 3672 | Allegrex | `PSP_GAME/SYSDIR/BOOT.BIN`: **plain relocatable PRX**; `EBOOT.BIN` is `~PSP` encrypted |
| `psp-eu` (UNDUB) | `.iso`, 706 154 496 B, `DISC_ID` `ULES00176` | none (patch of Redump 3672) | Allegrex | `EBOOT.BIN` and `BOOT.BIN` both plain PRX, same length as the retail `BOOT.BIN`, 7 804 bytes differ |
| `switch-remastered` | 3 × `.nsp` (base `v0`, updates `v65536` = 2.0.0 and `v131072` = 2.1.0) | none | AArch64 | NCAs, encrypted: not inspected |

PS1: every disc of a set carries the same resident executable apart from the disc number; the discs differ in data. Each disc has the same root (`SG`, `DAT`, `FIELD`, `MOVIE`, `XA`, `3.DA`). The US disc has an empty volume label. The Japanese PSP release is not in the library.

## PSP: `BOOT.BIN`

ELF32 little-endian, `e_machine` 8 (MIPS), `e_type` `0xffa0` (PSP PRX), flags `0x10a23001`, entry `0x128`, 2 program headers, 34 sections. Relocations and imported NIDs are available, as for the Phantasia Full Voice Edition. [INFERENCE: `BOOT.BIN` is the program the encrypted `EBOOT.BIN` holds — sizes differ by 340 bytes (`3 641 232` against `3 640 892`) — not compared once decrypted.]

## Switch Remastered

The NSPs are PFS0 containers with a ticket, a certificate and NCAs (base: 5.2 GiB `.nca`; update 2.1.0: 686 MiB; update 2.0.0: 244 MiB). Content is encrypted; this repository neither bundles nor calls decryption (`CONTEXT.md`). [INFERENCE: the Remastered is a new build of the game, not a repackaged PSP or PS1 program; unverified.]

## Order of work

1. **PS1** (`ps1-jp`, `ps1-us`): one resident executable per disc, no overlay seen at the root. Needs executable loading from the disc, GTE, GPU, SPU, CD-ROM and XA streaming, memory card. Reference: DuckStation. The `ps2recomp` R3000A decoder is the starting point.
2. **PSP** (`psp-eu`): Allegrex, PRX relocation, `sce*` NID HLE. Reference: PPSSPP.
3. **Switch Remastered**: after the others, on decrypted input only.

## Status

PS1: boots to the first field map (JP and US), see `docs/ps1.md`. PSP: see `docs/psp.md`. Switch Remastered: identification, an intake check for a player-supplied decrypted `exefs`, and a build through `nxrecomp` (`scripts/prepare-switch.sh`) that starts Unity up to the first shader (`docs/switch.md`); no front end, runtime or `prepare` step.
