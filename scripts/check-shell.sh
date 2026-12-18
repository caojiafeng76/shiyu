#!/usr/bin/env bash
set -euo pipefail
export XDG_RUNTIME_DIR="$(mktemp -d)"
export XDG_DATA_HOME="$XDG_RUNTIME_DIR/share"
export XDG_CONFIG_HOME="$XDG_RUNTIME_DIR/config"
export LIBGL_ALWAYS_SOFTWARE=1
export XDG_SESSION_TYPE=wayland
export XDG_CURRENT_DESKTOP=GNOME
export GSETTINGS_BACKEND=keyfile
uuid=fanyi@caojiafeng76.github.io
ext="$XDG_DATA_HOME/gnome-shell/extensions/$uuid"
mkdir -p "$ext"
installed="/usr/share/gnome-shell/extensions/$uuid"
cp -r "$installed/shiyu-symbolic.svg" "$installed/schemas" "$installed/metadata.json" "$ext"
cp "$installed/extension.js" "$ext/production.js"
cp scripts/shell-probe.js "$ext/extension.js"
gsettings set org.gnome.shell disable-user-extensions false
gsettings set org.gnome.shell enabled-extensions "['$uuid']"
gsettings get org.gnome.shell enabled-extensions
gnome-shell --version
gnome-shell --wayland --headless --virtual-monitor 1280x720 >shell.log 2>&1 &
shell=$!
QT_QPA_PLATFORM=offscreen shiyu >app.log 2>&1 &
app=$!
trap 'tail -100 shell.log; cat app.log; kill "$shell" "$app" 2>/dev/null || true' EXIT
for _ in {1..45}; do
    kill -0 "$shell" "$app"
    if grep -q FANYI_SHELL_OK shell.log; then exit 0; fi
    sleep 1
done
exit 1
