#!/usr/bin/env bash
# Signs the current version and publishes it. Only Upkeep's author can do this.
#
# Commit everything to main first, with a higher __version__ and new __changes__ in
# upkeep.py. The private key is read from ~/.ssh/upkeep-release, or $UPKEEP_KEY.
set -euo pipefail
cd "$(dirname "$0")"
export TZ=UTC PYTHONDONTWRITEBYTECODE=1
key="${UPKEEP_KEY:-$HOME/.ssh/upkeep-release}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
stop() { echo "$*" >&2; exit 1; }

[ -f "$key" ] || stop "No signing key at $key."
[ "$(git branch --show-current)" = main ] || stop "Switch to main first."
[ -z "$(git status --porcelain)" ] || stop "Commit or undo your changes first."
git fetch --quiet origin
git merge-base --is-ancestor origin/main HEAD || stop "GitHub has newer commits. Pull them first."

echo "Running the tests..."
python3 -m unittest --quiet

# Sign what's committed, not what's in the folder.
git archive --format=tar.gz --prefix=upkeep/ HEAD > "$work/unsigned.tar.gz"
git show origin/main:upkeep.py > "$work/published.py"
version="$(python3 - "$work" <<'PYTHON'
import sys
from pathlib import Path

import upkeep

work = Path(sys.argv[1])
files, _ = upkeep.unpack((work / "unsigned.tar.gz").read_bytes())
(work / "files").write_bytes(upkeep.signed_text(files))
published = upkeep.read_constant((work / "published.py").read_text(), "__version__")
if upkeep.version_tuple(upkeep.__version__) <= upkeep.version_tuple(published):
    sys.exit(f"Version {published} is already published. Raise __version__ first.")
print(upkeep.__version__)
PYTHON
)"
ssh-keygen -Y sign -f "$key" -n upkeep "$work/files"
cp "$work/files.sig" release.sig
git add release.sig
git commit --quiet -m "Sign $version"

# Check it exactly as installed copies will.
git archive --format=tar.gz --prefix=upkeep/ HEAD > "$work/signed.tar.gz"
if ! python3 -c 'import sys, upkeep; upkeep.read_release(open(sys.argv[1], "rb").read())' \
        "$work/signed.tar.gz"; then
    git reset --quiet --hard HEAD~1
    stop "Installed copies would refuse this. Is the public key in RELEASE_KEYS in upkeep.py?"
fi

read -rp "Upkeep $version is signed. Publish it to every installed copy? [y/N] " answer
if [ "$answer" != y ]; then
    git reset --quiet --hard HEAD~1
    stop "Not published."
fi
git push origin main
echo "Published $version."
