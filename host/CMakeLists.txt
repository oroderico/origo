cmake_minimum_required(VERSION 3.16)
project(origo_host C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS ON)

find_package(PkgConfig REQUIRED)

set(ORIGO_ROOT "${CMAKE_CURRENT_LIST_DIR}/..")
set(WALLY_COMPONENT "${ORIGO_ROOT}/components/libwally-core")
set(WALLY "${WALLY_COMPONENT}/upstream")

add_library(wally_host STATIC "${WALLY}/src/amalgamation/combined.c")
target_include_directories(wally_host
    PUBLIC "${WALLY}/include"
    PRIVATE "${WALLY_COMPONENT}"
            "${WALLY}"
            "${WALLY}/src"
            "${WALLY}/src/ccan"
            "${WALLY}/src/secp256k1"
            "${WALLY}/src/secp256k1/src"
            "${WALLY}/src/secp256k1/include"
            "${WALLY}/src/secp256k1/src/modules/ecdh"
            "${WALLY}/src/secp256k1/src/modules/ecdsa_s2c"
            "${WALLY}/src/secp256k1/src/modules/extrakeys"
            "${WALLY}/src/secp256k1/src/modules/generator"
            "${WALLY}/src/secp256k1/src/modules/recovery"
            "${WALLY}/src/secp256k1/src/modules/schnorrsig")
target_compile_definitions(wally_host PRIVATE
    NDEBUG=1 BUILD_MINIMAL=1 ECMULT_WINDOW_SIZE=8 HAVE_BUILTIN_POPCOUNT=1 _FORTIFY_SOURCE=2)
target_compile_options(wally_host PRIVATE
    -fstack-protector-strong -Wno-nonnull-compare -Wno-unused-function
    -Wno-maybe-uninitialized -Wno-type-limits -Wno-array-parameter)

set(ORIGO_WARNINGS -Wall -Wextra -Werror -fstack-protector-strong)

# -DORIGO_SANITIZE=ON builds everything below under AddressSanitizer and
# UndefinedBehaviorSanitizer: reading the code finds the bugs someone thought
# to look for, these find the out-of-bounds access nobody did. Never applied
# to wally_host: libwally is vendored, and secp256k1's inline assembly does not
# compile instrumented. Needs a sanitizer runtime; on Fedora configure with
# -DCMAKE_C_COMPILER=clang.
option(ORIGO_SANITIZE "Build Origo's sources with ASan and UBSan" OFF)
function(origo_target target)
    target_include_directories(${target} PRIVATE "${ORIGO_ROOT}/main")
    target_compile_options(${target} PRIVATE ${ORIGO_WARNINGS})
    if(ORIGO_SANITIZE)
        target_compile_options(${target} PRIVATE
            -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all -g)
        target_link_options(${target} PRIVATE -fsanitize=address,undefined)
    endif()
endfunction()

# The version About shows, as the firmware build derives it. -DORIGO_VERSION=...
# fixes it instead, which comparing origo-replay output across commits needs.
if(NOT DEFINED ORIGO_VERSION)
    execute_process(COMMAND git -C "${ORIGO_ROOT}" describe --always --tags --dirty
        OUTPUT_VARIABLE ORIGO_VERSION OUTPUT_STRIP_TRAILING_WHITESPACE ERROR_QUIET)
    if(NOT ORIGO_VERSION)
        set(ORIGO_VERSION "unknown")
    endif()
    # Re-run when the checkout moves, so the string does not go stale.
    foreach(git_file HEAD index packed-refs)
        if(EXISTS "${ORIGO_ROOT}/.git/${git_file}")
            set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${ORIGO_ROOT}/.git/${git_file}")
        endif()
    endforeach()
    if(EXISTS "${ORIGO_ROOT}/.git/HEAD")
        file(READ "${ORIGO_ROOT}/.git/HEAD" git_head)
        if(git_head MATCHES "^ref: ([^\n]+)")
            set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${ORIGO_ROOT}/.git/${CMAKE_MATCH_1}")
        endif()
    endif()
endif()

set(CORE_SOURCES
    "${ORIGO_ROOT}/main/seedtool_bbqr.c"
    "${ORIGO_ROOT}/main/seedtool_core.c"
    "${ORIGO_ROOT}/main/seedtool_wordlist.c")
set(APP_SOURCES
    "${ORIGO_ROOT}/main/seedtool_app.c"
    "${ORIGO_ROOT}/main/app_seed.c"
    "${ORIGO_ROOT}/main/app_ui.c"
    "${ORIGO_ROOT}/main/app_wallet.c"
    "${ORIGO_ROOT}/main/app_words.c")
set(RENDER_SOURCES
    "${ORIGO_ROOT}/main/seedtool_render.c"
    "${ORIGO_ROOT}/main/render_entry.c"
    "${ORIGO_ROOT}/main/render_qr.c"
    "${ORIGO_ROOT}/main/seedtool_logo.c"
    "${ORIGO_ROOT}/main/qrcode.c"
    "${ORIGO_ROOT}/main/fonts/DefaultFont.c"
    "${ORIGO_ROOT}/main/fonts/UbuntuRegular16.c"
    "${ORIGO_ROOT}/main/fonts/UbuntuMedium16.c")

enable_testing()
foreach(suite core render)
    add_executable(test_${suite} "${ORIGO_ROOT}/tests/test_${suite}.c" ${CORE_SOURCES})
    origo_target(test_${suite})
    target_link_libraries(test_${suite} PRIVATE wally_host m)
    add_test(NAME ${suite} COMMAND test_${suite})
endforeach()
target_sources(test_render PRIVATE ${RENDER_SOURCES})

add_executable(test_qrcode "${ORIGO_ROOT}/tests/test_qrcode.c" "${ORIGO_ROOT}/main/qrcode.c")
origo_target(test_qrcode)
add_test(NAME qrcode COMMAND test_qrcode)

# The app replayed from a key script, for checking that a change to it leaves
# every screen as it was (see origo_replay.c).
add_executable(origo-replay origo_replay.c ${APP_SOURCES} ${CORE_SOURCES} ${RENDER_SOURCES})
origo_target(origo-replay)
target_compile_definitions(origo-replay PRIVATE ORIGO_VERSION="${ORIGO_VERSION}")
target_link_libraries(origo-replay PRIVATE wally_host m)

# origo-replay that also says what each screen shows, for the tests that walk
# whole flows (see screen_text.c).
set(SCREEN_FUNCTIONS
    seedtool_display_flush
    seedtool_render_digits
    seedtool_render_keyboard
    seedtool_render_level
    seedtool_render_nav_grouped
    seedtool_render_nav_list
    seedtool_render_nav_rows
    seedtool_render_nav_text
    seedtool_render_qr
    seedtool_render_qr_address
    seedtool_render_qr_bytes
    seedtool_render_qr_bytes_map
    seedtool_render_qr_bytes_region
    seedtool_render_screen
    seedtool_render_splash
    seedtool_render_stackbit_physical_screen
    seedtool_render_stackbit_screen
    seedtool_render_tally_screen
    seedtool_render_value_box)
add_executable(origo-screens origo_replay.c screen_text.c ${APP_SOURCES} ${CORE_SOURCES} ${RENDER_SOURCES})
origo_target(origo-screens)
target_compile_definitions(origo-screens PRIVATE ORIGO_VERSION="${ORIGO_VERSION}")
target_link_libraries(origo-screens PRIVATE wally_host m)
foreach(function ${SCREEN_FUNCTIONS})
    target_link_options(origo-screens PRIVATE "LINKER:--wrap=${function}")
endforeach()

# Flows of the app walked through origo-replay and origo-screens.
find_package(Python3 REQUIRED COMPONENTS Interpreter)
add_test(NAME replay_quiz
    COMMAND Python3::Interpreter "${ORIGO_ROOT}/tests/replay_quiz.py" $<TARGET_FILE:origo-replay>)
add_test(NAME replay_find
    COMMAND Python3::Interpreter "${ORIGO_ROOT}/tests/replay_find.py" $<TARGET_FILE:origo-replay>)
add_test(NAME replay_flows
    COMMAND Python3::Interpreter "${ORIGO_ROOT}/tests/replay_flows.py" $<TARGET_FILE:origo-screens>)
add_test(NAME replay_random
    COMMAND Python3::Interpreter "${ORIGO_ROOT}/tests/replay_random.py" $<TARGET_FILE:origo-screens>)

# The simulator runs the firmware's app against an SDL window. The tests above
# do not need it, so a machine without SDL still builds and runs them.
pkg_check_modules(SDL2 IMPORTED_TARGET sdl2)
if(SDL2_FOUND)
    add_executable(origo-simulator origo_sdl.c ${APP_SOURCES} ${CORE_SOURCES} ${RENDER_SOURCES})
    origo_target(origo-simulator)
    target_compile_definitions(origo-simulator PRIVATE ORIGO_VERSION="${ORIGO_VERSION}")
    target_link_libraries(origo-simulator PRIVATE wally_host PkgConfig::SDL2 m)
endif()
