# Switch Remastered (`switch-remastered`)

## What is in the library

Three NSPs (base, update 2.0.0, update 2.1.0): PFS0 containers with a ticket, a certificate and NCAs. Every NCA is encrypted, so nothing of the program (executable, assets, engine) can be read from them here. This repository neither bundles nor calls decryption code (ADR 0001): the Switch port starts from folders the player extracts and decrypts with third-party tools on their own machine (for example the `exefs` and `romfs` folders of the base title with the updates applied; the repository does not call those tools).

## Plain input the port accepts

- `exefs/main` (and `rtld`, `sdk`, `subsdk*` when present): NSO files.
- `exefs/main.npdm`: the program's metadata and the services it may open.
- `romfs/`: the game's assets.

`tools/switch_inspect.py <exefs folder>` checks that input without any other dependency: it decompresses the NSO segments (LZ4 block format, which is compression, not encryption), compares each segment with the SHA-256 in the header, prints the build id and the MOD0 offset, and lists the services of `main.npdm`. An NCA or PFS0 given by mistake is refused with a message. `python3 -m pytest tests` covers it with synthetic files.

## Not started, and why

No code generator, runtime or `prepare` step exists for the Switch, because none can be verified without the program. The open questions the first decrypted `exefs` will answer, in this order:

1. Is `main` a native AArch64 program that carries its own engine (then an AArch64 front end in `ps2recomp`, plus an HLE of the Horizon services listed in `main.npdm`, the `nvdrv`/NVN graphics path and `audout`/`hid`/`fs`) or a managed runtime (Unity IL2CPP / Mono: then the game logic is in `romfs`/`Data` and the port is an engine port, not an instruction-level recompilation)?
2. Which services does `main.npdm` list: that is the size of the HLE.
3. How is the graphics API used (NVN directly, or through an engine): that decides whether a GPU command interpreter is needed.

Until a decrypted `exefs` is supplied the catalog entry stays at "identification".
