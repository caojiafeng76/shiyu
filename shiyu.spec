# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec，从 VERSION 文件读取版本号写入 exe 资源。"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

# 从仓库根目录 VERSION 文件读取版本号（x.y.z 格式）
_version_file = Path(SPECPATH) / "VERSION"  # SPECPATH 是 spec 文件所在目录
if _version_file.exists():
    _parts = _version_file.read_text(encoding="utf-8").strip().split(".")
    _major, _minor, _patch = [
        int(p) if p.isdigit() else 0 for p in (_parts + ["0", "0"])[:3]
    ]
else:
    _major, _minor, _patch = 0, 0, 0
_version_str = f"{_major}.{_minor}.{_patch}.0"

_version_info = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=(_major, _minor, _patch, 0),
        prodvers=(_major, _minor, _patch, 0),
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo([
            StringTable("080404b0", [  # 0804=简体中文, 04b0=Unicode
                StringStruct("CompanyName", "拾语 Shiyu"),
                StringStruct("FileDescription", "拾语 Shiyu 划词翻译工具"),
                StringStruct("FileVersion", _version_str),
                StringStruct("InternalName", "拾语 Shiyu"),
                StringStruct("LegalCopyright", ""),
                StringStruct("OriginalFilename", "shiyu.exe"),
                StringStruct("ProductName", "拾语 Shiyu"),
                StringStruct("ProductVersion", _version_str),
            ]),
        ]),
        VarFileInfo([VarStruct("Translation", [2052, 1200])]),
    ],
)


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('assets/icon.ico', 'assets'), ('assets/NOTICE.txt','assets'), ('assets/Apache-2.0.txt','assets')] + collect_data_files('langdetect', subdir='profiles'),
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='shiyu',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=['_uuid.pyd', 'python3.dll'],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets\\icon.ico'],
    version=_version_info,
)
