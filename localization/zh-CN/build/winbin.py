"""读 PE 导入表、判断哪些 DLL 属于系统自带。打包和校验共用，免得两边判断不一致。

只依赖标准库：解析 DOS 头、PE 头、节表和导入目录，不调用 objdump，也不依赖 MSYS2。
"""

import hashlib
import struct
from pathlib import Path

# 这些 DLL 由 Windows 自己提供，不该随包发。
SYSTEM_PREFIXES = ("api-ms-win-", "ext-ms-win-")

SYSTEM_NAMES = {
    "kernel32.dll", "user32.dll", "advapi32.dll", "gdi32.dll", "shell32.dll",
    "ole32.dll", "oleaut32.dll", "comdlg32.dll", "ws2_32.dll", "ntdll.dll",
    "bcrypt.dll", "bcryptprimitives.dll", "pdh.dll", "shlwapi.dll", "dwmapi.dll",
    "winmm.dll", "imm32.dll", "setupapi.dll", "version.dll", "mpr.dll",
    "netapi32.dll", "userenv.dll", "iphlpapi.dll", "opengl32.dll", "combase.dll",
    "uxtheme.dll", "secur32.dll", "crypt32.dll", "wintrust.dll", "rpcrt4.dll",
    "psapi.dll", "powrprof.dll", "dbghelp.dll", "d3d11.dll", "d3d12.dll",
    "dxgi.dll", "dwrite.dll", "dcomp.dll", "winhttp.dll", "wininet.dll",
    "ncrypt.dll", "vulkan-1.dll", "dnsapi.dll", "msimg32.dll", "usp10.dll",
    "wsock32.dll", "gdiplus.dll", "msvcrt.dll", "ucrtbase.dll", "winspool.drv",
}

# 运行时才 LoadLibrary、不出现在导入表里的库：官方包怎么带就怎么留。
RUNTIME_ONLY = {"libxess.dll", "libz-1.dll"}

# VC++ 运行库：官方包同样不带，装过 VC++ Redistributable 的机器才有。
# 只有 Intel 的 libxess.dll（选了 XeSS 才会加载）需要它们。
REDIST_NAMES = {
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "concrt140.dll",
}


def is_redist(name: str) -> bool:
    return name.lower() in REDIST_NAMES


def is_system(name: str) -> bool:
    lowered = name.lower()
    return (
        lowered.startswith(SYSTEM_PREFIXES)
        or lowered in SYSTEM_NAMES
        or any(part in lowered for part in ("d3dcompiler", "d3d11", "d3d12", "dxgi"))
    )


def pe_imports(path: Path) -> list:
    """一个 PE 文件导入的 DLL 名字；不是 PE 或没有导入表时返回空列表。"""
    data = Path(path).read_bytes()
    if data[:2] != b"MZ":
        return []
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        return []
    coff = pe + 4
    sections_count = struct.unpack_from("<H", data, coff + 2)[0]
    optional_size = struct.unpack_from("<H", data, coff + 16)[0]
    optional = coff + 20
    magic = struct.unpack_from("<H", data, optional)[0]
    directories = optional + (112 if magic == 0x20B else 96)
    import_rva = struct.unpack_from("<I", data, directories + 8)[0]

    sections = []
    table = optional + optional_size
    for index in range(sections_count):
        entry = table + index * 40
        virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from(
            "<IIII", data, entry + 8
        )
        sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer))

    def offset(rva: int):
        for address, size, pointer in sections:
            if address <= rva < address + max(size, 1):
                return pointer + (rva - address)
        return None

    names = []
    walker = offset(import_rva) if import_rva else None
    while walker:
        desc = struct.unpack_from("<IIIII", data, walker)
        if desc[3] == 0:
            break
        name_at = offset(desc[3])
        if name_at is None:
            break
        end = data.index(b"\0", name_at)
        names.append(data[name_at:end].decode("ascii", "ignore"))
        walker += 20
    return names


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()
