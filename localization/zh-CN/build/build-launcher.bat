@echo off
rem Build the Rust launcher with MSVC, which is how upstream releases it (static CRT).
rem
rem Two traps this script avoids:
rem   * vcvars64 puts MSVC's link.exe, INCLUDE and LIB first - otherwise PATH finds MSYS2's
rem     link.exe (a coreutils text tool) and the build fails in a confusing way;
rem   * rustup's default host on this machine is the GNU toolchain, so the bare channel pinned
rem     by launcher-rust/rust-toolchain.toml resolves to GNU. Naming the MSVC toolchain keeps
rem     the launcher on the same target as upstream's release.
rem
rem Usage: double-click, or  build-launcher.bat  from any directory.

setlocal
set "VCVARS="
for %%E in (Community BuildTools Enterprise Professional) do (
    if not defined VCVARS if exist "%ProgramFiles%\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles%\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat"
    if not defined VCVARS if exist "%ProgramFiles(x86)%\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles(x86)%\Microsoft Visual Studio\2022\%%E\VC\Auxiliary\Build\vcvars64.bat"
)
if not defined VCVARS (
    echo Visual Studio 2022 with the C++ tools was not found.
    exit /b 1
)
call "%VCVARS%" >nul
if errorlevel 1 (
    echo vcvars64 failed
    exit /b 1
)

cd /d "%~dp0..\..\..\launcher-rust"
cargo +1.99.1-x86_64-pc-windows-msvc build --release --locked
exit /b %errorlevel%
