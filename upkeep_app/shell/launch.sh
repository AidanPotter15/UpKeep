#!/usr/bin/env bash
# Starts an update as a systemd job, or reports the one already running. Runs as root.
#
# scripts.py sets JOB_DIR, JOB_ID, REBOOT_MARK, UNIT and WORKER (worker.sh in base64)
# above this line. Prints "@@STARTED <job id>" or "@@ALREADY <job id>".

set -e
install -d -m 755 "$JOB_DIR"
cd "$JOB_DIR"

# One request at a time.
exec 9>lock
chmod 600 lock
flock -w 60 9 || { echo "Another Upkeep request is holding the lock."; exit 1; }

if [ -n "$(find "$REBOOT_MARK" -mmin -5 2>/dev/null)" ]; then
    echo "A reboot is scheduled on this machine."
    exit 1
fi
if systemctl is-active --quiet "$UNIT.service"; then
    echo "@@ALREADY $(cat current)"
    exit 0
fi

find . \( -name '*.log' -o -name '*.left' -o -name '*.rc' \) -mtime +30 -delete
echo "$WORKER" | base64 -d > worker.sh
echo "$JOB_ID" > current
chmod 644 current
systemctl reset-failed "$UNIT.service" 2>/dev/null || true
# 9>&- keeps the job from holding the lock.
systemd-run --quiet --collect --unit="$UNIT" \
    bash "$JOB_DIR/worker.sh" "$JOB_ID" "${SUDO_USER:-root}" 9>&-
echo "@@STARTED $JOB_ID"
