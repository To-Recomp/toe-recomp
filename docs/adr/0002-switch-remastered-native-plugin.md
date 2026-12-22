# 0002: Switch Remastered: the native plugin is the game; named functions feed the other ports

Status: proposed

## Context

The decrypted `exefs`/`romfs` of the base title and update 2.1.0 (`docs/switch.md`) show a Unity IL2CPP application whose game logic lives in `Plugins/GameNative.nro`: a 9 MB AArch64 module with its symbols, about 3,860 C functions carrying the original game's names, and imports limited to the C/C++ libraries, pthreads and a few `nn::` services. Rendering, audio and movies are Unity-side, reached through a small export table.

## Options

1. **Run the whole title** (instruction-level recompilation of `main`, Unity and the plugin, plus Horizon, NVN and the rest): enormous, and none of it is specific to this game.
2. **Recompile `GameNative.nro` only**: needs an AArch64 front end in `ps2recomp`, a loader for NRO, a host that implements the plugin's imports (about 100, mostly libc) and replaces the Unity side (sprites, textures, CRI audio, VP9 movies, input, save data) behind the `Ugx*`/callback interface, and a decoder for `DATA.zarc`.
3. **Do not port the Switch build; use it as a reference** for the PS1 and PSP ports: its function names, data tables and assets name what the PSP code does.

## Decision

Option 3 now, option 2 kept open. Nothing is committed that is derived from the title: names and tables stay on the player's machine, read with `tools/switch_inspect.py --symbols`.

Option 2 starts when (a) `DATA.zarc` is understood (done: `tools/zarc.py`, `docs/switch.md`), (b) the callback interface between Unity and the plugin is listed from the plugin's own call sites, and (c) an AArch64 front end is scheduled in `ps2recomp`. Until then the catalog entry stays at "identification".

## Consequences

- PSP/PS1 work can look function names up in the Switch plugin when the behaviour of a routine is unclear (matching is by strings, constants and call structure; there is no automated mapping).
- A Switch build is not promised.
