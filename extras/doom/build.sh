#!/bin/bash
# build.sh : the Doom engine as one library, for the laptop (test) and for 64-bit Android
set -e; cd "$(dirname "$0")"; NDK=${ANDROID_NDK_ROOT:-$HOME/Android/Sdk/ndk/28.2.13676358}/toolchains/llvm/prebuilt/linux-x86_64/bin; mkdir -p plugin/lib
SRC=$(ls engine/*.c)
# exit() in the engine ends the game, not the app; its console output goes nowhere
F="-O2 -fPIC -w -std=gnu11 -fvisibility=hidden -fno-strict-aliasing -fwrapv -DNORMALUNIX -DLINUX -D_DEFAULT_SOURCE -DDOOMGENERIC_RESX=640 -DDOOMGENERIC_RESY=400 -include host.h -Iengine"
gcc $F -shared -o plugin/lib/libdoom-x86_64.so $SRC shim.c -lm
$NDK/aarch64-linux-android28-clang $F -shared -Wl,-z,max-page-size=16384 -s -o plugin/lib/libdoom-arm64.so $SRC shim.c -lm -llog
ls -la plugin/lib
