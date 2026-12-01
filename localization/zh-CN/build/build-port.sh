#!/usr/bin/env bash
# 在 MSYS2 CLANG64 里编译移植版（probe 等），带上本机工具链需要的编译宏。
#
# 上游的 build.sh 直接跑会遇到两个本机工具链的问题，这里只补编译宏，不改上游任何文件：
#
# 1. MSYS2 的 libc++ 19 仍把 std::jthread / std::stop_token 标成实验特性，而 3.2.1 的纹理
#    缓存和绘制管线用到了它们：不开会得到 "no type named 'stop_token' in namespace 'std'"。
# 2. 本机 mingw-w64 头文件默认 _WIN32_WINNT=0x0603（Windows 8.1），而 3.2.1 的
#    IOFile::GetFileMapping 用了 CreateFileMapping2（Windows 10 1809+ 才有声明）。
#    移植版本来就只支持 Windows 10 1903+，所以按 Win10 RS5 声明。
#
# CMake 只在第一次配置时读 CXXFLAGS，所以宏变了就丢掉 out/gpu 重新配置；没变就接着增量编。
#
# 用法（在任意目录）：bash localization/zh-CN/build/build-port.sh [--test]
set -euo pipefail
cd -- "$(dirname -- "$0")/../../.."

export MSYS2_ROOT="${MSYS2_ROOT:-/f/Soft/MSYS2}"
# 两个宏都要给：C 源（src/*.c 里的 VirtualAlloc2 / MapViewOfFile3 / CreateFileMapping2）看
# CFLAGS，C++ 源（probe 的 jthread）看 CXXFLAGS。
win_defs="-D_WIN32_WINNT=0x0A00 -DNTDDI_VERSION=0x0A000006"
export CFLAGS="${CFLAGS:-$win_defs}"
export CXXFLAGS="${CXXFLAGS:--D_LIBCPP_ENABLE_EXPERIMENTAL $win_defs}"

marker=out/gpu/.zh-cn-cxxflags
stamp="$CFLAGS | $CXXFLAGS"
if [[ -f out/gpu/CMakeCache.txt && "$(cat "$marker" 2>/dev/null || true)" != "$stamp" ]]; then
    echo "编译宏变了，重新配置：$stamp"
    rm -rf out/gpu
fi
mkdir -p out/gpu
printf '%s\n' "$stamp" > "$marker"

echo "MSYS2_ROOT=$MSYS2_ROOT"
echo "CFLAGS=$CFLAGS"
echo "CXXFLAGS=$CXXFLAGS"
bash build.sh "$@"
