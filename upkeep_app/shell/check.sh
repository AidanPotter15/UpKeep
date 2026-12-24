#!/usr/bin/env bash
# Counts the updates waiting on a machine. Installs nothing and runs without root, so it
# goes by the package lists as they were last refreshed.
#
# Prints "@@WAITING", then lines of WHAT <tab> NUMBER, with "?" for what couldn't be checked:
#   apt, snap, flatpak   updates waiting
#   age                  seconds since the package lists were refreshed

export LC_ALL=C.UTF-8
exec </dev/null 2>/dev/null
LIMIT=(timeout -k 5 60)

# What the worker's upgrade step would install.
packages() (
    set -o pipefail
    "${LIMIT[@]}" apt-get -s upgrade --with-new-pkgs | sed -n '/^Inst /p'
)

snaps() (
    set -o pipefail
    "${LIMIT[@]}" snap refresh --list | tail -n +2  # skip the heading
)

# System Flatpaks and this user's own. Other users' can't be seen without root.
flatpaks() {
    local check=("${LIMIT[@]}" flatpak remote-ls --updates --columns=application)
    "${check[@]}" --system || return
    [ ! -d "$HOME/.local/share/flatpak/repo" ] || "${check[@]}" --user
}

# Ubuntu leaves a stamp. Elsewhere, apt last used this folder when it refreshed.
last_refresh() {
    stat -c %Y /var/lib/apt/periodic/update-success-stamp || stat -c %Y /var/lib/apt/lists/partial
}

report() {  # WHAT EXIT_CODE LINES (one per update)
    local number="?"
    [ "$2" = 0 ] && number="$(grep -c . <<<"$3")"
    printf '%s\t%s\n' "$1" "$number"
}

echo "@@WAITING"
found="$(packages)"
report apt $? "$found"
if command -v snap >/dev/null; then
    found="$(snaps)"
    report snap $? "$found"
fi
if command -v flatpak >/dev/null; then
    found="$(flatpaks)"
    report flatpak $? "$found"
fi
refreshed="$(last_refresh)" && printf 'age\t%s\n' "$(($(date +%s) - refreshed))"
exit 0
