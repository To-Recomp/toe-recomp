// SPDX-License-Identifier: GPL-3.0-or-later
// Tales of Eternia (PSP): runs the code generated from the player's UMD image (generated/psp-*, see scripts/prepare-psp.sh) on psprt.
#include "game.hpp"
#include "psprt/runner.hpp"

int main(int argc, char** argv) { return psprt::run_game(argc, argv, game::register_game, "PSP_GAME/SYSDIR/BOOT.BIN"); }
