# 上游同步汉化版

上游作者：FelipePrado0。汉化作者：A-FEI-。网盘：https://pan.gbtgame.me/。

`release.json` 固定官方稳定版的标签、提交和 ZIP 的 SHA-256。构建从该提交单独检出，
只补启动器中文、作者与网盘信息、二维码；更新器只更换既有汉化仓库的两个地址。
界面、功能、默认值及运行时均跟随上游。旧作弊补丁、多镜像实现和 WPF 界面不参与构建。

按用户追加反馈，仅额外携带 `patches/toggle-persistence.patch`：修复明确关闭的血条/金手指
被旧基准值忽略，以及游戏退出后启动器不读取游戏内开关的问题。它只改启动器的配置保存和
读取，不改原生运行时，不新增功能。`tests/toggle_persistence.rs` 和补丁内的实际退出测试覆盖此行为。

## 构建

1. 将 `release.json` 对应的官方提交检出到独立目录 `upstream`。
2. `python localization/zh-CN/build/apply_minimal.py upstream`。
3. 在 `upstream/launcher-rust` 用固定 Rust 工具链和 MSVC 构建。设置
   `SPARTAN_RELEASE_TAG=zh-CN-v3.4.0`，执行 `cargo build --release --locked --bin spartanport-launcher`。
4. 下载官方 ZIP 并打包：

```powershell
python localization/zh-CN/build/package_minimal.py --official downloads/spartanport-windows.zip --launcher upstream/launcher-rust/target/release/spartanport-launcher.exe --output dist
```

官方文件全部保留，只有 `SpartanPort.exe` 可变化，另加 `汉化说明.txt`。
`bin/spartanport-probe.exe` 和全部 DLL 均使用官方原件；不重编、不混搭。
包中不含玩家配置、模组、存档和游戏文件。校验报告为 `dist/verification.json`。

## 发布和旧版更新

`.github/workflows/zh-cn-release.yml` 根据固定版本构建、测试并发布。
修改固定版本后推送到 `zh-CN`，或手动运行工作流。先上传全部资源，再把草稿发布为稳定版。

保留发布源 `nodesire7/SpartanPort`，标签为 `zh-CN-v3.4.0`，资源名为
`spartanport-windows.zip`、`spartanport-windows.zip.sha256`、`release-windows.json`。
旧汉化版 3.2.1 能解析该标签并升级到 3.4.0，无需先手动安装过渡启动器。

以后同样只更新上游固定版本并补中文。上游更改界面锚点或包结构时构建会明确失败。
