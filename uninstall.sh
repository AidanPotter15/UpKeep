#!/usr/bin/env bash
# Remove Upkeep. Your system list and logs are kept.
set -eu
rm -rf "$HOME/.local/share/upkeep"
rm -f "$HOME/.local/bin/upkeep" "$HOME/.local/share/applications/upkeep.desktop"
echo "Upkeep removed. Settings (~/.config/upkeep) and logs (~/.local/state/upkeep) were kept."
