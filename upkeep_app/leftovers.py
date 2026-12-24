"""Updates a machine still has after an update, because Upkeep couldn't install them."""
from dataclasses import dataclass

from .patterns import CONTROL

# Kind -> (what it is, why it's left, the command that helps). worker.sh writes the kinds.
# Commands always come from here, never from the machine.
KINDS = {
    "held": ("Packages to review", "Installing these may remove others",
             "sudo apt full-upgrade"),
    "blocked": ("Packages on hold or blocked", "On hold, or blocked by another package",
                "apt-mark showhold"),
    "snap": ("Snaps", "On hold, or the app is open", "sudo snap refresh"),
    "flatpak": ("Flatpaks", "Still waiting after the update", "sudo flatpak update --system"),
    "user-flatpak": ("Flatpaks for one user", "Still waiting. Run this as {user}",
                     "flatpak update --user"),
    "firmware": ("Firmware", "Upkeep never installs firmware", "fwupdmgr update"),
    "staged": ("Arriving later", "Being rolled out in stages. Nothing for you to do", ""),
}
MAX_NAMES = 5000


@dataclass(frozen=True)
class Leftover:
    """Updates left for the same reason."""
    kind: str
    user: str
    names: tuple

    @property
    def title(self):
        title = KINDS[self.kind][0]
        return title if self.kind == "firmware" else f"{title} ({len(self.names)})"

    @property
    def reason(self):
        return KINDS[self.kind][1].replace("{user}", self.user)

    @property
    def command(self):
        return KINDS[self.kind][2]

    @property
    def needs_user(self):
        return self.kind != "staged"


def parse(text):
    """Read what leftovers.sh printed, skipping anything unexpected."""
    groups = {}
    for line in text.split("\n")[:MAX_NAMES]:
        kind, _, rest = line.partition("\t")
        user, _, rest = rest.partition("\t")
        name = CONTROL.sub("", rest.partition("\t")[0]).strip()[:200]
        if kind in KINDS and name:
            groups.setdefault((kind, CONTROL.sub("", user)[:64]), []).append(name)
    found = [Leftover(kind, user, tuple(names)) for (kind, user), names in groups.items()]
    return sorted(found, key=lambda leftover: not leftover.needs_user)  # those come first


def count_text(leftovers):
    """How many updates need the user, in words."""
    waiting = [x for x in leftovers if x.needs_user]
    count = sum(len(x.names) for x in waiting)
    if not count or any(x.kind == "firmware" for x in waiting):  # its number isn't known
        return "Some updates need you"
    return "1 update needs you" if count == 1 else f"{count} updates need you"
