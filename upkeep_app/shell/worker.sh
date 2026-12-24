#!/usr/bin/env bash
# Updates one machine. Runs there as root, inside its own systemd unit, so it keeps
# going when the connection drops. The steps are at the bottom of this file.
#
# Usage: worker.sh JOB_ID LOG_OWNER
# scripts.py sets JOB_DIR and KERNEL_MARK above this line.

id="$1"
owner="$2"
cd "$JOB_DIR" || exit 1
umask 077
: >"$id.log"
: >"$id.left"
chown "$owner" "$id.log" "$id.left"
exec >>"$id.log" 2>&1
umask 022
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l LC_ALL=C.UTF-8 HOME=/root

APT=(apt-get -y -o DPkg::Lock::Timeout=600
     -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
LIMIT=(timeout -k 10 120)  # for checks that could hang

# What happened. Each one set to 1 becomes a word in the result; see result() in statuses.py.
fail=0   # an apt step failed
space=0  # too little disk space, so nothing new was installed
stale=0  # a package source didn't refresh
held=0   # some packages need a full-upgrade
warn=0   # a less important step failed
left=0   # updates remain that need the user

# The app reads these headings to show progress.
steps=8
command -v snap >/dev/null && steps=$((steps + 1))
command -v flatpak >/dev/null && steps=$((steps + 1))
current=0
step() {
    current=$((current + 1))
    echo
    echo "=== $current of $steps: $* ==="
}

# ----- installing updates -----

finish_interrupted_installs() {
    step "Finishing any interrupted installs"
    local out ok
    # Automatic updates may hold the lock, so wait up to 10 minutes for them.
    for _ in $(seq 60); do
        out="$(dpkg --configure -a --force-confdef --force-confold 2>&1)" && ok=1 || ok=0
        # Wording varies: "locked by another process" or "locked by <program> process".
        [[ $ok = 0 && $out == *lock*"locked by"* ]] || break
        sleep 10
    done
    [ -n "$out" ] && echo "$out"
    [ "$ok" = 1 ] || fail=1
}

refresh_package_lists() {
    step "Refreshing package lists"
    local out ok
    # apt doesn't wait for this lock by itself, so retry for up to 5 minutes.
    for _ in $(seq 30); do
        out="$("${APT[@]}" -o APT::Update::Error-Mode=any update 2>&1)" && ok=1 || ok=0
        [[ $ok = 0 && $out == *"Could not get lock"* ]] || break
        sleep 10
    done
    echo "$out"
    if [ "$ok" = 0 ]; then
        echo "WARNING: at least one repository did not refresh."
        stale=1
    fi
}

# Running out of space halfway can leave a machine broken, so check first. Snaps and
# Flatpaks don't say what they need, but they undo a failed update by themselves.
check_disk_space() {
    step "Checking disk space"
    local download
    download="$(download_mb)" || echo "WARNING: could not work out the download size."
    has_space "${download:-0}" && return
    echo "Making room by removing unused packages and old downloads."
    "${APT[@]}" autoremove
    apt-get clean
    has_space "${download:-0}" && return
    echo "Stopped before installing anything new. Free up some space, then update again."
    space=1
    fail=1  # older versions of the app don't know the word "space"
}

# Megabytes apt still has to download for the upgrade.
download_mb() (
    set -o pipefail
    apt-get --print-uris -y upgrade --with-new-pkgs \
        | awk '/^\047/ {bytes += $3} END {print int(bytes / 1000000) + 1}'
)

has_space() {  # DOWNLOAD_MB
    local spare=200 enough=0
    # Downloads go in /var and are unpacked into /usr, often on the same disk.
    if [ "$(stat -c %d /var/cache/apt)" = "$(stat -c %d /usr)" ]; then
        has_free /usr $((2 * $1 + spare)) || enough=1
    else
        has_free /var/cache/apt $(($1 + spare)) || enough=1
        has_free /usr $(($1 + spare)) || enough=1
    fi
    # A new kernel needs about as much as the largest one there, with room to build it.
    if mountpoint -q /boot && apt_installable | grep -q '^linux-image'; then
        has_free /boot $((2 * $(largest_mb 'initrd*') + $(largest_mb 'vmlinu*') + 10)) || enough=1
    fi
    return "$enough"
}

has_free() {  # FOLDER MB
    local free
    free="$(df --output=avail -B 1000000 "$1" | tail -n 1)"
    echo "$1: $((free)) MB free, about $2 MB needed."
    [ "$free" -ge "$2" ]
}

largest_mb() {  # NAME_PATTERN
    find /boot -maxdepth 1 -type f -name "$1" -printf '%s\n' \
        | sort -n | tail -n 1 | awk '{mb = $1 / 1000000} END {print int(mb) + 1}'
}

upgrade_packages() {
    step "Upgrading packages"
    "${APT[@]}" upgrade --with-new-pkgs || fail=1
    step "Removing unused packages"
    "${APT[@]}" autoremove || warn=1
    step "Checking for packages left behind"
    local out
    out="$(apt_installable)"
    if [ -n "$out" ]; then
        show "These were not upgraded. Review them with: sudo apt full-upgrade" "$out"
        record held "" "$out"
        held=1
    fi
}

update_snaps() {
    command -v snap >/dev/null || return
    step "Snaps"
    snap refresh || warn=1
}

update_flatpaks() {
    command -v flatpak >/dev/null || return
    step "Flatpaks"
    flatpak update --system -y --noninteractive || warn=1
    # Flatpaks can also be installed for one user only.
    local user uid gid home
    while IFS=: read -r user uid gid home; do
        echo
        echo "Installed only for $user:"
        if ! as_user 3600 "$user" "$uid" "$gid" "$home" \
                flatpak update --user -y --noninteractive </dev/null; then
            echo "WARNING: could not update these."
            warn=1
        fi
    done < <(flatpak_users)
}

# Prints USER:UID:GID:HOME for everyone with Flatpaks of their own.
flatpak_users() {
    local user uid gid home
    while IFS=: read -r user _ uid gid _ home _; do
        [ "$uid" -ge 1000 ] && [ -d "$home/.local/share/flatpak/repo" ] \
            && echo "$user:$uid:$gid:$home"
    done < <(getent passwd)
}

# Runs a command as another user, never as root: that user controls the files it uses.
as_user() {  # MAX_SECONDS USER UID GID HOME COMMAND...
    local limit="$1" user="$2" uid="$3" gid="$4" home="$5"
    shift 5
    timeout -k 10 "$limit" setpriv --reuid="$uid" --regid="$gid" --init-groups --no-new-privs \
        env -i HOME="$home" USER="$user" PATH=/usr/bin:/bin LC_ALL=C.UTF-8 "$@"
}

verify_packages() {
    step "Verifying"
    local audit
    audit="$(dpkg --audit)"
    if [ -n "$audit" ]; then echo "$audit"; fail=1; fi
    "${APT[@]}" check || fail=1
}

# ----- listing what wasn't installed -----

# Notes what's left for the app's list. The kinds are explained in leftovers.py.
record() {  # KIND USER LIST
    local name
    while IFS= read -r name; do
        printf '%s\t%s\t%s\n' "$1" "$2" "$name"
    done <<<"$3" >>"$id.left"
}

show() {  # TITLE LIST
    local line
    nothing_left=0
    echo "$1"
    while IFS= read -r line; do echo "    $line"; done <<<"$2"
    echo
}

unknown() {  # WHAT
    nothing_left=0
    warn=1
    echo "WARNING: could not check $1."
    echo
}

# Names of installed packages that have a newer version.
apt_waiting() (
    set -o pipefail
    apt list --upgradable 2>/dev/null | sed -n 's|^\([^ /]*\)/.*|\1|p' | sort -u
)

# Names of packages a full-upgrade would install. Takes extra apt options.
apt_installable() (
    set -o pipefail
    "${APT[@]}" -s "$@" dist-upgrade | sed -n 's/^Inst \([^ :]*\).*/\1/p' | sort -u
)

list_packages_left() {
    local all now soon staged blocked
    if ! { all="$(apt_waiting)" && now="$(apt_installable)" \
            && soon="$(apt_installable -o APT::Get::Always-Include-Phased-Updates=true)"; }; then
        unknown "for apt packages that were kept back"
        return
    fi
    staged="$(comm -12 <(echo "$all") <(comm -13 <(echo "$now") <(echo "$soon")))"
    blocked="$(comm -23 <(echo "$all") <(sort -u <<<"$now"$'\n'"$soon"))"
    # Staged updates arrive by themselves, so they don't change the result.
    if [ -n "$staged" ]; then
        show "Being rolled out in stages. A later update will install:" "$staged"
        record staged "" "$staged"
    fi
    if [ -n "$blocked" ]; then
        show "On hold, or blocked by another package (see: apt-mark showhold):" "$blocked"
        record blocked "" "$blocked"
        left=1
    fi
}

list_snaps_left() {
    command -v snap >/dev/null || return
    local out
    if ! out="$("${LIMIT[@]}" snap refresh --list 2>/dev/null)"; then
        unknown "snaps"
        return
    fi
    out="$(awk 'NR > 1 {print $1, $2}' <<<"$out")"  # drop the heading
    if [ -n "$out" ]; then
        show "Snaps still waiting, on hold or in use:" "$out"
        record snap "" "$out"
        left=1
    fi
}

list_flatpaks_left() {
    command -v flatpak >/dev/null || return
    local check=(flatpak remote-ls --updates "--columns=application,branch")
    local out user uid gid home
    if ! out="$("${LIMIT[@]}" "${check[@]}" --system </dev/null)"; then
        unknown "system Flatpaks"
    elif [ -n "$out" ]; then
        show "System Flatpaks still waiting:" "$out"
        record flatpak "" "$out"
        left=1
    fi
    while IFS=: read -r user uid gid home; do
        if ! out="$(as_user 120 "$user" "$uid" "$gid" "$home" "${check[@]}" --user </dev/null)"; then
            unknown "Flatpaks installed only for $user"
        elif [ -n "$out" ]; then
            show "Flatpaks installed only for $user, still waiting. As $user, run: flatpak update --user" "$out"
            record user-flatpak "$user" "$out"
            left=1
        fi
    done < <(flatpak_users)
}

# Only listed. Flashing firmware can break a machine, so that stays a manual choice.
list_firmware_left() {
    command -v fwupdmgr >/dev/null || return
    systemd-detect-virt -q && return  # a virtual machine has no firmware of its own
    local out
    out="$("${LIMIT[@]}" fwupdmgr get-updates --no-metadata-check --no-unreported-check \
        </dev/null 2>/dev/null)"
    case $? in
        0)
            show "Firmware updates. Review them, then run: fwupdmgr update" "$out"
            record firmware "" "Firmware"
            left=1
            ;;
        2) ;;  # nothing to update
        # Many machines have no firmware service, so this isn't a problem with the update.
        *) nothing_left=0; echo "Firmware could not be checked." ;;
    esac
}

list_whats_left() {
    step "Looking for updates Upkeep didn't install"
    nothing_left=1
    list_packages_left
    list_snaps_left
    list_flatpaks_left
    list_firmware_left
    [ "$nothing_left" = 1 ] && echo "None found."
}

# ----- result -----

kernels() { find /boot -maxdepth 1 -name 'vmlinuz-*' 2>/dev/null | sort; }

publish_result() {
    local result=ok
    [ "$fail" = 1 ] && result="$result fail"
    [ "$space" = 1 ] && result="$result space"
    [ "$stale" = 1 ] && result="$result stale"
    [ "$held" = 1 ] && result="$result held"
    [ "$warn" = 1 ] && result="$result warn"
    [ "$left" = 1 ] && result="$result left"
    # Debian doesn't always flag a new kernel, so look for one too.
    [ -n "$(comm -13 <(echo "$old_kernels") <(kernels))" ] && touch "$KERNEL_MARK"
    [ -f /var/run/reboot-required ] || [ -f "$KERNEL_MARK" ] && result="$result reboot"
    echo
    echo "Finished: $result"
    # Publish the result only if it was written in full.
    echo "$result" >"$id.tmp" && chmod 644 "$id.tmp" && mv "$id.tmp" "$id.rc"
}

# ----- the steps, in order -----

old_kernels="$(kernels)"
finish_interrupted_installs
refresh_package_lists
check_disk_space
if [ "$space" = 0 ]; then
    upgrade_packages
    update_snaps
    update_flatpaks
fi
verify_packages
[ "$space" = 0 ] && list_whats_left
publish_result
