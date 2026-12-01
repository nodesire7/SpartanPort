"""核对一个目录是不是「官方 3.2.1 发布版 + 本分支的两个程序」。

用来防止两件事：装歪了（少了官方文件、混进旧版本残留），以及打包时漏文件。默认只把
``SpartanPort.exe``（本分支的启动器）和 ``bin/spartanport-probe.exe``（本分支重编的 probe）
当作允许不同，另外 ``汉化说明.txt`` 是本分支新增的。

用法::

    python verify.py <目录> [--official <官方zip>] [--allow 额外允许不同的相对路径 ...]
"""

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

# 本分支重编/新增的文件，与官方包不同是正常的。
ALLOWED_DIFFERENT = {
    "SpartanPort.exe",
    "bin/spartanport-probe.exe",
}
ALLOWED_EXTRA = {"汉化说明.txt"}

# 玩家自己的东西，不属于发布包，出现在目录里是正常的。
PLAYER_PATHS = (
    "CUSA01623/",
    "CUSA01715/",
    "CUSA01720/",
    "CUSA01740/",
    "user/",
    "mods/",
    "spartanport.ini",
    "settings.json",
    "mods.json",
    "patches.json",
    "control-profiles.json",
    "gamecontrollerdb.txt",
    "gow3.ini",
)


def digest(handle) -> str:
    sha = hashlib.sha256()
    for chunk in iter(lambda: handle.read(1 << 20), b""):
        sha.update(chunk)
    return sha.hexdigest()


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
            official[name] = digest(archive.open(info))

    missing, replaced, wrong = [], [], []
    for name, official_digest in sorted(official.items()):
        path = root / name
        if not path.is_file():
            missing.append(name)
            continue
        actual = digest(path.open("rb"))
        if actual == official_digest:
            continue
        if name in ALLOWED_DIFFERENT:
            replaced.append(name)
        else:
            wrong.append(name)

    extra = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(root).as_posix()
        if name in official or name in ALLOWED_EXTRA:
            continue
        if any(name == p or name.startswith(p) for p in PLAYER_PATHS):
            continue
        extra.append(name)

    print(f"官方文件 {len(official)} 个")
    print(f"  一致          {len(official) - len(missing) - len(replaced) - len(wrong)}")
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

    if missing or wrong:
        sys.exit(1)
    print("结果：官方 3.2.1 内容完整，只有本分支的两个程序不同")


if __name__ == "__main__":
    main()
