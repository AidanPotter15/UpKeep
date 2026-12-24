#!/usr/bin/env bash
# Prints a job's state, then any log output after the first OFFSET bytes. Runs without root.
#
# scripts.py sets JOB_DIR, JOB_ID, LOG_CHUNK, OFFSET and UNIT above this line.
# The state is one of:
#   @@RC <words>       finished, with the worker's result words
#   @@RUNNING          still going
#   @@OTHER <job id>   a different job is running instead
#   @@DEAD             no result, and nothing is running

cd "$JOB_DIR" 2>/dev/null || { echo "@@DEAD"; exit 0; }

job_active() { systemctl is-active --quiet "$UNIT.service"; }

if [ -f "$JOB_ID.rc" ]; then state="RC $(cat "$JOB_ID.rc")"
elif job_active && [ "$(cat current)" = "$JOB_ID" ]; then state=RUNNING
# It may have finished between the two checks above, so look again.
elif [ -f "$JOB_ID.rc" ]; then state="RC $(cat "$JOB_ID.rc")"
elif [ ! -f "$JOB_ID.log" ] && job_active; then state="OTHER $(cat current)"
else state=DEAD
fi
echo "@@$state"

[ -f "$JOB_ID.log" ] && tail -c "+$((OFFSET + 1))" "$JOB_ID.log" | head -c "$LOG_CHUNK"
exit 0
