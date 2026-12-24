#!/usr/bin/env bash
# Reports how a machine is doing after a reboot. Runs without root.
#
# scripts.py sets BOOT_ID_FILE above this line. Prints "@@BOOT <boot id>", "@@STATE <state>",
# "@@STILL" if it still wants a reboot, then one line per failed service.

echo "@@BOOT $(cat "$BOOT_ID_FILE")"
echo "@@STATE $(systemctl is-system-running)"
[ -f /var/run/reboot-required ] && echo "@@STILL"
systemctl --failed --no-legend --plain
exit 0
