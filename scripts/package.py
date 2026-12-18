"""Native PyInstaller builds. Only application assets and language profiles are bundled."""

import platform
import plistlib
import shutil
import sys
from pathlib import Path
from subprocess import run

from PIL import Image

VERSION = Path("VERSION").read_text().strip()
DIST = Path("dist")
UUID = "fanyi@caojiafeng76.github.io"


def command(*args):
    run(args, check=True)


def freeze(*extra):
    command(
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name",
        "shiyu",
        "--specpath",
        "build",
        "--add-data",
        str(Path("assets/icon.ico").resolve()) + ":assets",
        "--add-data",
        str(Path("assets/NOTICE.txt").resolve()) + ":assets",
        "--add-data",
        str(Path("assets/Apache-2.0.txt").resolve()) + ":assets",
        "--collect-data",
        "langdetect",
        "--hidden-import",
        "_cffi_backend",
        "--copy-metadata",
        "keyring",
        *extra,
        "main.py",
    )


def mac(icon):
    icon.resize((1024, 1024)).save("build/shiyu.icns")
    freeze(
        "--icon",
        str(Path("build/shiyu.icns").resolve()),
        "--osx-bundle-identifier",
        "io.github.caojiafeng76.Fanyi",
        "--hidden-import",
        "keyring.backends.macOS",
    )
    app = DIST / "shiyu.app"
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(
        CFBundleDisplayName="拾语 Shiyu",
        CFBundleName="拾语 Shiyu",
        CFBundleShortVersionString=VERSION,
        CFBundleVersion=VERSION,
        LSUIElement=True,
        LSMinimumSystemVersion="13.0",
    )
    plist.write_bytes(plistlib.dumps(info))
    command("codesign", "--force", "--deep", "--sign", "-", app)
    command("codesign", "--verify", "--deep", "--strict", app)
    root = Path("build/image")
    root.mkdir()
    command("ditto", app, root / "拾语 Shiyu.app")
    (root / "Applications").symlink_to("/Applications")
    dmg = DIST / f"shiyu-{VERSION}-{platform.machine()}.dmg"
    command(
        "hdiutil",
        "create",
        "-ov",
        "-volname",
        "拾语 Shiyu",
        "-srcfolder",
        root,
        "-format",
        "UDZO",
        dmg,
    )
    mount = Path("build/mount").resolve()
    command("hdiutil", "attach", dmg, "-nobrowse", "-readonly", "-mountpoint", mount)
    try:
        app = mount / "拾语 Shiyu.app"
        assert (
            plistlib.loads((app / "Contents/Info.plist").read_bytes())[
                "CFBundleShortVersionString"
            ]
            == VERSION
        )
        command(
            "lipo", app / "Contents/MacOS/shiyu", "-verify_arch", platform.machine()
        )
        command(app / "Contents/MacOS/shiyu", "--smoke-test")
    finally:
        command("hdiutil", "detach", mount)


def deb(icon):
    assert platform.machine() == "x86_64"
    freeze(
        "--hidden-import",
        "keyring.backends.SecretService",
        "--collect-submodules",
        "dbus_next",
    )
    root = Path("build/deb")
    for directory in [
        "DEBIAN",
        "opt",
        "usr/bin",
        "usr/share/applications",
        "usr/share/pixmaps",
    ]:
        (root / directory).mkdir(parents=True, exist_ok=True)
    shutil.copytree(DIST / "shiyu", root / "opt/shiyu", symlinks=True)
    # 旧自启项可能记录了解析软链接后的绝对路径。
    (root / "opt/fanyi-app").mkdir()
    for path in ("usr/bin/shiyu", "usr/bin/fanyi-app", "opt/fanyi-app/Fanyi"):
        (root / path).symlink_to("/opt/shiyu/shiyu")
    icon.resize((256, 256)).save(root / "usr/share/pixmaps/shiyu.png")
    ext = root / "usr/share/gnome-shell/extensions" / UUID
    shutil.copytree("gnome", ext)
    command("glib-compile-schemas", "--strict", ext / "schemas")
    (root / "DEBIAN/control").write_text(f"""Package: shiyu
Conflicts: fanyi-app
Replaces: fanyi-app
Provides: fanyi-app
Version: {VERSION}
Architecture: amd64
Maintainer: Shiyu <caojiafeng76@users.noreply.github.com>
Depends: libgl1, libegl1, libdbus-1-3, libfontconfig1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-xinerama0, libxcb-xkb1, libxcb-randr0, libpulse0, libwayland-client0, libwayland-cursor0, libwayland-egl1
Recommends: gnome-shell, gnome-keyring
Description: Shiyu translation and streaming speech with GNOME Shell integration
""")
    (root / "usr/share/applications/fanyi-app.desktop").write_text("""[Desktop Entry]
Name=拾语 Shiyu
Name[zh_CN]=拾语 Shiyu
Type=Application
Exec=/usr/bin/shiyu
Icon=shiyu
Terminal=false
Categories=Utility;Education;
""")
    command(
        "dpkg-deb",
        "--root-owner-group",
        "-Zxz",
        "-z4",
        "--build",
        root,
        DIST / f"shiyu_{VERSION}_amd64.deb",
    )


if __name__ == "__main__":
    Path("build").mkdir(exist_ok=True)
    icon = Image.open("assets/shiyu.png").convert("RGBA")
    if sys.platform == "darwin":
        mac(icon)
    elif sys.platform == "linux":
        deb(icon)
    else:
        raise SystemExit("Windows uses scripts/build_installer.ps1")
