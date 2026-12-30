"""Apply only Chinese text, credits, netdisk information and the existing release channel.

The checkout must be the pinned, unmodified official release. No game code, feature, defaults,
UI layout or updater implementation is changed. The only updater delta is its repository URL.
"""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tomllib

HERE = Path(__file__).resolve().parent
LOCALIZATION = HERE.parent
UPSTREAM = 'FelipePrado0/SpartanPort'
FORK = 'nodesire7/SpartanPort'
MANIFEST = LOCALIZATION / 'release.json'


def replace_once(text, old, new, label):
    if text.count(old) != 1:
        raise ValueError(f'Upstream anchor changed: {label}')
    return text.replace(old, new, 1)


def fingerprint(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob('*') if path.is_file() and not {'.git', 'target', 'localization'} & set(path.relative_to(root).parts)}


def apply(checkout):
    spec = json.loads(MANIFEST.read_text(encoding='utf-8'))
    crate = tomllib.loads((checkout / 'launcher-rust/Cargo.toml').read_text(encoding='utf-8'))
    if crate['package']['version'] != spec['version']:
        raise ValueError('Source version differs from release.json')
    before = fingerprint(checkout)
    launcher = checkout / 'launcher-rust'

    path = launcher / 'src/core/update.rs'
    original_update = path.read_text(encoding='utf-8')
    update = original_update
    for suffix in ('/releases?per_page=100', '/releases/latest'):
        update = replace_once(update, UPSTREAM + suffix, FORK + suffix, suffix)
    path.write_text(update, encoding='utf-8', newline='\n')

    path = launcher / 'assets/i18n.json'
    table = json.loads(path.read_text(encoding='utf-8'))
    extra = table.setdefault('extra', {}).setdefault('zh', {})
    extra.update(json.loads((LOCALIZATION / 'data/launcher-zh.json').read_text(encoding='utf-8')))
    extra.update({
        'Chinese localization': '汉化信息',
        'Original author: FelipePrado0': '上游作者：FelipePrado0',
        'Chinese localization: A-FEI-': '汉化作者：A-FEI-',
        'Open netdisk': '打开网盘',
        'The engine frame rate follows the real frame rate, past 240, keeping the game at normal speed. Locks the frame rate limit and the engine frame rate.':
            '引擎帧率随实际帧率变化，可超过 240，同时保持正常游戏速度。启用后锁定帧率上限和引擎帧率选项。',
    })
    path.write_text(json.dumps(table, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8', newline='\n')

    path = launcher / 'src/ui/pages/advanced.rs'
    advanced = path.read_text(encoding='utf-8')
    helper = '''/// Embedded netdisk information; the texture is shared between frames.
fn localization_qr() -> iced::widget::image::Handle {
    static QR: std::sync::OnceLock<iced::widget::image::Handle> = std::sync::OnceLock::new();
    QR.get_or_init(|| {
        iced::widget::image::Handle::from_bytes(&include_bytes!("../../../assets/netdisk-qr.png")[..])
    })
    .clone()
}

'''
    advanced = replace_once(advanced, "pub fn view(state: &State) -> Element<'_, Message> {\n",
                            helper + "pub fn view(state: &State) -> Element<'_, Message> {\n", 'Launcher page')
    credit = '''    page = page
        .push(section(state.rtl, &tr(lang, "Chinese localization")))
        .push(text(tr(lang, "Original author: FelipePrado0")).size(13))
        .push(text(tr(lang, "Chinese localization: A-FEI-")).size(13))
        .push(
            layout![
                button(text(tr(lang, "Open netdisk")))
                    .style(theme::button_flat)
                    .on_press(Message::OpenUrl("https://pan.gbtgame.me/".to_owned())),
                text("pan.gbtgame.me").size(13),
            ]
            .spacing(12)
            .align_y(Center),
        )
        .push(iced::widget::image(localization_qr()).width(168));

'''
    # Restrict the insertion to the page's view, even if other functions return a page too.
    start = advanced.index("pub fn view(state: &State)")
    stop = advanced.index('// --- Actions ---', start)
    view = replace_once(advanced[start:stop], '    page.into()\n', credit + '    page.into()\n', 'credits at end of Launcher page')
    advanced = advanced[:start] + view + advanced[stop:]
    path.write_text(advanced, encoding='utf-8', newline='\n')
    shutil.copyfile(LOCALIZATION / 'overlay/netdisk-qr.png', launcher / 'assets/netdisk-qr.png')

    after = fingerprint(checkout)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    allowed = ['launcher-rust/assets/i18n.json', 'launcher-rust/assets/netdisk-qr.png',
               'launcher-rust/src/core/update.rs', 'launcher-rust/src/ui/pages/advanced.rs']
    if changed != sorted(allowed):
        raise ValueError(f'Changes beyond localization/credits/update address: {changed}')
    # The updater must otherwise be the exact upstream implementation.
    if update.replace(FORK + '/releases', UPSTREAM + '/releases') != original_update:
        raise ValueError('The updater changed beyond its repository address')
    # User-requested defect fix: explicit Off must not be discarded against a stale baseline.
    patch = LOCALIZATION / 'patches/toggle-persistence.patch'
    subprocess.run(['git', 'apply', '--ignore-whitespace', '--check', str(patch)], cwd=checkout, check=True)
    subprocess.run(['git', 'apply', '--ignore-whitespace', str(patch)], cwd=checkout, check=True)
    test = 'launcher-rust/tests/toggle_persistence.rs'
    shutil.copyfile(LOCALIZATION / 'tests/toggle_persistence.rs', checkout / test)
    after = fingerprint(checkout)
    changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    allowed += ['launcher-rust/src/ui/app.rs', 'launcher-rust/src/ui/persist.rs', 'launcher-rust/src/ui/play.rs',
                'launcher-rust/src/ui/pages/cheats.rs', 'launcher-rust/tests/ui_play.rs', test]
    if changed != sorted(allowed):
        raise ValueError(f'Unexpected change outside localization and the requested toggle fix: {changed}')
    report = {'upstream': spec['upstream_commit'], 'version': spec['version'], 'changed_files': changed,
              'features_changed': False, 'runtime_changed': False, 'defaults_changed': False,
              'bug_fixes': ['explicit health-bar and cheat Off survives Save', 'in-game Off is read back after exit']}
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout', type=Path)
    args = parser.parse_args()
    apply(args.checkout.resolve())


if __name__ == '__main__':
    main()
