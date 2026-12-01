"""把本分支编译出来的两个程序装进官方 3.2.1 发布包，产出可直接分发的 zip。

只替换真正重编过的文件，其余（DLL、fsr4_shaders、XeSS、补丁表、文档、授权）原样取自官方
包，并先按官方公布的 SHA-256 校验一遍。这样发布里的支撑文件与上游逐字节一致，不会因为本地
少拉一个模型或 SDK 就发出一个坏包。

用法::

    python package.py                       # 用默认路径
    python package.py --official <zip> --probe <exe> --launcher <exe> --out <dir>
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent

# 官方 windows-v3.2.1 的 spartanport-windows.zip，发布说明里逐字公布的校验和。
OFFICIAL_SHA256 = "9ecab74c862eb4218e4fe084646d388305cfd7e8ef4c9f0584d548c800a62942"
VERSION = "3.2.1"
RELEASE_TAG = f"zh-CN-v{VERSION}"
PACKAGE_NAME = f"GBTGame-战神3-汉化版-{VERSION}"

NOTE = f"""GBTGame 战神3 PC版 汉化版 · SpartanPort {VERSION}
========================================================

汉化作者：A-FEI-
网盘：https://pan.gbtgame.me/（随启动器内嵌二维码，可直接扫码）

这个包是什么
------------
官方 SpartanPort {VERSION}（windows-v{RELEASE_TAG}）+ 本分支的汉化和修复。
除了下面列出的两个程序，其余文件与官方 windows-v{VERSION} 发布包逐字节一致。

怎么用
------
1. 把本包解压到 SpartanPort 所在的游戏目录（选择游戏根目录即可）。
2. 运行 SpartanPort.exe。
3. 第一次启动会重建游戏内菜单补丁，可能重建着色器缓存，短时卡顿正常。

本分支改了什么
--------------
- 游戏内菜单中文补全：新增/修正一批中文条目（菜单确认键、自由镜头、音频、超分、
  奖杯、着色器提示等）。
- CUSA01740 v01.01 修复：无限魔法补上钩子（日志 Cheats: magic ready），
  红魂倍率同时支持该版本的 setter 写法（日志 Red orbs: live multiplier ready）。
- 启动器界面汉化 + 「高级 → 汉化」一栏：作者、网盘入口、网盘二维码。
- 更新检查默认开启，并且可以通过多个 GitHub 代理地址检查更新、下载发布包
  （镜像可访问性差的网络也能更新）。镜像顺序可用环境变量
  SPARTAN_GITHUB_MIRRORS 覆盖，逗号分隔。

更新从哪来
----------
本分支的发布页：https://github.com/nodesire7/SpartanPort/releases
上游原始项目：https://github.com/FelipePrado0/SpartanPort

不会动你的
----------
user\\（存档）、mods\\（模组）、spartanport.ini、settings.json、mods.json、
patches.json、control-profiles.json、gamecontrollerdb.txt。

上游与许可
----------
SpartanPort：FelipePrado0（https://github.com/FelipePrado0/SpartanPort）
本汉化分支：A-FEI-（https://github.com/nodesire7/SpartanPort）
项目及奖杯界面文本沿用上游许可，完整许可见 LICENSE。
与 Sony Interactive Entertainment、Santa Monica Studio 无关。
God of War 是 Sony Interactive Entertainment 的商标。
"""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def strip_debug(source: Path, target: Path) -> None:
    """和官方打包一样去掉调试信息；找不到 llvm-strip 时原样复制。"""
    llvm_strip = shutil.which("llvm-strip") or r"F:\Soft\MSYS2\clang64\bin\llvm-strip.exe"
    if Path(llvm_strip).is_file():
        result = subprocess.run(
            [str(llvm_strip), "--strip-debug", "-o", str(target), str(source)],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return
        print(f"llvm-strip 失败（{result.stderr.strip()}），改为原样复制", file=sys.stderr)
    shutil.copy2(source, target)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--official", default=r"F:\Code\_upstream-3.2.1\spartanport-windows.zip")
    parser.add_argument("--probe", default=str(ROOT / "out" / "spartanport-probe.exe"))
    parser.add_argument(
        "--launcher",
        default=str(ROOT / "launcher-rust" / "target" / "release" / "spartanport-launcher.exe"),
    )
    parser.add_argument("--out", default=str(ROOT / "dist"))
    args = parser.parse_args()

    official = Path(args.official)
    probe = Path(args.probe)
    launcher = Path(args.launcher)
    dist = Path(args.out)

    for path, label in ((official, "官方包"), (probe, "probe"), (launcher, "启动器")):
        if not path.is_file():
            sys.exit(f"缺少{label}：{path}")

    digest = sha256(official)
    if digest != OFFICIAL_SHA256:
        sys.exit(f"官方包校验和不符：{digest}（应为 {OFFICIAL_SHA256}）")

    stage = dist / "stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    with zipfile.ZipFile(official) as archive:
        archive.extractall(stage)
    package = stage / "spartanport-windows"
    if not (package / "SpartanPort.exe").is_file():
        sys.exit("官方包里找不到 SpartanPort.exe，布局变了")

    shutil.copy2(launcher, package / "SpartanPort.exe")
    strip_debug(probe, package / "bin" / "spartanport-probe.exe")
    (package / "汉化说明.txt").write_text(NOTE, encoding="utf-8", newline="\r\n")

    archive_path = dist / f"{PACKAGE_NAME}.zip"
    archive_path.unlink(missing_ok=True)
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(package.rglob("*")):
            if path.is_file():
                archive.write(path, Path("spartanport-windows") / path.relative_to(package))
    checksum = sha256(archive_path)
    (dist / f"{archive_path.name}.sha256").write_text(
        f"{checksum}  {archive_path.name}\n", encoding="utf-8"
    )
    print(f"{archive_path}  {archive_path.stat().st_size / 1048576:.1f} MiB")
    print(f"  sha256 {checksum}")
    print(f"  发布标签应为 {RELEASE_TAG}")


if __name__ == "__main__":
    main()
