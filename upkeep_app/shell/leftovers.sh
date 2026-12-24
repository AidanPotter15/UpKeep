#!/usr/bin/env bash
# Prints what a finished job couldn't install, one per line: KIND <tab> USER <tab> NAME.
# Runs without root: the user who started the job owns the file.
#
# scripts.py sets JOB_DIR and JOB_ID above this line.

cd "$JOB_DIR" && [ -f "$JOB_ID.left" ] || exit 1
echo "@@LEFT"
head -c 200000 "$JOB_ID.left"
