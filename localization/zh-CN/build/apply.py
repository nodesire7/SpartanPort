"""把汉化、作者信息和多代理更新写进一份纯净的上游 checkout，然后再编译。

和 ``F:\\Code\\SanctuaryPort`` 的做法一致：这个分支不保存任何上游文件的改动，所有改动都在
构建期由本脚本写入。上游一旦挪动下面任何一个锚点，脚本立刻停下并说明哪一处变了，而不是
悄悄产出没有汉化、不会更新的启动器。

做四件事：

* **更新** —— 更新地址指向本分支的仓库，检查更新和下载都走多个 GitHub 镜像，并在 API 被
  限流/拦截时退回发布页跳转（``overlay/update_routes.rs``）。
* **作者信息** —— 高级页新增「汉化」一栏：作者 A-FEI-、网盘地址、网盘二维码（图片随启动器
  内嵌，扫描指向 pan.gbtgame.me）。
* **默认值** —— 打开启动器就检查更新，玩家不必自己去翻开关。
* **游戏内汉化与修复** —— 游戏内菜单的中文补完（``data/port-zh.json`` 按英文原文合并进
  ``ChineseText`` 表），以及 CUSA01740 的无限魔法/红魂倍率修复（``patches/port-fixes.patch``）。

用法::

    python apply.py CHECKOUT_DIR
"""

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OVERLAY = HERE.parent / "overlay"
PATCHES = HERE.parent / "patches"

UPSTREAM_REPO = "FelipePrado0/SpartanPort"
FORK_REPO = "nodesire7/SpartanPort"

AUTHOR = "A-FEI-"
NETDISK_URL = "https://pan.gbtgame.me/"
NETDISK_LABEL = "pan.gbtgame.me"
CREDIT_LINE = f"汉化作者：{AUTHOR}   ·   GBTGAME 网盘  {NETDISK_LABEL}"
QR_ASSET = "netdisk-qr.png"

UPDATE_RS = "launcher-rust/src/core/update.rs"
ROUTES_RS = "launcher-rust/src/core/update_routes.rs"
APP_RS = "launcher-rust/src/ui/app.rs"
ADVANCED_RS = "launcher-rust/src/ui/pages/advanced.rs"
CATALOG_RS = "launcher-rust/src/core/catalog.rs"
UI_LANGUAGE_H = "gpu/shim/spartanport_ui_language.h"
ASSETS = "launcher-rust/assets"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"锚点「{what}」出现 {count} 次（应为 1 次）：上游改变了这一段")
    return text.replace(old, new, 1)


def rust_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def apply_update(checkout: Path) -> None:
    """更新地址指向本分支，检查与下载都走镜像。"""
    source = checkout / UPDATE_RS
    text = read(source)

    text = replace_once(
        text,
        f"https://api.github.com/repos/{UPSTREAM_REPO}/releases?per_page=100",
        f"https://api.github.com/repos/{FORK_REPO}/releases?per_page=100",
        "发布列表 API",
    )
    text = replace_once(
        text,
        f"https://github.com/{UPSTREAM_REPO}/releases/latest",
        f"https://github.com/{FORK_REPO}/releases/latest",
        "最新发布页",
    )

    anchor = "use crate::core::release::{self, ReleaseId};\n"
    if "#[path = \"update_routes.rs\"]" not in text:
        text = replace_once(
            text,
            anchor,
            anchor + "\n#[path = \"update_routes.rs\"]\nmod routes;\n",
            "update 模块的导入",
        )

    text = replace_once(
        text,
        """pub fn list_releases(windows: bool) -> Result<Vec<release::Release>, UpdateError> {
    let (mut reader, _) = get(
        RELEASES_API,
        Some("application/vnd.github+json"),
        Some(Duration::from_secs(15)),
    )?;
    let mut text = String::new();
    reader.read_to_string(&mut text)?;
    let json = serde_json::from_str(&text).map_err(|e| UpdateError::Json(e.to_string()))?;
    release::parse_releases(&json, windows)
}""",
        """pub fn list_releases(windows: bool) -> Result<Vec<release::Release>, UpdateError> {
    routes::list_releases(windows)
}""",
        "发布列表的取法",
    )

    text = replace_once(
        text,
        """    let expected = release_checksum(url).ok();
    download(url, &archive, expected.as_deref(), report).map_err(text)?;""",
        """    let urls = routes::candidates(url);
    let expected = routes::checksum(&urls).ok();
    routes::download_zip(&urls, &archive, expected.as_deref(), report).map_err(text)?;""",
        "Windows 包的下载",
    )

    write(source, text)
    write(checkout / ROUTES_RS, read(OVERLAY / "update_routes.rs"))
    print(f"更新：发布取 {FORK_REPO}，镜像 + 发布页回退")


def apply_branding(checkout: Path) -> None:
    """高级页的「汉化」一栏：作者、网盘、二维码。"""
    app = checkout / APP_RS
    text = read(app)

    text = replace_once(
        text,
        "use crate::core::desktop::{linux_tools, open_path, LinuxTools};",
        "use crate::core::desktop::{linux_tools, open_path, open_url, LinuxTools};",
        "app.rs 的桌面导入",
    )
    text = replace_once(
        text,
        "    /// Makes the folder when it is missing, then opens it (Python `open_path`).\n    OpenFolder(PathBuf),\n",
        "    /// Makes the folder when it is missing, then opens it (Python `open_path`).\n"
        "    OpenFolder(PathBuf),\n"
        "    /// 打开 GBTGAME 网盘（本分支添加；上游没有这个入口）。\n"
        "    OpenNetdisk,\n",
        "Message 列表",
    )
    text = replace_once(
        text,
        "        Message::OpenFolder(folder) => {\n",
        "        Message::OpenNetdisk => {\n"
        f"            let _ = open_url({rust_string(NETDISK_URL)});\n"
        "        }\n"
        "        Message::OpenFolder(folder) => {\n",
        "OpenFolder 的处理",
    )
    write(app, text)

    advanced = checkout / ADVANCED_RS
    page = read(advanced)
    # 二维码的 Handle 只在第一次用到时创建，之后每帧复用：`view` 每帧都会跑，如果每次都
    # `Handle::from_bytes`，iced 就每帧重新上传一张纹理，画面会一直闪。home.rs 的 key art
    # 也是这么缓存的。
    # 图片由 `include_bytes!` 内嵌，路径相对于 advanced.rs：pages -> ui -> src -> launcher-rust。
    qr_helper = f"""/// 网盘二维码。纹理只上传一次，之后复用同一个 Handle。
fn netdisk_qr() -> iced::widget::image::Handle {{
    static QR: std::sync::OnceLock<iced::widget::image::Handle> = std::sync::OnceLock::new();
    QR.get_or_init(|| {{
        iced::widget::image::Handle::from_bytes(&include_bytes!("../../../assets/{QR_ASSET}")[..])
    }})
    .clone()
}}

"""
    page = replace_once(
        page,
        "pub fn view(state: &State) -> Element<'_, Message> {\n",
        qr_helper + "pub fn view(state: &State) -> Element<'_, Message> {\n",
        "高级页 view 的签名",
    )
    qr_block = f"""    // 汉化与作者信息（本分支添加；上游没有这一块）
    page = page
        .push(section(state.rtl, "汉化"))
        .push(text({rust_string(CREDIT_LINE)}))
        .push(
            layout([
                Element::from(
                    button(text({rust_string("打开网盘")})).on_press(Message::OpenNetdisk),
                ),
                Element::from(text({rust_string(NETDISK_URL)})),
            ])
            .spacing(12)
            .align_y(Center),
        )
        .push(
            iced::widget::image(netdisk_qr()).width(iced::Length::Fixed(168.0)),
        );

"""
    page = replace_once(
        page,
        "    // A plain section, last on the page (R93; the Python folded it away).\n",
        qr_block + "    // A plain section, last on the page (R93; the Python folded it away).\n",
        "高级页末尾",
    )
    write(advanced, page)

    qr = OVERLAY / QR_ASSET
    if not qr.is_file():
        raise SystemExit(f"缺少二维码图片：{qr}（运行 build/make_qr.py 生成）")
    (checkout / ASSETS).mkdir(parents=True, exist_ok=True)
    (checkout / ASSETS / QR_ASSET).write_bytes(qr.read_bytes())
    print(f"作者信息：{CREDIT_LINE} + 网盘入口与二维码")


I18N_JSON = "launcher-rust/assets/i18n.json"


def apply_launcher(checkout: Path) -> None:
    """补上启动器界面缺的中文（`data/launcher-zh.json`，按英文原文合并）。

    上游的 `zh` 表已经很全，但控制/手柄那几页有一部分只有英文。查表顺序是
    `extra[lang]` → 位置表 → 代码里的自带表，所以写进 `extra.zh` 一定能覆盖到，而且
    不会碰到别的语言。
    """
    path = checkout / I18N_JSON
    table = json.loads(read(path))
    translations = json.loads(read(DATA / "launcher-zh.json"))

    extra = table.setdefault("extra", {})
    zh = dict(extra.get("zh", {}))
    overridden = sum(1 for english in translations if english in zh)
    zh.update(translations)
    extra["zh"] = zh
    write(path, json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f"启动器中文：{len(translations)} 条（覆盖已有 {overridden} 条），extra.zh 共 {len(zh)} 条")


SNAPSHOTS = "launcher-rust/snapshots"


def apply_snapshots(checkout: Path) -> None:
    """高级页多了「汉化」一栏，像素快照自然和上游不同，用本分支的参考图覆盖。

    上游的快照测试（`cargo test --test ui_snapshots`）只在 Windows 上比对像素，参考图是
    本机字体渲染出来的；换机器时要重新生成，否则这一页会因为字体差异而报错。
    """
    source = HERE.parent / "snapshots"
    files = sorted(source.glob("advanced-*.png"))
    if not files:
        raise SystemExit(f"缺少高级页快照参考图：{source}")
    target = checkout / SNAPSHOTS
    target.mkdir(parents=True, exist_ok=True)
    for file in files:
        (target / file.name).write_bytes(file.read_bytes())
    print(f"快照：高级页参考图覆盖 {len(files)} 张")


def apply_defaults(checkout: Path) -> None:
    """打开启动器就检查更新。"""
    catalog = checkout / CATALOG_RS
    text = read(catalog)
    text = replace_once(
        text,
        'app("check_updates", Flag, Bool(false), None),',
        'app("check_updates", Flag, Bool(true), None),',
        "检查更新的默认值",
    )
    write(catalog, text)
    print("默认值：打开启动器即检查更新")


def apply_port_translations(checkout: Path) -> None:
    """把中文条目按英文原文合并进游戏内菜单的翻译表。

    表里已有的英文按本分支的译法覆盖（那是既有修改），没有的追加到表尾。上游新增的译文
    仍然保留在它自己的位置，所以上游改动不会把汉化冲掉。
    """
    target = checkout / UI_LANGUAGE_H
    lines = read(target).splitlines()

    start = next(
        (i for i, line in enumerate(lines) if "ChineseText[] = {" in line), None
    )
    if start is None:
        raise SystemExit("找不到 ChineseText 表；上游改变了游戏内菜单的翻译方式")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() == "};"), None)
    if end is None:
        raise SystemExit("ChineseText 表没有结束的 `};`")

    entry = re.compile(r'^\s*\{"((?:[^"\\]|\\.)*)",\s*"((?:[^"\\]|\\.)*)"\},?\s*$')
    existing = {}
    for index in range(start + 1, end):
        match = entry.match(lines[index])
        if match:
            existing[match.group(1)] = index

    translations = json.loads(read(DATA / "port-zh.json"))
    appended = []
    replaced = 0
    for english, chinese in translations.items():
        line = "    {" + rust_string(english) + ", " + rust_string(chinese) + "},"
        if english in existing:
            lines[existing[english]] = line
            replaced += 1
        else:
            appended.append(line)

    lines[end:end] = appended
    write(target, "\n".join(lines) + "\n")
    print(f"游戏内汉化：覆盖 {replaced} 条，新增 {len(appended)} 条，共 {len(translations)} 条")


def apply_port_fixes(checkout: Path) -> None:
    """既有的 CUSA01740 修复（无限魔法 / 红魂倍率 / 多签名站点）。"""
    patch = PATCHES / "port-fixes.patch"
    check = subprocess.run(
        ["git", "-C", str(checkout), "apply", "--check", str(patch)],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0:
        raise SystemExit(
            "port-fixes.patch 打不上了，上游改了这些函数：\n" + check.stderr.strip()
        )
    subprocess.run(
        ["git", "-C", str(checkout), "apply", str(patch)], check=True, text=True
    )
    print("既有修复：CUSA01740 无限魔法 / 红魂倍率")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("用法：python apply.py CHECKOUT_DIR")
    checkout = Path(sys.argv[1]).resolve()
    if not (checkout / "launcher-rust/Cargo.toml").is_file():
        sys.exit(f"这不是上游 checkout：{checkout}")
    if (checkout / ROUTES_RS).exists() or FORK_REPO in read(checkout / UPDATE_RS):
        sys.exit(
            f"{checkout} 已经应用过汉化，锚点会找不到。"
            "请用干净的 checkout（git worktree 或 git checkout -- .）重新构建。"
        )
    apply_update(checkout)
    apply_branding(checkout)
    apply_launcher(checkout)
    apply_snapshots(checkout)
    apply_defaults(checkout)
    apply_port_translations(checkout)
    apply_port_fixes(checkout)
    print("汉化覆盖层已写入")


if __name__ == "__main__":
    main()
