"""Names, folders and limits used across the app."""
from pathlib import Path

APP = "Upkeep"
AUTHOR = "PotterPlaysGames"
REPO_URL = "https://github.com/AidanPotter15/UpKeep"

# ----- on this computer -----
CONFIG_DIR = Path.home() / ".config" / "upkeep"
LOG_DIR = Path.home() / ".local" / "state" / "upkeep"
HOSTS_FILE = CONFIG_DIR / "hosts.json"
JOBS_FILE = CONFIG_DIR / "jobs.json"
UPDATED_FILE = CONFIG_DIR / "updated.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
LOCK_FILE = CONFIG_DIR / "app.lock"
MAX_LOG_FILE = 5_000_000          # saved logs start a new file at this size

# ----- on each target machine -----
JOB_DIR = "/var/lib/upkeep"
UNIT = "upkeep"                   # the systemd unit an update runs as
REBOOT_MARK = "/run/upkeep-reboot"  # a reboot is under way; /run is emptied by it
KERNEL_MARK = "/run/upkeep-new-kernel"
BOOT_ID_FILE = "/proc/sys/kernel/random/boot_id"

# ----- limits, in seconds or bytes -----
POLL_EVERY = 2
GIVE_UP_AFTER = 30 * 60           # without contact before "UNKNOWN"
LAUNCH_GRACE = 90                 # a launch we lost sight of may still be starting
REBOOT_TIMEOUT = 20 * 60          # servers can take a long time to boot
NO_REBOOT_AFTER = 5 * 60          # still on the old boot after this = failed
SERVICES_TIMEOUT = 10 * 60        # for services to finish starting after a reboot
LOG_CHUNK = 1_000_000             # most log to fetch in one go
MAX_OUTPUT = 4_000_000            # a machine sending more than this is misbehaving
