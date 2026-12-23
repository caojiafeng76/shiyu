# Changelog

本文件记录项目的所有重要变更，格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [2.1.0] - 2026-12-23（仅 Windows x64）

- “翻译与外观”新增 OpenAI 选项。划词和手动翻译共用所选服务，OpenAI 默认使用 GPT-6 Luna，支持自填模型 ID。
- 两家翻译服务分别保存密钥与模型。Windows 加密保存 OpenAI 密钥，升级沿用原 DeepSeek 配置，豆包朗读保持不变。
- 翻译失败时提示密钥、模型权限、额度、限流或超时问题，不自动转发到另一家。

## [2.0.5] - 2026-12-20（仅 Windows x64）

- 使用 Rust 和 Win32 重写 Windows 版，沿用旧版安装路径和用户配置。macOS 和 Ubuntu 继续使用 1.3.0。
- 修复托盘右键菜单、图标背景和长按中键时的页面滚动。取词不模拟复制，读不到选区时可用手动翻译。
- 划词浮窗分别判断原文与译文的朗读音色，改善短英文和特殊标点的识别，播放时显示音色名称。

## [1.3.0] - 2026-12-18

- 应用与安装包统一使用拾语 Shiyu 品牌，更新 Windows、macOS、Ubuntu 和 GNOME 顶栏图标。
- 手动翻译、设置和划词浮窗采用随系统变化的玻璃主题，手动翻译支持滚动查看长译文。
- Windows 覆盖升级沿用原安装目录，Ubuntu 安装 shiyu 自动替换旧包。三端保留配置路径和凭证标识。

## [1.2.0] - 2026-12-18

- 新增 macOS 菜单栏应用、全局快捷键、中键划词、辅助功能选区、钥匙串和登录项。
- 新增 Ubuntu GNOME 46 / 50 扩展、Wayland 原生浮窗、D-Bus 通信、Secret Service 和 XDG 自启动。
- 三个平台共用翻译与朗读，新增 miniaudio 流式输出和无托盘时的手动入口。
- 通过 GitHub Actions 自动构建并验证 EXE、双架构 DMG 和 amd64 DEB。

## [1.1.0] - 2026-12-18

### Changed

- 朗读切换到豆包语音合成 2.0，支持原文、译文、语种选声、设置试听和即时停止。播放时浮窗暂停自动关闭。
- 语音密钥以 Windows DPAPI 加密保存。Program Files 安装版改用当前用户配置，首次读取兼容旧版设置。

## [1.0.0]

### Added

- 添加全局划词翻译核心功能：异步 DeepSeek 调用、剪贴板捕获、系统托盘集成、中键长按触发（含长按时长配置）
- 添加手动翻译窗口：支持文本输入与翻译，提供复制、朗读、清空操作
- 添加 Edge TTS 英文朗读服务：浮窗与手动翻译窗口提供朗读按钮，支持朗读速度配置和加载/准备状态显示
- 添加版本管理与安装包构建功能：VERSION 文件单一来源，支持 PyInstaller + NSIS 打包
- 添加弹窗关闭按钮
- 添加 UI 设计契约 DESIGN.md 并实现手动翻译窗口
- 添加回归测试与视觉 QA 脚本（pytest、capture_manual_translate_ui.py）
- 添加配置持久化支持，支持冻结运行时目录

### Changed

- 手动翻译页面文案替换为翻译风格：品牌名改为 Fanyi、hero 大标题改为"翻译"、输入占位符改为"输入要翻译的文本…"，并同步 DESIGN.md

### Fixed

- 修复音频播放错误处理，并添加清理测试用例
