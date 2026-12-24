#!/usr/bin/env bash
# Schedules a reboot, unless packages are being installed. Runs as root.
#
# scripts.py sets JOB_DIR, REBOOT_MARK and UNIT above this line.
# Prints "@@REBOOTING" or "@@BUSY".

install -d -m 755 "$JOB_DIR"
exec 9>"$JOB_DIR/lock"
chmod 600 "$JOB_DIR/lock"
flock -w 60 9 || { echo "@@BUSY"; exit 0; }

auto="$(systemctl is-active apt-daily.service apt-daily-upgrade.service)"
if systemctl is-active --quiet "$UNIT.service" || pgrep -x 'apt|apt-get|dpkg' >/dev/null \
        || [[ $auto == *activating* ]]; then
    echo "@@BUSY"
    exit 0
fi

# Delayed, so this SSH session can close cleanly first.
systemd-run --quiet --collect --on-active=5 systemctl reboot 9>&- \
    && touch "$REBOOT_MARK" && echo "@@REBOOTING"
