"""Everything saved on this computer: systems, unfinished jobs, settings and logs.

The files can be damaged or edited by hand, so loading never trusts what it finds.
"""
import json
import math
import re
from dataclasses import asdict, dataclass

from . import config
from .patterns import JOB_ID, TARGET, UUID

LOCAL = "local"  # the target that means "this computer"


@dataclass(frozen=True)
class Host:
    """One system in the list."""
    name: str
    target: str  # user@hostname, a name from ~/.ssh/config, or LOCAL

    @property
    def is_local(self):
        return self.target == LOCAL


DEFAULT_HOSTS = [Host("This machine", LOCAL)]


def valid_target(target):
    return target == LOCAL or bool(TARGET.fullmatch(target))


# ----- JSON files -----
def _load(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def load_hosts():
    """Read the saved systems, dropping anything that isn't a well-formed entry."""
    saved = _load(config.HOSTS_FILE, None)
    if not isinstance(saved, list):
        return list(DEFAULT_HOSTS)
    hosts, names = [], set()
    for entry in saved:
        try:
            host = Host(str(entry["name"]), str(entry["target"]))
        except (KeyError, TypeError):
            continue
        if host.name and host.name not in names and valid_target(host.target):
            names.add(host.name)
            hosts.append(host)
    return hosts


def save_hosts(hosts):
    _save(config.HOSTS_FILE, [asdict(host) for host in hosts])


def load_jobs():
    """Read unfinished jobs: system name -> job id, or "reboot:<old boot id>"."""
    saved = _load(config.JOBS_FILE, {})
    if not isinstance(saved, dict):
        return {}
    return {name: job for name, job in saved.items() if isinstance(job, str)
            and (JOB_ID.fullmatch(job) or UUID.fullmatch(job.removeprefix("reboot:")))}


def save_jobs(jobs):
    _save(config.JOBS_FILE, jobs)


def load_updated():
    """Read when each system was last updated: system name -> seconds since 1970."""
    saved = _load(config.UPDATED_FILE, {})
    if not isinstance(saved, dict):
        return {}
    return {name: when for name, when in saved.items()
            if type(when) in (int, float) and math.isfinite(when) and when > 0}


def save_updated(updated):
    _save(config.UPDATED_FILE, updated)


def load_settings():
    saved = _load(config.SETTINGS_FILE, {})
    if not isinstance(saved, dict):
        saved = {}
    return {"save_logs": saved.get("save_logs", True) is not False}


def save_settings(settings):
    _save(config.SETTINGS_FILE, settings)


# ----- logs -----
def write_log(name, text):
    """Add to a system's log file, starting a new file when it gets big."""
    stem = re.sub(r"[^\w.-]", "_", name)[:100]
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = config.LOG_DIR / f"{stem}.log"
    if path.exists() and path.stat().st_size > config.MAX_LOG_FILE:
        path.replace(config.LOG_DIR / f"{stem}.old.log")
    with open(path, "a", encoding="utf-8", errors="replace") as file:
        file.write(text)


def saved_logs():
    return list(config.LOG_DIR.glob("*.log"))
