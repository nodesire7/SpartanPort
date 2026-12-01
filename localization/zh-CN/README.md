# GBTGame 战神3 汉化分支（SpartanPort 3.2.1）

把 SpartanPort 官方 Windows 包做成中文可用的一份发布：游戏内菜单补全中文、启动器汉化、
补上 CUSA01740 的无限魔法/红魂倍率、加上作者与网盘信息，并让更新检查走多个 GitHub 代理。

上游：<https://github.com/FelipePrado0/SpartanPort>
本分支：<https://github.com/nodesire7/SpartanPort>
作者：A-FEI- · 网盘：<https://pan.gbtgame.me/>

## 这个分支不保存上游改动

和 `F:\Code\SanctuaryPort` 一样：`zh-CN` 分支上只有 `localization/zh-CN/`，上游的每个文件
都保持原样。所有汉化和修改都在**构建期**由 `build/apply.py` 写入一份纯净的上游 checkout。
好处是上游发新版时只要把 `upstream` 合进来，冲突只会出现在这一个目录里，不会跟一堆翻译
过的源文件纠缠。

`apply.py` 里的每个锚点都是必需的：上游一旦挪动某一段，脚本会立刻停下并指出是哪一处，
而不是悄悄产出一个没汉化、不会更新的启动器。

## 目录

```
localization/zh-CN/
├─ build/
│  ├─ apply.py        把汉化/作者信息/多代理更新写进上游 checkout
│  ├─ build-port.sh   在 MSYS2 CLANG64 里编 probe（补两个本机工具链的编译宏）
│  ├─ make_qr.py      离线生成网盘二维码（overlay/netdisk-qr.png）
│  └─ package.py      把编译产物装进官方 3.2.1 包，产出可发布的 zip
├─ data/port-zh.json  游戏内菜单的中文条目（按英文原文合并进 ChineseText 表）
├─ overlay/
│  ├─ update_routes.rs 多 GitHub 代理：检查更新、下载、校验和
│  └─ netdisk-qr.png   网盘二维码（构建期内嵌进启动器）
└─ patches/port-fixes.patch  CUSA01740 无限魔法/红魂倍率（既有的修改）
```

## 怎么出一次发布

```powershell
# 1. 纯净的上游 checkout（或用 git worktree）
git worktree add ..\spartanport-build windows-v3.2.1

# 2. 写入汉化
python localization\zh-CN\build\apply.py ..\spartanport-build

# 3. 编译移植版（MSYS2 CLANG64）
bash localization\zh-CN\build\build-port.sh

# 4. 编译启动器（PowerShell，在 launcher-rust 里）
cd launcher-rust; cargo build --release --locked; cd ..

# 5. 打包（官方 3.2.1 包按公布校验和校验后，只换两个程序）
python localization\zh-CN\build\package.py
```

产物在 `dist/`：`GBTGame-战神3-汉化版-3.2.1.zip` 和同名 `.sha256`。
发布标签用 `zh-CN-v3.2.1`，资产名用 `spartanport-windows.zip`（启动器的自更新按这个名字找）。

## 更新检查走多个代理

`overlay/update_routes.rs` 对每条 GitHub 请求都是「直连 → 各镜像依次重试」：

- 检查更新：先试 API 的各候选，全挂了就退回 `releases/latest` 的跳转（镜像也转得动）；
- 下载：给每个候选发一个 256 KiB 的 Range 请求量速度，按实测速度排序，逐个尝试；
- 校验：每个候选下完仍要通过发布包自带的 SHA-256 才算成功。

镜像列表默认 `ghfast.top`、`gh-proxy.org`、`ghproxy.net`、`github.moeyy.xyz`，
可以用环境变量覆盖：

```powershell
$env:SPARTAN_GITHUB_MIRRORS = "https://ghfast.top,https://gh-proxy.org"
```

## 本机工具链的两个坑

`build-port.sh` 已经处理好，这里记下来免得下次又踩：

1. MSYS2 的 libc++ 19 仍把 `std::jthread` / `std::stop_token` 标成实验特性，3.2.1 的纹理
   缓存和绘制管线用到了，所以要 `-D_LIBCPP_ENABLE_EXPERIMENTAL`。
2. 本机 mingw-w64 头文件默认 `_WIN32_WINNT=0x0603`，而 `IOFile::GetFileMapping` 用了
   `CreateFileMapping2`（Windows 10 1809+ 才声明），所以要
   `-D_WIN32_WINNT=0x0A00 -DNTDDI_VERSION=0x0A000006`。

CMake 只在第一次配置时读 `CXXFLAGS`，所以脚本会在宏变化时丢掉 `out/gpu` 重新配置。

## 跟上游同步

```bash
git fetch upstream
git checkout zh-CN
git merge upstream/main          # 或者某个 windows-vX.Y.Z 标签
python localization/zh-CN/build/apply.py ..    # 锚点变了会立刻报错
```

上游发布新标签后，把 `data/port-zh.json` 里新增的英文条目补上译文即可；上游已经翻好的
条目会保留在它自己的位置。
