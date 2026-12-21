# Tales of Eternia recomp

## Language

- **Release**: one platform and one region or edition of the game (`ps1-jp`, `psp-eu`, `switch-remastered`); the unit the launcher installs. Listed in `dumps.toml`.
- **Dump**: a file the player owns that holds a release: `retail`, `demo`, or `translation` (a fan-patched image of a retail one).
- **Port**: Eternia has been implemented three times: the PlayStation original (2000), the PSP port (2005) and the 2026 Remastered (Switch, Windows). They share story and data design, not code. Treat each as its own program.
- **Tales of Destiny II (USA)**: the US PlayStation title of Eternia (`SLUS-01355/67/68`). Not the Japanese Destiny 2 (PS2), which is a different game.
- **Premium Box**: the Japanese boxed set. Same game and same data layout as the standard discs, with different serials (`SLPS-03045..47` against `SLPS-03050..52`) and a different Track 1.
- **UNDUB**: the fan image that puts the Japanese voices into the European PSP disc. A `translation` dump of `psp-eu`.
- **Executable kind**: what the game's main program is on disc: `PS-X EXE`, plain ELF/PRX, `~PSP` (encrypted), or an NSP of encrypted NCAs (see `docs/adr/0001`).

## Rules

- Nothing derived from a game is committed: no ROM, no executable, no disassembly, no extracted data. Hashes in `dumps.toml` are the only game-related facts.
- No decryption code or keys (collection rule). A `~PSP` executable or an NCA is never decrypted here.
