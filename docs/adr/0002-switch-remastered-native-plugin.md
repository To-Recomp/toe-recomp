# 0002: Switch Remastered: the native plugin is the game; named functions feed the other ports

Status: accepted (option 3 delivered; option 1 through nxrecomp in progress, blocked on shaders)

## Context

The decrypted `exefs`/`romfs` of the base title and update 2.1.0 (`docs/switch.md`) show a Unity IL2CPP application whose game logic lives in `Plugins/GameNative.nro`: a 9 MB AArch64 module with its symbols, about 3,860 C functions carrying the original game's names, and imports limited to the C/C++ libraries, pthreads and a few `nn::` services. Rendering, audio and movies are Unity-side, reached through a small export table.

## Options

1. **Run the whole title** (instruction-level recompilation of `main`, Unity and the plugin, plus Horizon, NVN and the rest): enormous, and none of it is specific to this game.
2. **Recompile `GameNative.nro` only**: needs an AArch64 front end in `ps2recomp`, a loader for NRO, a host that implements the plugin's imports (about 100, mostly libc) and replaces the Unity side (sprites, textures, CRI audio, VP9 movies, input, save data) behind the `Ugx*`/callback interface, and a decoder for `DATA.zarc`.
3. **Do not port the Switch build; use it as a reference** for the PS1 and PSP ports: its function names, data tables and assets name what the PSP code does.

## Decision

Option 3 now, option 2 kept open. Nothing is committed that is derived from the title: names and tables stay on the player's machine, read with `tools/switch_inspect.py --symbols`.

Option 2 has started: (a) `DATA.zarc` is understood (`tools/zarc.py`, `docs/switch.md`) and (c) the AArch64 front end exists in `ps2recomp` (`a64-gen`, `a64rt`; ps2recomp ADR 0006; the whole 9 MB plugin generates in a second and its recompiled functions agree with Unicorn on every function and instruction tested). Still open: (b) the interface between Unity and the plugin (the plugin fills command buffers and state structures that Unity reads; its entry points are `UgxGameNative_PreInit/Initialize/Update/Terminate`), and a host that provides the plugin's ~195 imports (libc, libc++ strings and streams, pthreads, `nn::fs/os/hid/oe/account/aoc`) and replaces the Unity side (draw, audio, movies, input, save data). Until then the catalog entry stays at "identification".

## Update: option 1 through nxrecomp

`To-Recomp/nxrecomp` turned out to be a whole-title Switch recompiler (kernel, services, NVN) that already runs another Remastered title. Option 1 therefore costs only what is specific to this game, and it was taken: loading the plugin (`nx-gen --nro`, `ldr:ro`), thread suspension for Unity's garbage collector, the services Unity opens offline, C++ exceptions, the `hid` records of SDK 18 and the shader opcodes its shaders use are all done (`docs/switch.md`). The title now runs Unity's engine start-up on Linux and Windows and stops in the render thread's first texture upload. Option 2 lost its reason (the plugin runs unchanged inside its Unity shell); the `a64-gen` front end in `ps2recomp` duplicated `nxrecomp`'s decoder and is being removed (draft PR To-Recomp/ps2recomp#51).

## Consequences

- PSP/PS1 work can look function names up in the Switch plugin when the behaviour of a routine is unclear (matching is by strings, constants and call structure; there is no automated mapping).
- A Switch build is not promised.
