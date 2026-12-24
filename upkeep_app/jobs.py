"""Updates and reboots. Each machine gets one background thread that starts the job
there, then keeps reconnecting until it has a real result.

The job belongs to the target machine, not to the connection: a dropped connection or
closing the app never stops it. These threads must not touch the window. They only
send signals.
"""
import re
import threading
import time
import uuid

from PyQt6.QtCore import QObject, pyqtSignal

from . import config, connection, leftovers, scripts, statuses
from .patterns import CONTROL, JOB_ID, STEP, SUDO_REFUSED, UUID


class Signals(QObject):
    """Messages from the threads to the window. The first value is the system's name."""
    status = pyqtSignal(str, object)  # name, Status
    log = pyqtSignal(str, str)        # name, text for the log
    left = pyqtSignal(str, object)    # name, list of Leftover
    auth = pyqtSignal(str, str)       # name, Tailscale sign-in link
    updated = pyqtSignal(str, float)  # name, when it was updated
    started = pyqtSignal(str, str)    # name, job id to remember
    finished = pyqtSignal(str, bool)  # name, False if the result is still unknown
    checked = pyqtSignal(str, str, bool, str)  # name, target, connected, error
    counted = pyqtSignal(str, int, object)  # name, check number, Waiting or error text


class Job(threading.Thread):
    """What updates and reboots share: start it, watch it, always report an end."""

    def __init__(self, host, signals, settings, password=None, job_id=None, after=()):
        """Give a password to start a new job, or a job id to resume watching one."""
        super().__init__(daemon=True)
        self.host, self.signals, self.settings = host, signals, settings
        self.password, self.job_id = password, job_id
        self.after = list(after)  # jobs to wait for first

    def launch(self):
        """Start the job on the machine. Returns False if it didn't start."""
        raise NotImplementedError

    def watch(self):
        """Follow the job to its end. Returns False if the result is unknown."""
        raise NotImplementedError

    def run(self):
        over = True
        try:
            for other in self.after:
                self.status(statuses.WAITING)
                other.join()
            if self.job_id is None and not self.launch():
                return
            over = self.watch()
        except Exception as exc:  # never leave a row stuck
            over = False
            self.status(statuses.APP_ERROR)
            self.log(f"\n[app] {exc!r}")
        finally:
            self.password = None
            self.signals.finished.emit(self.host.name, over)

    # ----- helpers -----
    def status(self, status):
        self.signals.status.emit(self.host.name, status)

    def log(self, text):
        self.signals.log.emit(self.host.name, text + "\n")

    def remember(self, saved_id):
        """Have the window save this job, so closing the app can't lose track of it."""
        self.signals.started.emit(self.host.name, saved_id)

    def on_url(self, link):
        self.signals.auth.emit(self.host.name, link)

    def run_script(self, script, timeout=300):
        return connection.run_script(self.host, script, self.on_url, timeout)

    def run_as_root(self, script):
        """Returns (exit code, output, errors). The password is dropped once sent."""
        password, self.password = self.password, None
        code, out, err = connection.run_as_root(self.host, script, password, self.on_url)
        return code, out.decode(errors="replace"), err

    def unreachable(self, code, err):
        self.log(f"[app] Cannot connect (exit {code}):\n{err}")
        self.status(statuses.UNREACHABLE)
        return False

    def failed(self, status, code, text):
        """The script didn't do its work. `status` applies unless the password was wrong."""
        refused = code not in (0, 255) and SUDO_REFUSED.search(text)
        status = statuses.WRONG_PASSWORD if refused else status
        self.log(f"[app] {status.title} (exit {code}):\n{text}")
        self.status(status)
        return False


def started_at(job_id):
    """When an update started, going by its id. It may have ended long before we heard."""
    try:
        return min(time.mktime(time.strptime(job_id[:15], "%Y%m%d-%H%M%S")), time.time())
    except (ValueError, OverflowError):
        return time.time()


class UpdateJob(Job):
    """Update one machine."""

    grace_until = 0  # until then, a job that isn't there may still be starting

    def launch(self):
        job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.status(statuses.STARTING)
        if not self.host.is_local:  # fail fast if it's off; Tailscale sign-in happens here
            code, _, err = self.run_script("true")
            if code != 0:
                return self.unreachable(code, err)
        # Saved before launching, so a drop mid-launch can still be checked.
        self.remember(job_id)
        code, text, err = self.run_as_root(scripts.launch(job_id))
        reply = re.search(r"^@@(STARTED|ALREADY) (\S+)", text, re.M)
        if reply and reply.group(1) == "ALREADY":
            self.follow(reply.group(2))
            return True
        if not reply and code not in connection.LOST:
            return self.failed(statuses.NOT_STARTED, code, text + err)
        if not reply:  # connection lost: ask the machine what happened
            self.grace_until = time.monotonic() + config.LAUNCH_GRACE
            self.log(f"[app] Connection lost while starting: {err}")
        self.job_id = job_id
        return True

    def follow(self, job_id):
        """Switch to an update someone else started."""
        if not JOB_ID.fullmatch(job_id):
            raise ValueError(f"unexpected job id {job_id[:40]!r}")
        self.job_id = job_id
        self.remember(job_id)
        self.log("[app] An update is already running; following it.")

    def watch(self):
        offset, last_contact, delay = 0, time.monotonic(), config.POLL_EVERY
        updating, recent = statuses.updating(), ""
        while True:
            code, out, err = self.run_script(scripts.status(self.job_id, offset))
            state, new_log = connection.split_state(out)

            if code != 0 or state is None:  # no contact: try again, less and less often
                if time.monotonic() - last_contact > config.GIVE_UP_AFTER:
                    self.status(statuses.LOST)
                    return False
                self.status(statuses.RECONNECTING)
                self.log(f"[app] {err.strip() or 'no response'}")
                time.sleep(delay)
                delay = min(delay * 2, 30)
                continue
            last_contact, delay = time.monotonic(), config.POLL_EVERY

            if state.startswith("OTHER "):
                self.follow(state.removeprefix("OTHER ").strip())
                offset = 0
                updating, recent = statuses.updating(), ""
                continue
            if new_log:
                offset += len(new_log)
                text = new_log.decode(errors="replace")
                self.signals.log.emit(self.host.name, text)
                # Keep the end of the last part, in case it stopped mid-heading.
                headings = STEP.findall(recent + text)
                recent = (recent + text)[-200:]
                if headings:
                    step, steps, name = headings[-1]
                    updating = statuses.updating(int(step), int(steps), CONTROL.sub("", name))
            if len(new_log) >= config.LOG_CHUNK:  # there's more; catch up before going on
                continue

            if state.startswith("RC "):
                self.report(state.split()[1:])
                if not self.settings["save_logs"]:
                    self.clear_log()
                return True
            if state == "RUNNING":
                self.status(updating)
            elif state == "DEAD" and time.monotonic() < self.grace_until:
                self.status(statuses.STILL_STARTING)
            else:
                self.status(statuses.NEVER_FINISHED)
                self.log("[app] No result and nothing running. It never started, or the "
                         "machine rebooted or killed it. Press Update to retry.")
                return True
            time.sleep(config.POLL_EVERY)

    def report(self, words):
        """Show the result, and what's left if anything is."""
        left = []
        code, out, _ = self.run_script(scripts.leftovers(self.job_id), timeout=60)
        found, listed = connection.split_state(out)
        if code == 0 and found == "LEFT":  # otherwise the log still lists them
            left = leftovers.parse(listed.decode(errors="replace"))
        self.signals.left.emit(self.host.name, left)
        if statuses.was_updated(words):
            self.signals.updated.emit(self.host.name, started_at(self.job_id))
        self.status(statuses.result(words, left))

    def clear_log(self):
        """Empty the log on the machine, for users who don't want logs kept."""
        code, _, _ = self.run_script(scripts.clear_log(self.job_id), timeout=60)
        if code != 0:
            self.log("[app] Couldn't clear the log on this machine. "
                     "A later update removes it after 30 days.")


class RebootJob(Job):
    """Reboot a remote machine, then wait for it to return.

    The job id is the boot ID from before. Only a different one proves it rebooted.
    """

    def launch(self):
        self.status(statuses.RESTART_STARTING)
        code, out, err = self.run_script(f"cat {config.BOOT_ID_FILE}")
        old_boot = UUID.search(out.decode(errors="replace"))
        if code != 0 or not old_boot:
            return self.unreachable(code, err)
        self.job_id = old_boot.group(0)
        self.remember("reboot:" + self.job_id)
        code, text, err = self.run_as_root(scripts.reboot())
        if "@@BUSY" in text:
            self.status(statuses.PACKAGES_BUSY)
            return False
        if "@@REBOOTING" not in text and code not in connection.LOST:
            return self.failed(statuses.RESTART_REFUSED, code, text + err)
        self.log("[app] Reboot requested. Waiting for it to come back.")
        return True

    def watch(self):
        began, back_since = time.monotonic(), None
        self.status(statuses.RESTARTING)
        while True:
            code, out, _ = self.run_script(scripts.health(), timeout=60)
            first, rest = connection.split_state(out)
            boot = UUID.search(first or "")
            waited = time.monotonic() - began

            if code != 0 or not boot:  # it's down
                back_since = None
                if waited > config.REBOOT_TIMEOUT:
                    self.status(statuses.NOT_BACK)
                    return False
                self.status(statuses.RESTARTING)
            elif boot.group(0) == self.job_id:  # still on the old boot
                if waited > config.NO_REBOOT_AFTER:
                    self.status(statuses.DID_NOT_RESTART)
                    return True
            else:
                back_since = back_since or time.monotonic()
                lines = rest.decode(errors="replace").splitlines()
                system_state = lines[0].split()[-1] if lines else "unknown"
                starting = system_state in ("initializing", "starting")
                if not starting or time.monotonic() - back_since > config.SERVICES_TIMEOUT:
                    self.report(system_state, starting, lines[1:])
                    return True
                self.status(statuses.SERVICES_STARTING)
            time.sleep(config.POLL_EVERY * 2)

    def report(self, system_state, starting, lines):
        failed_services = [x for x in lines if x.strip() and x != "@@STILL"]
        if failed_services:
            status = statuses.BACK_FAILED_SERVICES
            self.log("[app] Failed services:\n" + "\n".join(failed_services))
        elif starting:
            status = statuses.BACK_STARTING
        elif "@@STILL" in lines:
            status = statuses.BACK_WANTS_RESTART
        else:
            status = statuses.BACK
        self.log(f"[app] {status.title} (system state: {system_state})")
        self.status(status)
