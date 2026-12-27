# toe-recomp

to-recomp/toe-recomp

Static recompilation of Tales of Eternia (PlayStation 2000, PSP 2005, Switch/PC Remastered 2026). One repository, per-platform targets: R3000A, Allegrex, AArch64. The game is prepared once from your own dump, then runs without it. Known dumps and their status: `dumps.toml`. Per-platform findings and the order of work: `docs/platforms.md` (`docs/ps1.md`, `docs/psp.md`, `docs/switch.md`). Decisions: `docs/adr/`.

Status: PlayStation (`ps1-jp`, `ps1-us`) and PSP build and run through the opening, battles and saving in headless Linux runs (`docs/ps1.md`, `docs/psp.md`); they open a window with sound on Linux and play their openings on Windows. Switch Remastered: `nxrecomp` translates the whole title, `toe_switch` builds on Linux and on Windows, runs through the title, the agreements, the opening and the first scenes; in the first forest Reid fights, casts a Skill, and the game saves and loads (`docs/switch.md`). Not tried: a real controller, a window on Windows, anything past the first forest.

## Tools

- `tools/dump_identify.py dumps.toml <file-or-folder>...`: reads the header of a PS1 or PSP disc image or the entry list of an NSP, hashes it and matches it against `dumps.toml`. Read-only. `python3 -m pytest tests`.
- `scripts/prepare-switch.sh <exefs> <romfs>`: translates the Switch title with `nxrecomp` and builds `toe_switch` (how to play: `docs/switch.md`).
- `tools/switch_inspect.py <exefs folder>`: reads an already extracted and decrypted Switch `exefs` (NSO segments and hashes, `main.npdm` services). Refuses NCA/PFS0 containers.

Not affiliated with or endorsed by Bandai Namco Entertainment, Sony Interactive Entertainment, Nintendo or any game publisher or developer. This project contains no game files; you bring your own copy of the game.

## AI assistance

This project is developed with the help of AI coding assistants (large language models). A large part of the code, tests, documentation and issues is written by AI agents; the maintainer directs the work and reviews it. The result can still contain mistakes: check what matters to you before relying on it. Generated code is under the same licence as the rest of the repository.

License: GPL v3 (`LICENSE`). Contributions: `CONTRIBUTING.md`.
