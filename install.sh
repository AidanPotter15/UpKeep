#!/usr/bin/env bash
# Install Upkeep for the current user.
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "Run this as your normal user, not with sudo." >&2; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"
app="$HOME/.local/share/upkeep"

if ! /usr/bin/python3 -c "import PyQt6.QtWidgets" 2>/dev/null; then
    echo "Installing PyQt6 (needs sudo)..."
    sudo apt-get install -y python3-pyqt6
fi

install -d "$app" "$HOME/.local/bin" "$HOME/.local/share/applications"
install -m 755 "$here/upkeep.py" "$app/upkeep.py"
install -m 644 "$here/upkeep.svg" "$app/upkeep.svg"
rm -rf "$app/upkeep_app"  # so files removed from the project don't linger
cp -r "$here/upkeep_app" "$app/upkeep_app"
find "$app/upkeep_app" -name __pycache__ -prune -exec rm -r {} +
ln -sf "$app/upkeep.py" "$HOME/.local/bin/upkeep"

cat > "$HOME/.local/share/applications/upkeep.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Upkeep
Comment=Update and reboot your Linux machines
Exec="$app/upkeep.py"
Icon=$app/upkeep.svg
Categories=System;
Terminal=false
DESKTOP

echo "Installed. Open Upkeep from your app menu, or run: $HOME/.local/bin/upkeep"
