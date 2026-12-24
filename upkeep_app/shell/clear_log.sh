#!/usr/bin/env bash
# Empties a finished job's log and list of what's left. Runs without root: the user who started the job owns it.
#
# scripts.py sets JOB_DIR and JOB_ID above this line.

cd "$JOB_DIR" || exit 1
for file in "$JOB_ID.log" "$JOB_ID.left"; do
    if [ -f "$file" ]; then : >"$file"; fi
done
