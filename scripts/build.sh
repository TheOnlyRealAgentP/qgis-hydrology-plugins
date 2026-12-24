#!/bin/sh
# Builds the Rust engine for this computer, and for Android when the NDK is there. Usage: scripts/build.sh
set -e; cd "$(dirname "$0")/../core"; ndk=${ANDROID_NDK_ROOT:-$HOME/Android/Sdk/ndk/28.2.13676358}/toolchains/llvm/prebuilt/linux-x86_64/bin
cargo build --release; mkdir -p "../hydro/bin/linux-$(uname -m)"; cp target/release/libhydrocore.so "../hydro/bin/linux-$(uname -m)/"
if [ -d "$ndk" ]; then
  export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$ndk/aarch64-linux-android28-clang" RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384"      # 16 KB pages: Google Play asks for it
  cargo build --release --target aarch64-linux-android; mkdir -p ../hydro/bin/android-aarch64; cp target/aarch64-linux-android/release/libhydrocore.so ../hydro/bin/android-aarch64/
fi
