// Entry point: the nxrecomp runner around the program nx-gen generated from the player's exefs and Plugins/GameNative.nro.
#include "nxrt/runner.hpp"
namespace nxrt { const GeneratedProgram& nxrt_generated_program(); }
int main(int argc, char** argv) { return nxrt::runner_main(argc, argv, &nxrt::nxrt_generated_program()); }
