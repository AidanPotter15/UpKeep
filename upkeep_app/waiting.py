"""Counts the updates waiting on a machine, without installing them."""
import re
from dataclasses import dataclass

from . import connection, scripts

# What check.sh counts -> its name for one, and for more.
KINDS = {"apt": ("package", "packages"), "snap": ("snap", "snaps"),
         "flatpak": ("Flatpak", "Flatpaks")}
OLD = 2 * 24 * 60 * 60  # package lists older than this, in seconds, may miss updates
LINE = re.compile(r"(\w+)\t(\d{1,9}|\?)")


@dataclass(frozen=True)
class Waiting:
    counts: dict           # kind -> number of updates
    unchecked: tuple = ()  # kinds that couldn't be counted
    age: int | None = None  # seconds since the package lists were refreshed, if known

    @property
    def total(self):
        return sum(self.counts.values())

    @property
    def is_old(self):
        return self.age is None or self.age > OLD


def check(host, on_url=None):
    """Ask a machine. Raises ValueError if it doesn't give a usable answer."""
    code, out, err = connection.run_script(host, scripts.check(), on_url)
    state, lines = connection.split_state(out)
    if code != 0 or state != "WAITING":
        raise ValueError(err.strip() or "no answer")
    return parse(lines.decode(errors="replace"))


def parse(text):
    """Read what check.sh printed, skipping anything unexpected."""
    found = dict(match.groups() for match in map(LINE.fullmatch, text.split("\n")) if match)
    age = found.get("age", "?")
    if "apt" not in found:  # it was cut short, so the rest can't be trusted either
        raise ValueError("incomplete answer")
    return Waiting({kind: int(found[kind]) for kind in KINDS if found.get(kind, "?") != "?"},
                   tuple(kind for kind in KINDS if found.get(kind) == "?"),
                   None if age == "?" else int(age))
