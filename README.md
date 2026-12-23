# 拾语 Shiyu

**划词即译，听见世界。**

Windows x64 2.1.0 新增 OpenAI 翻译，支持保留 DeepSeek 配置并随时切换。安装包约 769 KiB。[查看设置和升级说明](docs/windows-rust.md)。

拾语是一款支持 Windows、macOS 和 Ubuntu 的桌面翻译与朗读工具。阅读英文文档时，选中一句话，触发快捷键或长按中键，就能在鼠标旁查看译文。点一下原文或译文的朗读按钮，就能听到对应的发音。

[GitHub 下载](https://github.com/caojiafeng76/shiyu/releases/tag/v1.3.0) · [Gitee 下载](https://gitee.com/caojiafeng/shiyu/releases/tag/v1.3.0) · [首次设置](#首次设置) · [安装与权限详解](docs/installation.md) · [更新记录](CHANGELOG.md)

[![点击观看拾语宣传片《划词即译，听见世界》](promo/output/shiyu-cover.png)](https://gitee.com/caojiafeng/shiyu/raw/main/promo/output/shiyu-web.mp4)

[▶ 观看 30 秒宣传片](https://gitee.com/caojiafeng/shiyu/raw/main/promo/output/shiyu-web.mp4) · [下载 1080p 原片（MP4，20.6 MB）](https://raw.githubusercontent.com/caojiafeng76/shiyu/main/promo/output/shiyu-promo.mp4)

## 下载 Windows 2.1.0、macOS 和 Ubuntu 1.3.0

新版采用冰蓝与青绿的磨砂玻璃界面，手动翻译、划词浮窗和设置随系统切换深浅色。应用和安装包已统一改名为 **拾语 Shiyu**。从旧版 Fanyi 升级前请先退出应用，保留原有配置，详见[升级指南](docs/installation.md)。

| 系统 | GitHub | Gitee | 默认划词操作 |
| --- | --- | --- | --- |
| Windows 10 / 11 x64 | [Windows EXE](https://github.com/caojiafeng76/shiyu/releases/download/v1.3.0/shiyu_setup_2.1.0.exe) | [Windows EXE](https://gitee.com/caojiafeng/shiyu/releases/download/v1.3.0/shiyu_setup_2.1.0.exe) | 长按鼠标中键 0.5 秒 |
| macOS 13+，Apple M 系列 | [Apple Silicon DMG](https://github.com/caojiafeng76/shiyu/releases/download/v1.3.0/shiyu-1.3.0-arm64.dmg) | [Apple Silicon DMG](https://gitee.com/caojiafeng/shiyu/releases/download/v1.3.0/shiyu-1.3.0-arm64.dmg) | Control + Option + Y，或长按中键 |
| macOS 13+，Intel | [Intel DMG](https://github.com/caojiafeng76/shiyu/releases/download/v1.3.0/shiyu-1.3.0-x86_64.dmg) | [Intel DMG](https://gitee.com/caojiafeng/shiyu/releases/download/v1.3.0/shiyu-1.3.0-x86_64.dmg) | Control + Option + Y，或长按中键 |
| Ubuntu 24.04 / 26.04，x86_64，GNOME | [Ubuntu DEB](https://github.com/caojiafeng76/shiyu/releases/download/v1.3.0/shiyu_1.3.0_amd64.deb) | [Ubuntu DEB](https://gitee.com/caojiafeng/shiyu/releases/download/v1.3.0/shiyu_1.3.0_amd64.deb) | Ctrl + Alt + Y |

[下载 SHA-256 校验清单](https://github.com/caojiafeng76/shiyu/releases/download/v1.3.0/SHA256SUMS) · [Gitee 校验清单](https://gitee.com/caojiafeng/shiyu/releases/download/v1.3.0/SHA256SUMS)。Release 里的 Source code 是源码压缩包。

## 主要功能

- **划词翻译**。默认使用 DeepSeek，Windows 2.1.0 起可选 OpenAI。浮窗支持拖动、复制译文、调整字号、透明度和自动关闭时间。
- **手动翻译**。输入或粘贴文本后点击翻译，或按 Ctrl + Enter。只想听发音时，可以直接朗读输入的内容。
- **流式朗读**。豆包语音合成 2.0 边合成边播放，长文自动分段。原文和译文可分别朗读，切换内容会中断上一段。
- **按语言选择音色**。英文默认使用 Dacey，中文和中英混排默认使用甜美桃子 2.0。中英文音色可分别试听，语速可调至 0.5 至 2 倍。
- **桌面集成**。支持跟随系统深浅色、开机自启和单实例运行。Mac 和 Ubuntu 可自定义划词快捷键，Ubuntu 保留中键粘贴。

## 安装教程

### Windows

1. 升级前先从系统托盘退出旧版本。
2. 双击 `shiyu_setup_2.1.0.exe`，按向导安装。可选创建桌面快捷方式和开机自启。
3. 启动应用，在任务栏右下角的系统托盘中找到图标。右键打开“设置”或“手动翻译”。

### macOS

1. 打开苹果菜单中的“关于本机”。芯片为 Apple M 系列时下载 arm64，处理器为 Intel 时下载 x86_64。
2. 双击 DMG，把“拾语 Shiyu.app”拖进“应用程序”。推出镜像后，从“应用程序”启动。
3. 本版采用本地签名，未经 Apple 公证。若系统拦截，请先核对下载来源和校验值，再到“系统设置 → 隐私与安全性”确认打开。
4. 从菜单栏打开设置，点击“授权辅助功能和输入监控”。按提示允许拾语 Shiyu 并重新启动。暂不授权也可以手动翻译和朗读。

### Ubuntu

适用于 GNOME 46 和 50，支持 Wayland。先在下载目录打开终端，安装应用和随包提供的 GNOME Shell 扩展。

```bash
sudo apt install ./shiyu_1.3.0_amd64.deb
```

安装后注销并重新登录 GNOME。启动拾语 Shiyu，在设置里点击“启用 GNOME 扩展”，也可以运行以下命令。

```bash
gnome-extensions enable fanyi@caojiafeng76.github.io
gnome-extensions info fanyi@caojiafeng76.github.io
```

让主程序保持运行，在当前窗口重新选中文字，再按 Ctrl + Alt + Y。扩展只在触发时读取 PRIMARY 选区。应用无法提供选区时可以手动粘贴翻译。

## 首次设置

安装包不含个人密钥。选择一家翻译服务填写密钥即可，朗读单独配置。

| 功能 | 获取凭证 | 设置位置 |
| --- | --- | --- |
| DeepSeek 翻译 | [DeepSeek 开放平台](https://platform.deepseek.com/api_keys) | “翻译与外观”中填写 DeepSeek API Key，选择模型和目标语言 |
| OpenAI 翻译（Windows 2.1.0 起） | [OpenAI API Keys](https://platform.openai.com/api-keys) | 在“翻译与外观”中把“翻译服务”切换为 OpenAI，填写 OpenAI 密钥。默认使用 `gpt-6-luna`，可选择或输入其他模型 ID |
| 朗读 | [火山引擎语音控制台](https://console.volcengine.com/speech/new/setting/apikeys?projectName=default) | 开通豆包语音合成 2.0，在“豆包朗读”中填写语音 API Key，选择音色并试听 |

保存后立即生效。第一次使用可选中 `Good morning!`，按本页表格中的操作触发翻译。点“朗读原文”听英文，再点“朗读译文”听翻译结果。再次点击正在播放的按钮即可停止。朗读时浮窗暂停自动关闭，结束后恢复计时。

**网络与隐私**。划词和手动翻译只向选定的翻译服务商发送原文，单次最多 5000 个字符。试听和朗读会向火山引擎发送文本。这些操作可能产生费用，请勿提交敏感内容。Mac 和 Ubuntu 使用系统凭证库。Windows 使用 DPAPI 加密 OpenAI 和豆包密钥，DeepSeek 密钥沿用本地配置文件格式，请勿分享 `config.json`。

## 常见问题

**启动后找不到窗口？** 在系统托盘、Mac 菜单栏或 GNOME 顶栏打开“手动翻译”。没有可用托盘时会直接显示手动窗口，底部菜单可打开设置。此时关闭窗口会退出程序，最小化可保持运行。

**划词没有反应？** 确认已启用划词翻译。Mac 请检查两项权限，Ubuntu 请检查扩展是否启用。两者均可改用 Ctrl、Alt、Shift 中至少两个修饰键和一个英文字母。Mac 的 Ctrl 和 Alt 分别对应 Control 和 Option。

**能翻译却无法朗读？** 请检查火山引擎语音密钥、语音合成 2.0 服务、音色权限和剩余额度，再确认系统默认输出设备。可先在设置里分别试听中文和英文。

## 从源码运行

[GitHub 仓库](https://github.com/caojiafeng76/shiyu) · [Gitee 仓库](https://gitee.com/caojiafeng/shiyu)

Windows 2.1.0 请按 [Rust 构建说明](docs/windows-rust.md)运行。以下步骤适用于 macOS、Ubuntu 和旧版 Windows 的 Python 工程，推荐 Python 3.12。在项目根目录创建虚拟环境。

```sh
python -m venv .venv
```

Windows PowerShell 执行 `.\.venv\Scripts\Activate.ps1`，macOS 和 Ubuntu 执行 `source .venv/bin/activate`。激活后运行以下命令。

```sh
python -m pip install -r requirements-dev.txt
python main.py
```

仅启动 Python 入口不会安装 GNOME 扩展，Mac 登录项需要打包后的应用。详见[开发指南](CLAUDE.md)和[验收清单](docs/verification.md)。

## 图标授权

应用图标改编自 [Pictogrammers Translate Variant](https://pictogrammers.com/library/mdi/icon/translate-variant/)，见[授权声明](assets/NOTICE.txt)和 [Apache 2.0 许可证](assets/Apache-2.0.txt)。
