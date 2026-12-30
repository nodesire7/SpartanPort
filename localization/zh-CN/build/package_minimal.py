"""Package the official runtime unchanged; replace only the localized native launcher."""

import argparse
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

LOCALIZATION = Path(__file__).resolve().parents[1]
SPEC = json.loads((LOCALIZATION / 'release.json').read_text(encoding='utf-8'))
PROTECTED = {'user', 'out', 'mods', 'settings.json', 'spartanport.ini', 'gow3.ini', 'mods.json', 'mods_presets.json',
             'patches.json', 'control-profiles.json', 'gamecontrollerdb.txt', 'trophies.dat', 'last_run.log', 'last_run.jsonl'}


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def note():
    return f'''GBTGame 战神3 PC版 · SpartanPort {SPEC["version"]} 汉化版
========================================================

上游作者：FelipePrado0
汉化作者：A-FEI-
网盘：https://pan.gbtgame.me/

本包以官方 {SPEC["upstream_tag"]} 为基础，只补充启动器中文、作者信息和网盘入口与二维码。
启动器界面、功能、默认设置和运行时均跟随上游。bin 下的程序和运行库全部使用官方原件。
没有沿用旧汉化版的作弊修复、自定义功能和多镜像更新实现。

本次同时修复反馈的关闭失效：明确选择关闭的血条和金手指不再被旧配置覆盖；退出游戏后重新读取游戏内开关，同时保留其他未保存草稿。

更新与使用
----------
旧汉化版 3.2.1：在启动器检查更新，选择 {SPEC["version"]} 安装。
手动更新：先退出游戏和启动器，将本包解压覆盖到 SpartanPort.exe 所在目录，再运行 SpartanPort.exe。
更新保留 user、mods、配置档与映射。包中不包含玩家配置和游戏文件。

「启动器」设置页可查看汉化作者、打开网盘和扫描二维码。
游戏内菜单快捷键跟随上游，3.4.0 为 F1；手柄为 R3 + L2。

更新源：https://github.com/{SPEC["release_repo"]}/releases
上游：https://github.com/{SPEC["upstream_repo"]}
上游版本源码：{SPEC["upstream_commit"]}

项目许可见 LICENSE；此汉化版本与 Sony Interactive Entertainment、Santa Monica Studio 无关。
'''


def package(official, launcher, output):
    if sha(official) != SPEC['upstream_sha256']:
        raise ValueError('Official package differs from the pinned upstream checksum')
    if launcher.read_bytes()[:2] != b'MZ':
        raise ValueError('Launcher is not a Windows executable')
    output.mkdir(parents=True, exist_ok=True)
    target = output / SPEC['asset']
    with zipfile.ZipFile(official) as original:
        files = original.infolist()
        launchers = [entry.filename for entry in files if PurePosixPath(entry.filename).name == 'SpartanPort.exe']
        if len(launchers) != 1:
            raise ValueError('The official package must contain one launcher')
        launcher_name = launchers[0]
        prefix = str(PurePosixPath(launcher_name).parent)
        prefix = '' if prefix == '.' else prefix + '/'
        localized = launcher.read_bytes()
        seen = set()
        with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for member in files:
                path = PurePosixPath(member.filename)
                if path.is_absolute() or '..' in path.parts or '\\' in member.filename or ':' in member.filename:
                    raise ValueError(f'Unsafe archive path: {member.filename}')
                if not member.is_dir():
                    relative = member.filename.removeprefix(prefix)
                    parts = PurePosixPath(relative).parts
                    if any(part.casefold() in PROTECTED for part in parts) or parts[0].upper().startswith('CUSA'):
                        raise ValueError(f'Package contains player-owned files: {relative}')
                    if relative.casefold() in seen:
                        raise ValueError(f'Duplicate Windows file: {relative}')
                    seen.add(relative.casefold())
                archive.writestr(copy.copy(member), localized if member.filename == launcher_name else original.read(member), compresslevel=6)
            archive.writestr(prefix + '汉化说明.txt', note().encode('utf-8-sig'))
    with zipfile.ZipFile(official) as original, zipfile.ZipFile(target) as localized:
        changed = [name for name in original.namelist() if original.read(name) != localized.read(name)]
        if changed != [launcher_name]:
            raise ValueError(f'Unexpected changed upstream files: {changed}')
        added = set(localized.namelist()) - set(original.namelist())
        if added != {prefix + '汉化说明.txt'}:
            raise ValueError(f'Unexpected additions: {added}')
        for name in ('bin/spartanport-probe.exe', 'Play SpartanPort.exe'):
            if original.read(prefix + name) != localized.read(prefix + name):
                raise ValueError(f'Official runtime changed: {name}')
    digest = sha(target)
    target.with_name(target.name + '.sha256').write_text(f'{digest} *{target.name}\n', encoding='utf-8')
    (output / 'release-windows.json').write_text(json.dumps({'channel': 'release', 'version': SPEC['version']}) + '\n', encoding='utf-8')
    (output / '汉化说明.txt').write_text(note(), encoding='utf-8-sig')
    report = {'version': SPEC['version'], 'upstream_commit': SPEC['upstream_commit'],
              'asset': target.name, 'sha256': digest, 'official_files': len(files), 'changed': changed,
              'added': sorted(added), 'runtime_identical': True, 'player_files_in_package': False}
    (output / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--official', type=Path, required=True)
    parser.add_argument('--launcher', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    package(args.official.resolve(), args.launcher.resolve(), args.output.resolve())
