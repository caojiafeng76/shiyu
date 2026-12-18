# 拾语 Shiyu — 开发指南

Windows、macOS 和 Ubuntu 共用 PyQt6、DeepSeek 翻译及豆包流式朗读。安装、权限和用户数据路径见 [安装指南](docs/installation.md)。

## 平台边界

- `desktop.create_hook` 按系统构造原生交互对象。Windows 保留 pynput、Win32 和 waveOut，Mac 用 PyObjC，Ubuntu 用基于 dbus-next 的会话总线和随包安装的 GNOME Shell 扩展。仅加载当前平台绑定，依赖用 requirements.txt 的环境标记隔离。
- 系统界面逻辑集中在 Qt 主线程。GNOME 的选区与浮窗属于 Shell，不能用普通 Wayland 客户端读取全局按键或定位到其他应用上方。扩展只在明确触发时请求 PRIMARY。Python 校验消息发送方并定向回复，凭证不进扩展。
- `core.speech.SpeechController` 是全局朗读入口，控制代次、取消和窗口状态。Mac 和 Ubuntu 用 miniaudio，音频回调只从缓冲区取数据。不得在音频回调中发 HTTP 或操作 Qt 控件。
- Windows 配置兼容已有格式。Mac 和 Ubuntu 通过指定的 Keychain 与 Secret Service 后端读写凭证，禁止明文回退。测试使用临时目录和模拟凭证库。不得上传 dist 整个目录、私有配置、日志或个人凭证。
- macOS、Ubuntu 的快捷键由 `desktop.shortcut` 规范化。主题、单实例、登录启动分别由 `core.theme`、`core.single_instance`、`core.autostart` 封装。

---

## 技术栈

| 层 | 库/工具 | 版本 | 用途 |
|---|---|---|---|
| 运行时 | Python | 3.12+ | 主语言 |
| 鼠标钩子 | pynput | 1.7.7 | 全局鼠标中键监听 |
| UI | PyQt6 | 6.8.1 | 浮窗、托盘、设置界面 |
| HTTP | httpx | 0.28.1 | 异步调用 DeepSeek API |
| Win32 | pywin32 | 312 | 窗口属性设置（NoActivate）、剪贴板操作 |
| 打包 | PyInstaller | 6.21.0 | 打包为单文件 exe |
| 安装包 | NSIS | 3.x | 生成 Windows 安装程序 |

桌面主程序使用 PyQt6，GNOME Shell 浮窗使用 GJS 和 St。

---

## 项目结构

```
fanyi-app/
├── CLAUDE.md
├── README.md
├── VERSION                    # 版本号单一来源（X.Y.Z）
├── requirements.txt           # 精确版本锁定
├── requirements-dev.txt       # 开发依赖（pytest、ruff 等）
├── main.py                    # 入口：启动 QApplication + 托盘 + 钩子
├── shiyu.spec                 # PyInstaller 打包配置（含版本资源）
├── config.json                # 用户配置（API Key、设置），不提交到 git
├── config.example.json        # 配置模板，提交到 git
│
├── desktop/                   # 平台适配、凭证库和路径
├── gnome/                     # 扩展代码、元数据和 GSettings schema
├── speech/                    # 豆包 2.0 和 PCM 播放器
├── hooks/
│   └── mouse_hook.py          # 全局鼠标中键监听，运行在独立线程
│
├── capture/
│   └── text_capture.py        # 剪贴板文本捕获（保存→Ctrl+C→读取→还原）
│
├── translate/
│   ├── base.py                # Provider 抽象基类
│   └── deepseek.py            # DeepSeek API 实现
│
├── ui/
│   ├── popup.py               # 翻译结果浮窗（无边框、跟随光标）
│   ├── tray.py                # 系统托盘图标与右键菜单
│   ├── settings.py            # 设置窗口（API Key、语言、外观）
│   └── theme.py               # 主题 tokens 定义（LIGHT/DARK 配色）
│
├── core/
│   ├── config.py              # 配置读写（config.json）
│   ├── theme.py               # 系统主题检测与变化监听
│   └── app.py                 # 核心协调器，连接钩子→捕获→翻译→UI
│
├── installer/
│   └── installer.nsi          # NSIS 安装脚本
│
├── scripts/
│   └── build_installer.ps1    # 一键构建脚本
│
└── assets/
    └── icon.ico
```

---

## 开发环境搭建

```bash
# 1. 创建虚拟环境
python -m venv .venv

# 2. 激活（Windows）
.venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt
pip install -r requirements-dev.txt

# 在设置窗口配置密钥，测试无需个人凭证
```

---

## 开发工作流

### 运行

```bash
python main.py
```

启动方式和快捷键见 README。Linux 需要运行中的用户会话总线。

### 代码检查

```bash
ruff check .          # lint
ruff format .         # 格式化
```

### 测试

```bash
pytest tests/ -v
```

### 打包

#### macOS 和 Ubuntu

在目标机器的全新工作目录中安装 requirements-dev.txt，执行 `python scripts/package.py`。macOS 的 arm64、x86_64 分别原生构建，DMG 内的应用采用本地签名。Ubuntu 在 24.04 amd64 上构建一份 DEB，依赖 dpkg-deb、glib-compile-schemas。两个 LTS 环境安装同一份产物。执行 `python scripts/checksum.py` 生成对应校验文件。

#### 持续集成

`.github/workflows/desktop.yml` 在主分支的代码推送上触发。用 Python 3.12 运行 pytest、Ruff 和原生打包，运行安装包内的 `--smoke-test`。测试模式用临时配置，绕开已有实例，不调用付费接口。GNOME 用隔离的 Wayland 会话与仅供 CI 的测试子类检查扩展和 D-Bus。测试脚本不进入 DEB。实机验收见 [验收清单](docs/verification.md)。

#### Windows 一键构建安装包

```powershell
.\scripts\build_installer.ps1
```

前置条件：
- Python 虚拟环境已激活（`pip install -r requirements-dev.txt`）
- [NSIS 3.x](https://nsis.sourceforge.io/Download) 已安装且 `makensis` 在 PATH 中

产物：
- `dist/shiyu.exe` — 单文件可执行程序（含版本资源）
- `dist/shiyu_setup_<版本>.exe` — NSIS 安装包

构建脚本参数：
- `-SkipPyInstaller` — 跳过 PyInstaller 构建（仅打包 NSIS）
- `-SkipNSIS` — 跳过 NSIS 构建（仅生成 exe）

版本号单一来源：仓库根目录 `VERSION` 文件（`X.Y.Z` 格式）。`shiyu.spec` 在构建时直接读取该文件生成 exe 版本资源，`build_installer.ps1` 通过 `-DVERSION=` 传给 makensis。后续发版只需修改 `VERSION` 文件。

#### 仅构建 exe

```bash
pyinstaller shiyu.spec
# 产物在 dist/shiyu.exe
```

#### 安装包逻辑要点

- 新安装到 `$PROGRAMFILES64\Shiyu`，覆盖升级沿用旧卸载项记录的安装目录
- 不覆盖已有 `config.json`（首次安装时从 `config.example.json` 复制生成）
- 自启注册表键与 `core/autostart.py` 一致：`HKCU\Software\Microsoft\Windows\CurrentVersion\Run\Shiyu`
- 静默安装（`/S`）：无界面，新安装默认无桌面快捷方式和自启，升级继承旧选项
- 卸载时清理自启、快捷方式和 Add/Remove Programs 条目
- Program Files 安装版优先使用当前用户的 `%LOCALAPPDATA%\fanyi-app\config.json`，没有时继承安装目录配置

---

## 核心设计原则

### 线程模型

```
主线程（Qt 事件循环）
    └── 托盘图标、浮窗、设置窗口（所有 UI 操作必须在主线程）

后台线程（daemon）
    └── mouse_hook.py — pynput 监听器（阻塞式，不能在主线程运行）

asyncio 事件循环（独立线程）
    └── DeepSeek API 调用（httpx.AsyncClient）
```

线程间通信统一用 Qt 信号（`pyqtSignal`），禁止跨线程直接操作 UI 控件。

### Windows 文本捕获流程

```python
# text_capture.py 的核心逻辑：
1. 保存当前剪贴板内容
2. 向前景窗口发送 Ctrl+C（使用 pywin32）
3. sleep 80ms（等待应用响应）
4. 读取新剪贴板
5. 还原原剪贴板内容
6. 返回捕获到的文本（若与原内容相同则认为捕获失败）
```

### Windows 浮窗必须设置 WS_EX_NOACTIVATE

避免浮窗弹出时抢走前景窗口焦点，否则 Ctrl+C 会发给浮窗而非目标应用，导致捕获失败。

```python
# ui/popup.py 窗口创建后：
hwnd = int(self.winId())
style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE,
                       style | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOOLWINDOW)
```

### DeepSeek API

- Endpoint：`https://api.deepseek.com/chat/completions`
- Model：`deepseek-chat`
- System prompt 固定为：`你是专业翻译，将用户输入翻译成简体中文，只返回译文，不加解释。`
- 超时：15 秒
- 错误处理：网络超时、API 限流（429）、余额不足（402）各自给出不同的浮窗提示

---

## 配置文件格式

字段见 [config.example.json](config.example.json)。默认值由 core/config.py 提供。模板中的密钥字段仅用于说明 Windows 旧配置的兼容格式。非 Windows 设置文件只保存选项和凭证存在标记。

## 代码规范

- Python 3.12+ 语法，全面使用类型注解
- 文件内注释用中文，变量/函数名用英文
- 每个模块顶部写明职责（一行注释）
- 异步函数用 `async/await`，不用 `threading` 做 API 调用
- 捕获的异常必须记录日志，不能静默吞掉
- `config.json` 包含 API Key，必须加入 `.gitignore`

---

## 注意事项

- 安装包目标为 Windows 10/11、macOS 13+ 和 Ubuntu 24.04/26.04 GNOME
- 部分应用（游戏全屏、UAC 提权窗口）无法捕获文本，属于预期限制
- pynput 在某些安全软件环境下可能被拦截，README 中需说明
