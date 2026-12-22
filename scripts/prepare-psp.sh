#!/usr/bin/env bash
# Generates the C++ of the PSP release from the player's own UMD image (never committed or distributed) and builds the game.
#   [RELEASE=eu|undub] scripts/prepare-psp.sh <image.iso> [build-dir]      (RELEASE defaults to eu: config/psp-<release>.cfg)
# The image must hold a plain (not encrypted) PSP_GAME/SYSDIR/BOOT.BIN. Needs a ps2recomp checkout next to this repository
# (PS2RECOMP_DIR overrides), cmake and a C++17 compiler.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
iso="${1:?usage: prepare-psp.sh <image.iso> [build-dir]}"
build="${2:-/var/tmp/toe-psp-build}"
ps2recomp="${PS2RECOMP_DIR:-$here/../ps2recomp}"
release="${RELEASE:-eu}"
config="$here/config/psp-$release.cfg"
out="$here/generated/psp-$release"
[ -f "$config" ] || { echo "unknown release '$release' (config/psp-<release>.cfg)" >&2; exit 2; }
[ -f "$iso" ] || { echo "no such disc image: $iso" >&2; exit 2; }

# 1. the generator
cmake -S "$ps2recomp" -B "$build/tools" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF >/dev/null
nice -n 19 cmake --build "$build/tools" -j4 --target psp-gen
# 2. the code, from the disc
rm -rf "$out"
"$build/tools/psp-gen" - "$out" --iso "$iso" --config "$config" --namespace game --stats
# 3. the game
cmake -S "$here/psp" -B "$build/game" -DGENERATED_DIR="$out" -DPS2RECOMP_DIR="$ps2recomp" -DCMAKE_BUILD_TYPE=Release
nice -n 19 cmake --build "$build/game" -j4 --target toe_psp
echo "built: $build/game/toe_psp --disc \"$iso\""
