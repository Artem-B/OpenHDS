#!/bin/sh
# OpenHDS Desktop on Linux: lets this user open the scope on USB, and puts the app into the menu.
#
#     ./install.sh              the USB rule (asks for the password: sudo) and the menu entry
#     ./install.sh --no-rule    only the menu entry
#     ./install.sh --remove     takes both away again
#
# It copies nothing else: the app stays where this folder is. Run it again after moving the folder.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rule=70-openhds.rules
entry="${XDG_DATA_HOME:-$HOME/.local/share}/applications/openhds-desktop.desktop"

as_root() {
    if [ "$(id -u)" = 0 ]; then "$@"; else sudo "$@"; fi
}
reload_rules() {
    as_root udevadm control --reload
    as_root udevadm trigger --subsystem-match=usb --attr-match=idVendor=5345 || true
}

if [ "${1:-}" = --remove ]; then
    rm -f "$entry"
    if [ -e "/etc/udev/rules.d/$rule" ]; then
        as_root rm -f "/etc/udev/rules.d/$rule"
        reload_rules
    fi
    echo "Removed the menu entry and the USB rule. The app itself is this folder: delete it if you no longer want it."
    exit 0
fi

# the built program beside this script, or the source one folder up with the Python environment in .venv
if [ -x "$here/OpenHDS-Desktop" ]; then
    start="\"$here/OpenHDS-Desktop\""
    path=$here
    icon=$here/openhds-desktop.png
elif [ -x "$here/../.venv/bin/python" ]; then
    path=$(cd "$here/.." && pwd)
    start="\"$path/.venv/bin/python\" -m scopeapp"
    icon=$here/openhds-desktop.png
else
    echo "No app found beside this script. From the source, make its Python environment first:" >&2
    echo "    cd desktop && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
    exit 1
fi

if [ "${1:-}" != --no-rule ]; then
    echo "The USB rule: whoever is logged in at this PC may open the scope (5345:1234). This asks for your password."
    as_root install -m 644 "$here/$rule" "/etc/udev/rules.d/$rule"
    reload_rules
fi

mkdir -p "$(dirname "$entry")"
cat > "$entry" <<END
[Desktop Entry]
Type=Application
Name=OpenHDS Desktop
Comment=Control, capture and decode with an OWON HDS200 / HDS300 scope
Exec=$start
Path=$path
Icon=$icon
Categories=Electronics;Science;Engineering;
StartupWMClass=openhds-desktop
Terminal=false
END
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(dirname "$entry")" 2>/dev/null || true

# Qt needs this one library of the system for a window on X11; many systems do not have it from the start
if ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor.so.0 && ! ls "$here"/_internal/libxcb-cursor.so.0 >/dev/null 2>&1; then
    echo "note: libxcb-cursor is missing. Debian, Ubuntu: sudo apt install libxcb-cursor0   Fedora: sudo dnf install xcb-util-cursor"
fi
echo "Done: \"OpenHDS Desktop\" is in the menu. If the scope is plugged in, unplug it and plug it in again."
