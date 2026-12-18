# 安装与首次使用

安装包仅供自用。可对照同批次的 SHA256SUMS 验证下载。Windows 使用 `Get-FileHash 文件名 -Algorithm SHA256`，Mac 使用 `shasum -a 256 文件名`，Ubuntu 使用 `sha256sum 文件名`。

## Windows 10 和 11

先退出旧版，再运行 EXE。安装向导可创建桌面快捷方式和开机自启动项。静默安装用 `.\fanyi_setup_1.2.0.exe /S`。覆盖安装保留用户配置。卸载可通过 Windows 设置中的“应用”完成。

- 安装到 Program Files 时，优先读取 `%LOCALAPPDATA%\fanyi-app\config.json`，没有该文件时继承安装目录旧配置。便携版和源码版从程序目录读取。
- Windows 继续使用 DPAPI 保护豆包密钥。DeepSeek 密钥沿用原配置格式，请保护整个配置文件。日志在 `%LOCALAPPDATA%\fanyi-app\fanyi-app.log`。
- 中键调用模拟复制，随后恢复剪贴板文本。管理员窗口、游戏或安全软件可能限制划词。

## macOS 13 及以上

1. 在“关于本机”查处理器。M 系列选 arm64，Intel 选 x86_64。挂载 DMG，把 Fanyi 拖入“应用程序”，推出镜像后从“应用程序”启动。
2. 应用为本地临时签名，未经 Developer ID 签名及 Apple 公证。若系统要求确认，先核对来源和校验值，再到系统设置的“隐私与安全性”确认打开。
3. 在菜单栏打开设置，点“授权辅助功能和输入监控”。在隐私与安全性中允许 Fanyi 后重新启动。拒绝授权仍可在菜单栏使用手动翻译和朗读。
4. 快捷键中的 Control 是 ⌃，Option 是 ⌥。可在设置中改为 Control、Option、Shift 中至少两个修饰键加一个英文字母。长按中键时长可单独调整。
5. 选区优先从辅助功能获取。必要时尝试 Command+C 并恢复剪贴板。密码框及部分受保护的应用不提供选区。开机自启由系统登录项管理，必要时在系统设置中批准。

配置位于 `~/Library/Application Support/Fanyi/config.json`，日志位于 `~/Library/Logs/Fanyi/fanyi-app.log`。两项密钥由登录钥匙串保存。卸载前可在设置中关闭自启，清空密钥并保存，再退出并移除应用。

## Ubuntu 24.04 和 26.04

适用 x86_64 的 GNOME 46 和 50 桌面。可使用 Wayland。系统原有中键粘贴行为保持不变。

```sh
sudo apt install ./fanyi_1.2.0_amd64.deb
```

1. 注销后重新登录 GNOME，让 Shell 发现新扩展。启动 Fanyi，在设置中点击“启用 GNOME 扩展”。也可执行 `gnome-extensions enable fanyi@caojiafeng76.github.io`。升级后也建议注销再登录。
2. 用 `gnome-extensions info fanyi@caojiafeng76.github.io` 检查状态。若被禁用，请在扩展管理器中检查全局开关。请让 Fanyi 保持运行。扩展只负责桌面交互，翻译及音频由同一用户会话中的主程序处理。
3. 在前台应用中重新选中文字，再按 Ctrl + Alt + Y。可改用 Ctrl、Alt、Shift 中至少两个修饰键加一个英文字母。扩展只在触发时读取 PRIMARY 选区，失焦后需重选。无法确认选区时可用浮窗里的手动入口，程序不会读取普通剪贴板作为后备。
4. 开机自启文件为 `$XDG_CONFIG_HOME/autostart/fanyi-app.desktop`。配置默认在 `~/.config/fanyi-app/config.json`，日志默认在 `~/.local/state/fanyi-app/fanyi-app.log`，分别遵循 XDG_CONFIG_HOME 和 XDG_STATE_HOME。
5. 确保 GNOME Keyring 已解锁，Secret Service 可用。凭证库不可用时不会将密钥写入 JSON。没有声音时请检查系统输出设备和 PipeWire 或 PulseAudio 服务。

卸载前先关闭开机自启，需要删除凭证时在设置中清空两项密钥并保存。执行 `gnome-extensions disable fanyi@caojiafeng76.github.io` 和 `sudo apt remove fanyi-app`，再注销并登录。
