# Tales of Eternia Remastered (Switch): the translated title (nx-gen output) linked with the nxrecomp run-time.
# Configure with -DNXRECOMP_DIR=<nxrecomp checkout> -DGENERATED_DIR=<nx-gen output> (scripts/prepare-switch.sh does it).
cmake_minimum_required(VERSION 3.20)
project(toe_switch CXX)
set(CMAKE_CXX_STANDARD 20)
set(NXRECOMP_DIR "" CACHE PATH "nxrecomp checkout")
set(GENERATED_DIR "" CACHE PATH "directory written by nx-gen")
add_subdirectory(${NXRECOMP_DIR} nxrecomp)
add_subdirectory(${GENERATED_DIR} nx_generated_build)
add_executable(toe_switch src/main.cpp)
target_link_libraries(toe_switch nx_generated nxrt_runtime)
