"""Prepares the shell scripts in shell/ to run on a target machine.

Each function returns a complete script: the values it needs, then the file. Values are
always quoted, so nothing in them can run as a command.
"""
import base64
import shlex
from pathlib import Path

from . import config
from .patterns import JOB_ID

# Read once, so updating the app's files can't change a script while the app is open.
_FILES = {path.name: path.read_text() for path in (Path(__file__).parent / "shell").glob("*.sh")}


def _script(filename, **values):
    lines = [f"{name}={shlex.quote(str(value))}\n" for name, value in values.items()]
    return "".join(lines) + _FILES[filename]


def _checked(job_id):
    if not JOB_ID.fullmatch(job_id):
        raise ValueError(f"unexpected job id {job_id[:40]!r}")
    return job_id


def worker():
    """Does the update. Runs as root, inside its own systemd unit."""
    return _script("worker.sh", JOB_DIR=config.JOB_DIR, KERNEL_MARK=config.KERNEL_MARK)


def launch(job_id):
    """Starts the worker, or reports the one already running. Runs as root."""
    return _script("launch.sh", JOB_DIR=config.JOB_DIR, JOB_ID=_checked(job_id),
                   REBOOT_MARK=config.REBOOT_MARK, UNIT=config.UNIT,
                   WORKER=base64.b64encode(worker().encode()).decode())


def status(job_id, offset):
    """Prints the job's state, then any log after `offset` bytes."""
    return _script("status.sh", JOB_DIR=config.JOB_DIR, JOB_ID=_checked(job_id),
                   LOG_CHUNK=config.LOG_CHUNK, OFFSET=int(offset), UNIT=config.UNIT)


def leftovers(job_id):
    """Prints what a finished job couldn't install."""
    return _script("leftovers.sh", JOB_DIR=config.JOB_DIR, JOB_ID=_checked(job_id))


def clear_log(job_id):
    """Empties a finished job's log and list of what's left."""
    return _script("clear_log.sh", JOB_DIR=config.JOB_DIR, JOB_ID=_checked(job_id))


def reboot():
    """Schedules a reboot, unless packages are being installed. Runs as root."""
    return _script("reboot.sh", JOB_DIR=config.JOB_DIR, REBOOT_MARK=config.REBOOT_MARK,
                   UNIT=config.UNIT)


def check():
    """Counts the updates waiting, without installing any."""
    return _script("check.sh")


def health():
    """Prints the boot ID, system state and any failed services."""
    return _script("health.sh", BOOT_ID_FILE=config.BOOT_ID_FILE)
