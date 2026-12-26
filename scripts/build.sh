#!/bin/sh
# Builds the Rust engine for this computer, for Android when the NDK is there, and with "all" for every desktop system. Usage: scripts/build.sh [all]
set -e; cd "$(dirname "$0")/../core"; ndk=${ANDROID_NDK_ROOT:-$HOME/Android/Sdk/ndk/28.2.13676358}/toolchains/llvm/prebuilt/linux-x86_64/bin
cargo build --release; mkdir -p "../hydro/bin/linux-$(uname -m)"; cp target/release/libhydrocore.so "../hydro/bin/linux-$(uname -m)/"
if [ -d "$ndk" ]; then
  export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$ndk/aarch64-linux-android28-clang" RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384"      # 16 KB pages: Google Play asks for it
  cargo build --release --target aarch64-linux-android; mkdir -p ../hydro/bin/android-aarch64; cp target/aarch64-linux-android/release/libhydrocore.so ../hydro/bin/android-aarch64/
fi
if [ "$1" = all ]; then                                                       # portbox is a private wrapper around zig and cargo-zigbuild
  unset RUSTFLAGS; out=../build/engines-$(date +%Y%m%d-%H%M%S)
  for t in windows-x64:windows-x86_64 windows-arm64:windows-aarch64 macos-x64:darwin-x86_64 macos-arm64:darwin-aarch64 linux-x64:linux-x86_64 linux-arm64:linux-aarch64; do
    portbox build . --to "${t%:*}" --out "$out/${t%:*}"; mkdir -p "../hydro/bin/${t#*:}"; cp "$out/${t%:*}"/*hydrocore.* "../hydro/bin/${t#*:}/"
  done
fi
