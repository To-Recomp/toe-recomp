# 0001: three ports in one repository; plain input only

Status: accepted (M0)

## Context

The owner's library has Tales of Eternia on PlayStation (Japan, USA as "Tales of Destiny II", a Japanese preview disc), PSP (Europe, and the UNDUB image) and Switch (Remastered, base plus two updates). They share a name, not code. The collection forbids decryption code and keys.

Inputs found (`docs/platforms.md`): the PS1 discs and the PSP `BOOT.BIN`/UNDUB `EBOOT.BIN` are plain; the PSP retail `EBOOT.BIN` is `~PSP`; the Switch files are NSPs whose NCAs are encrypted.

## Decision

1. One game repository, `toe-recomp`, one `[[release]]` per port and region in `dumps.toml`. Game-agnostic runtime pieces come from `common` and `overlay`; the R3000A and Allegrex front ends are extensions of `ps2recomp` (see the same decision in `top-recomp` ADR 0001). Per-game facts (entry points, hooks) live in config files here.
2. PSP input is plain only: `prepare` uses `PSP_GAME/SYSDIR/BOOT.BIN` (plain PRX on the retail disc). An image whose executables are all `~PSP` is refused with a message naming what to supply.
3. Switch input is plain only: the player supplies decrypted, extracted `exefs`/`romfs` folders made with third-party tools on their own machine. The NSPs in the library are identified (name, size, hash, entry list) and nothing more.
4. Release order: PS1 (`ps1-jp`, `ps1-us`) first, then PSP (`psp-eu`), then Switch Remastered. Each ships on its own once green. The catalog entry flips per platform.

## Consequences

- No PSP user is blocked by encryption, since `BOOT.BIN` is plain.
- The Remastered stays at identification until the player-side extraction is available and the runtime question (AArch64 versus an engine port) is analysed.
