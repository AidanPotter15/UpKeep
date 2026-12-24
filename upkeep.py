#!/usr/bin/python3
"""Upkeep: update and reboot your Linux machines over SSH.

This file opens the app and installs new versions of it. The app itself is in upkeep_app/.

It has to work on its own, using only Python's standard library: versions before 1.6.0
update themselves by replacing just this file, which then fetches the rest.
They also read __version__ and __changes__ from it, so keep both here as plain strings.

Copyright (c) 2026 PotterPlaysGames. MIT License.
"""
import ast
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
from typing import NamedTuple

__version__ = "1.9.0"
__changes__ = """See what's waiting:
- Shows how many updates each system has before you install them
- Shows when each system was last updated
- Tells you with a notification when everything has finished

Safer updates:
- Checks for enough disk space before installing anything
- New versions of Upkeep must be signed by its author, or they're refused"""

RELEASE_URL = "https://github.com/AidanPotter15/UpKeep/archive/refs/heads/main.tar.gz"
# Only releases signed with one of these keys are installed. release.sh makes the signature.
# To change keys, first publish a release that lists both the old and the new one.
RELEASE_KEYS = (
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJhBW9jeSQ7GDxQesGvuAgO5cRXBKIkIKB3bytKOduiE upkeep",
)
SIGNATURE = "release.sig"
MAX_DOWNLOAD = 10_000_000  # bytes; a release is far smaller than this
# The only files a release may install. Neither part of a path can start with a dot.
APP_FILE = re.compile(r"upkeep\.(py|svg)|upkeep_app/(\w[\w-]*/)*\w[\w.-]*")
REQUIRED = {"upkeep.py", "upkeep.svg", "upkeep_app/__init__.py", "upkeep_app/main.py"}


class Release(NamedTuple):
    version: str
    changes: str
    files: dict  # path -> contents


def version_tuple(text):
    return tuple(int(part) for part in text.split("."))


# ----- downloading a release -----
def fetch_release():
    """Download the newest version from GitHub and check that it's complete."""
    with urllib.request.urlopen(RELEASE_URL, timeout=15) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("download is too large")
    return read_release(data)


def read_release(data):
    """Check a release's signature and read it. Nothing in it is run."""
    files, signature = unpack(data)
    missing = REQUIRED - files.keys()
    if missing:
        raise ValueError(f"the download is missing {', '.join(sorted(missing))}")
    check_signature(files, signature)
    for path, contents in files.items():
        if path.endswith(".py"):
            compile(contents, path, "exec")  # refuse a broken download
    source = files["upkeep.py"].decode()
    version = read_constant(source, "__version__")
    changes = read_constant(source, "__changes__")
    version_tuple(version)  # fail here, not in the window, if it's malformed
    if not isinstance(changes, str):
        raise ValueError("bad release notes")
    return Release(version, changes, files)


def unpack(data):
    """Returns the app's files (path -> contents) and the signature from a .tar.gz."""
    files, signature = {}, b""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for entry in archive:
            path = entry.name.partition("/")[2]  # GitHub puts everything in one folder
            if entry.size > MAX_DOWNLOAD:
                raise ValueError("a file in the download is too large")
            if entry.isfile() and APP_FILE.fullmatch(path):
                files[path] = archive.extractfile(entry).read()
            elif entry.isfile() and path == SIGNATURE:
                signature = archive.extractfile(entry).read()
    return files, signature


def signed_text(files):
    """What the signature covers: every file's name and contents. Adding, removing or
    changing any of them breaks it."""
    lines = [f"{hashlib.sha256(files[path]).hexdigest()}  {path}\n" for path in sorted(files)]
    return "".join(lines).encode()


def check_signature(files, signature):
    """Refuse files that weren't signed by Upkeep's author."""
    with tempfile.TemporaryDirectory() as folder:
        keys, signature_file = Path(folder, "keys"), Path(folder, "signature")
        keys.write_text("".join(f'upkeep namespaces="upkeep" {key}\n' for key in RELEASE_KEYS))
        signature_file.write_bytes(signature)
        result = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", keys, "-I", "upkeep", "-n", "upkeep",
             "-s", signature_file],
            input=signed_text(files), capture_output=True, timeout=30)
    if result.returncode != 0:
        raise ValueError("this version isn't signed by Upkeep's author, so it was refused")


def read_constant(source, name):
    """Read a top-level string from downloaded code without running it."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name:
            return ast.literal_eval(node.value)
    raise ValueError(f"{name} not found")


# ----- installing a release -----
def install_release(files, folder):
    """Swap in the new files. The old ones are kept, with .bak added to their names."""
    if (folder / ".git").exists():
        raise OSError("This copy is a Git clone, so update it with: git pull")
    app, old_app = folder / "upkeep_app", folder / "upkeep_app.bak"
    # Write everything first, so a full disk can't leave half an app behind.
    with tempfile.TemporaryDirectory(prefix=".new-", dir=folder) as temporary:
        new = Path(temporary)
        for path, contents in files.items():
            (new / path).parent.mkdir(parents=True, exist_ok=True)
            (new / path).write_bytes(contents)
        (new / "upkeep.py").chmod(0o755)
        if app.exists():
            shutil.rmtree(old_app, ignore_errors=True)
            shutil.copy2(folder / "upkeep.py", folder / "upkeep.py.bak")
            app.rename(old_app)
        try:
            (new / "upkeep_app").rename(app)
        except OSError:
            if old_app.exists():
                old_app.rename(app)
            raise
        (new / "upkeep.svg").replace(folder / "upkeep.svg")
        (new / "upkeep.py").replace(folder / "upkeep.py")


def restart(folder):
    os.execv(sys.executable, [sys.executable, str(folder / "upkeep.py")])


# ----- finishing an update from a version before 1.6.0 -----
def fetch_missing_app(folder):
    """Only this file is here, so get the rest. If that fails, go back to the old version."""
    try:
        release = fetch_release()
        if version_tuple(release.version) < version_tuple(__version__):
            raise ValueError("the download is older than this version")
        install_release(release.files, folder)
    except Exception as exc:  # offline, bad file, full disk
        old = folder / "upkeep.py.bak"
        if not old.exists():
            show_error(f"Upkeep is missing some of its files and could not download them:\n{exc}")
            sys.exit(1)
        show_error(f"The update could not be finished, so the previous version will open:\n{exc}")
        old.replace(folder / "upkeep.py")
    restart(folder)


def show_error(text):
    from PyQt6.QtWidgets import QApplication, QMessageBox
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Upkeep")
    QMessageBox.warning(None, "Upkeep", text)


def main():
    folder = Path(__file__).resolve().parent
    if not (folder / "upkeep_app").is_dir():
        fetch_missing_app(folder)
    from upkeep_app.main import main as open_app
    return open_app()


if __name__ == "__main__":
    sys.exit(main())
