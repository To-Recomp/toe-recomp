#!/usr/bin/env bash
# Generates the C++ of a PlayStation release from the player's own disc image (never committed or distributed) and builds the game.
#   scripts/prepare-ps1.sh <jp|us> <disc 1 .cue> [build-dir]
# Needs a ps2recomp checkout next to this repository (PS2RECOMP_DIR overrides), cmake and a C++17 compiler.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
region="${1:?usage: prepare-ps1.sh <jp|us> <disc 1 .cue> [build-dir]}"
disc="${2:?missing disc image}"
build="${3:-/var/tmp/toe-ps1-build}"
ps2recomp="${PS2RECOMP_DIR:-$here/../ps2recomp}"
config="$here/config/ps1-$region.cfg"
out="$here/generated/ps1-$region"
[ -f "$config" ] || { echo "unknown region '$region' (jp or us)" >&2; exit 2; }
[ -f "$disc" ] || { echo "no such disc image: $disc" >&2; exit 2; }

# 1. the generator
cmake -S "$ps2recomp" -B "$build/tools" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF >/dev/null
nice -n 19 cmake --build "$build/tools" -j4 --target ps1-gen
# 2. the code, from the disc
rm -rf "$out"
"$build/tools/ps1-gen" - "$out" --iso "$disc" --config "$config" --namespace game --stats
# 3. the game
cmake -S "$here/ps1" -B "$build/game" -DGENERATED_DIR="$out" -DPS2RECOMP_DIR="$ps2recomp" -DCMAKE_BUILD_TYPE=Release
nice -n 19 cmake --build "$build/game" -j4 --target toe_ps1
echo "built: $build/game/toe_ps1 --disc \"$disc\""
