"""核对一个目录是不是「官方 3.2.1 发布版 + 本分支重编的程序」，并且能跑起来。

做三件事：

* 官方包里**非 DLL** 的文件必须齐全且逐字节一致（``SpartanPort.exe``、``bin\\spartanport-probe.exe``
  是本分支重编的，允许不同）；
* ``bin\\*.dll`` 不比对官方哈希——那是随 probe 走的本机运行库——改为**检查导入表**：每个
  可执行文件的每个非系统 DLL 都必须在包里找得到。这正是「找不到 avcodec-61.dll」那类问题的
  守门员；
* 列出不该出现在发布版里的多余文件。

用法::

    python verify.py <目录> [--official <官方zip>]
"""

import argparse
import sys
import zipfile
from pathlib import Path

from winbin import is_redist, is_system, pe_imports, sha256

# 本分支重编的文件，与官方包不同是正常的。
ALLOWED_DIFFERENT = {"SpartanPort.exe", "bin/spartanport-probe.exe"}
ALLOWED_EXTRA = {"汉化说明.txt"}

# 玩家自己的东西，不属于发布包，出现在目录里是正常的。out/ 是启动器准备游戏时写的临时目录，
# 官方包同样不带、每次运行会重建。
PLAYER_PATHS = (
    "CUSA01623/", "CUSA01715/", "CUSA01720/", "CUSA01740/",
    "user/", "mods/", "out/",
    "spartanport.ini", "settings.json", "mods.json", "patches.json",
    "control-profiles.json", "gamecontrollerdb.txt", "gow3.ini",
)


def is_dll(relative: str) -> bool:
    return relative.lower().startswith("bin/") and relative.lower().endswith(".dll")


def check_imports(root: Path) -> tuple:
    """包里每个 PE 的非系统导入都必须能在包里找到。

    返回 (找不到的 (文件, DLL), 只靠 VC++ 运行库的 (文件, DLL))。
    """
    binaries = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in (".exe", ".dll")]
    available = {p.name.lower() for p in binaries}
    unresolved, redist = [], []
    for binary in binaries:
        for name in pe_imports(binary):
            if is_system(name):
                continue
            if name.lower() in available:
                continue
            entry = (binary.relative_to(root).as_posix(), name)
            if is_redist(name):
                redist.append(entry)
            else:
                unresolved.append(entry)
    return unresolved, redist


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--official", default=r"F:\Code\_upstream-3.2.1\spartanport-windows.zip")
    args = parser.parse_args()

    root = Path(args.root)
    if not root.is_dir():
        sys.exit(f"不是目录：{root}")

    official = {}
    prefix = "spartanport-windows/"
    with zipfile.ZipFile(args.official) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = info.filename[len(prefix):] if info.filename.startswith(prefix) else info.filename
            official[name] = sha256_from_zip(archive, info)

    missing, replaced, wrong = [], [], []
    checked = 0
    for name, official_digest in sorted(official.items()):
        if is_dll(name):
            continue
        checked += 1
        path = root / name
        if not path.is_file():
            missing.append(name)
            continue
        if sha256(path) == official_digest:
            continue
        if name in ALLOWED_DIFFERENT:
            replaced.append(name)
        else:
            wrong.append(name)

    unresolved, redist = check_imports(root)

    extra = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        if name in official or name in ALLOWED_EXTRA:
            continue
        if any(name == p or name.startswith(p) for p in PLAYER_PATHS):
            continue
        if is_dll(name):
            continue  # 由导入表检查负责
        extra.append(name)

    print(f"官方非 DLL 文件 {checked} 个")
    print(f"  一致          {checked - len(missing) - len(replaced) - len(wrong)}")
    print(f"  本分支替换    {len(replaced)}  {replaced}")
    if missing:
        print(f"  缺失          {len(missing)}")
        for name in missing[:20]:
            print(f"    - {name}")
    if wrong:
        print(f"  内容不同      {len(wrong)}")
        for name in wrong[:20]:
            print(f"    ! {name}")
    if extra:
        print(f"  非发布包文件  {len(extra)}（应清理或确认）")
        for name in extra[:30]:
            print(f"    ? {name}")
    if redist:
        print(f"依赖 VC++ 运行库的导入 {len(redist)} 个（官方包同样不带，选 XeSS 时才用得上）")
        for binary, name in redist[:10]:
            print(f"    ~ {binary} -> {name}")
    if unresolved:
        print(f"导入缺失      {len(unresolved)}")
        for binary, name in unresolved[:30]:
            print(f"    x {binary} -> {name}")

    if missing or wrong or unresolved:
        sys.exit(1)
    print("结果：官方内容完整，依赖齐全，只有本分支重编的程序不同")


def sha256_from_zip(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    import hashlib

    digest = hashlib.sha256()
    with archive.open(info) as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    main()
