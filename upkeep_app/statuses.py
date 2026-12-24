"""Every status a system can have, and its wording."""
from dataclasses import dataclass

from . import leftovers as leftover_updates
from .waiting import KINDS

# What kind of news it is. Sets the color.
GOOD, BUSY, ATTENTION, BAD, NEUTRAL = "good", "busy", "attention", "bad", "neutral"


@dataclass(frozen=True)
class Status:
    kind: str
    title: str
    detail: str = ""
    progress: tuple = ()      # (step, number of steps) while updating
    retry: bool = False       # offer "Try again" instead of "Update"
    restart: bool = False     # the machine wants a restart
    show_log: bool = False    # the log explains it, so open it
    from_check: bool = False  # not the result of a job, so a new check may replace it


# ----- checks -----
CHECKING = Status(NEUTRAL, "Checking connection", from_check=True)
CONNECTED = Status(NEUTRAL, "Connected", "Looking for updates.", from_check=True)
NOT_COUNTED = Status(NEUTRAL, "Connected", "Couldn't look for updates. Press Update to install "
                     "any there are.", from_check=True)
NOT_CONNECTED = Status(BAD, "Can't connect", "It may be off, or not on this network.",
                       retry=True, show_log=True, from_check=True)
SIGN_IN = Status(ATTENTION, "Waiting for Tailscale sign-in", "Sign in using the link to go on.",
                 from_check=True)


def waiting(found):
    """Describe a Waiting: the updates a check found."""
    notes = []
    if found.total:
        notes.append(_list(f"{number} {KINDS[kind][number != 1]}"
                           for kind, number in found.counts.items() if number) + ".")
    if found.unchecked:
        notes.append(f"Couldn't check {_list(KINDS[kind][1] for kind in found.unchecked)}.")
    if found.is_old and "apt" not in found.unchecked:
        notes.append("Its package list is out of date, so some may be missing.")
    if found.total:
        title = "1 update available" if found.total == 1 else f"{found.total} updates available"
        return Status(ATTENTION, title, " ".join(notes), from_check=True)
    if found.unchecked:
        others = " Nothing else is waiting." if found.counts and not found.is_old else ""
        return Status(NEUTRAL, "Connected", " ".join(notes) + others, from_check=True)
    return Status(NEUTRAL if notes else GOOD, "No updates found", " ".join(notes),
                  from_check=True)


def _list(words):
    """"a", "a and b" or "a, b and c"."""
    *first, last = words
    return f"{', '.join(first)} and {last}" if first else last


def ago(seconds):
    """How long ago something was, in words."""
    for size, unit in ((86400 * 365, "year"), (86400 * 30, "month"), (86400, "day"),
                       (3600, "hour")):
        if seconds >= size:
            number = int(seconds // size)
            return f"{number} {unit}{'s' if number > 1 else ''} ago"
    return "less than an hour ago"


# ----- any job -----
WAITING = Status(BUSY, "Waiting for the others", "This computer is updated last.")
UNREACHABLE = Status(BAD, "Can't connect", "Nothing was changed.", retry=True, show_log=True)
WRONG_PASSWORD = Status(BAD, "Wrong password", "sudo refused it, so nothing was changed.")
APP_ERROR = Status(BAD, "Unknown", "Upkeep had a problem. Try again to get the real result.",
                   retry=True, show_log=True)

# ----- updates -----
STARTING = Status(BUSY, "Starting")
STILL_STARTING = Status(BUSY, "Checking whether it started")
RECONNECTING = Status(BUSY, "Connection lost, reconnecting",
                      "The update keeps going on the machine.")
LOST = Status(BAD, "Unknown", "Contact was lost. Try again to get the real result.", retry=True)
NOT_STARTED = Status(BAD, "Couldn't start the update", "The log says why.", show_log=True)
NEVER_FINISHED = Status(BAD, "Update didn't finish", "It was stopped, or the machine restarted. "
                        "Update again to finish it.", show_log=True)


def updating(step=None, steps=None, name=""):
    if not step:
        return Status(BUSY, "Updating")
    return Status(BUSY, "Updating", f"Step {step} of {steps}: {name}", progress=(step, steps))


def was_updated(words):
    """Whether these result words mean the updates went in."""
    return "ok" in words and not {"fail", "stale", "space"} & set(words)


def result(words, leftovers=()):
    """Turn the worker's result words into a status, worst problem first."""
    restart = "reboot" in words
    also = " It also needs a restart." if restart else ""
    if "space" in words:
        return Status(BAD, "Not enough disk space", "New updates weren't installed. The log says "
                      "how much space is needed." + also, restart=restart, show_log=True)
    if "fail" in words or "ok" not in words:
        return Status(BAD, "Update failed", "The log says what went wrong." + also,
                      restart=restart, show_log=True)
    if "stale" in words:
        return Status(BAD, "Not fully updated", "A package source didn't refresh. "
                      "The log says which one." + also, restart=restart, show_log=True)
    if "warn" in words:
        return Status(ATTENTION, "Updated with warnings", "A less important step failed. "
                      "The log says which one." + also, restart=restart, show_log=True)
    if "held" in words or "left" in words:
        return Status(ATTENTION, leftover_updates.count_text(leftovers),
                      "Everything else was installed." + also, restart=restart,
                      show_log=not leftovers)
    if restart:
        return Status(ATTENTION, "Restart needed", "Updates are installed. Restart to finish.",
                      restart=True)
    return Status(GOOD, "Up to date", "Upkeep found nothing left to install.")


# ----- restarts -----
RESTART_STARTING = Status(BUSY, "Starting the restart")
RESTARTING = Status(BUSY, "Restarting", "Waiting for it to come back.")
SERVICES_STARTING = Status(BUSY, "Back online", "Its services are still starting.")
PACKAGES_BUSY = Status(ATTENTION, "Not restarted", "It's installing packages. Try again later.")
RESTART_REFUSED = Status(BAD, "Couldn't restart", "The log says why.", show_log=True)
DID_NOT_RESTART = Status(BAD, "Didn't restart", "It's still running from before.")
NOT_BACK = Status(BAD, "Not back yet", "It may need a look in person.", retry=True)
BACK = Status(GOOD, "Back online", "It restarted, and no services failed.")
BACK_STARTING = Status(ATTENTION, "Back online", "Some services are still starting.")
BACK_WANTS_RESTART = Status(ATTENTION, "Back online", "It still asks for a restart.",
                            restart=True)
BACK_FAILED_SERVICES = Status(ATTENTION, "Back online, with problems",
                              "Some services failed to start. The log lists them.",
                              show_log=True)
