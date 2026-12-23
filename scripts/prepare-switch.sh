#!/usr/bin/env bash
# Generates the C++ of the Switch release from the player's own decrypted exefs and romfs (never committed or distributed) and builds the game.
#   scripts/prepare-switch.sh <exefs dir> <romfs dir> [build-dir]
# JOBS sets the parallel jobs (default 4), CMAKE_GENERATOR the generator (Ninja on Windows).
# Needs an nxrecomp checkout next to this repository (NXRECOMP_DIR overrides), cmake and clang++ (CXX overrides); about 1.5 GB of generated C++ and
# an hour of compile time. Run the result with:  <build-dir>/game/toe_switch <exefs dir> --romfs <romfs dir> --save <save dir>
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
exefs="${1:?usage: prepare-switch.sh <exefs dir> <romfs dir> [build-dir]}"
romfs="${2:?missing romfs dir}"
build="${3:-/var/tmp/toe-switch-build}"
nxrecomp="${NXRECOMP_DIR:-$here/../nxrecomp}"
cfg="$here/config/switch.cfg"
out="${GENERATED_DIR:-$build/generated}"
[ -f "$exefs/main" ] && [ -f "$exefs/main.npdm" ] || { echo "no decrypted exefs (main, main.npdm) in $exefs" >&2; exit 2; }
set -a; . "$cfg"; set +a
[ -f "$romfs/$NRO_PATH" ] || { echo "no $NRO_PATH in $romfs" >&2; exit 2; }

# 1. the generator
cmake -S "$nxrecomp" -B "$build/tools" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF >/dev/null
nice -n 19 cmake --build "$build/tools" -j"${JOBS:-4}" --target nx-gen
# 2. the code, from the exefs and the plugin
rm -rf "$out"
# exit status 3 only reports that analysis reached one word it cannot decode (it is emitted as a trap); the code is complete
rc=0
nice -n 19 "$build/tools/nx-gen" "$exefs" "$out" --modules "$MODULES" --files "$FILES" --nro "$NRO_NAME=$romfs/$NRO_PATH@$NRO_BASE" || rc=$?
[ "$rc" = 0 ] || [ "$rc" = 3 ] || { echo "nx-gen failed ($rc)" >&2; exit "$rc"; }
# 3. the game
cmake -S "$here/switch" -B "$build/game" -DNXRECOMP_DIR="$nxrecomp" -DGENERATED_DIR="$out" -DCMAKE_BUILD_TYPE=Release ${CXX:+-DCMAKE_CXX_COMPILER="$CXX"}
nice -n 19 cmake --build "$build/game" -j"${JOBS:-4}" --target toe_switch
echo "built: $build/game/toe_switch \"$exefs\" --romfs \"$romfs\""
