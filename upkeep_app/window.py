"""The main window: connects the sidebar and details pane to the jobs."""
import threading
import time
from dataclasses import dataclass, field

from PyQt6.QtCore import QEvent, Qt, QTimer, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QMessageBox, QWidget

from . import connection, notify, statuses, storage, theme, waiting
from .app_update import AppUpdater
from .config import APP
from .details import Details
from .dialogs import AboutDialog, HostDialog, PasswordDialog
from .jobs import RebootJob, Signals, UpdateJob
from .patterns import CONTROL
from .sidebar import Sidebar


@dataclass
class Batch:
    """Systems about to be updated, while their connections are tested."""
    hosts: list
    waiting: set                             # names still being tested
    failed: set = field(default_factory=set)  # names that didn't connect


class Window(QWidget):
    def __init__(self, lock=None):
        super().__init__()
        self.lock = lock                # held while the app is open
        self.hosts = storage.load_hosts()
        self.pending = storage.load_jobs()  # name -> job id not yet confirmed
        self.updated = storage.load_updated()  # name -> when it was last updated
        self.settings = storage.load_settings()
        self.running = {}               # name -> its Job thread
        self.logs = {}                  # name -> log text
        self.statuses = {}              # name -> Status
        self.leftovers = {}             # name -> list of Leftover from its last update
        self.testing = set()            # names whose connection is being tested
        self.counting = {}              # name -> number of its latest check for updates
        self.checks = 0                 # checks started so far
        self.just_finished = []         # names to put in the next notification
        self.batch = None               # the Batch waiting to start, if any
        self.links_opened = set()       # sign-in links already offered
        self.save_failed = self.log_failed = False  # warn about each only once

        self.signals = Signals()
        self.signals.status.connect(self.set_status)
        self.signals.log.connect(self.add_log)
        self.signals.left.connect(self.set_leftovers)
        self.signals.updated.connect(self.set_updated)
        self.signals.auth.connect(self.offer_sign_in)
        self.signals.started.connect(self.remember_job)
        self.signals.finished.connect(self.job_finished)
        self.signals.checked.connect(self.connection_tested)
        self.signals.counted.connect(self.updates_counted)

        self.build()
        self.updater = AppUpdater(self)
        self.updater.available.connect(self.sidebar.new_version.show)
        self.sidebar.new_version.clicked.connect(lambda: self.updater.check(manual=True))

        self.show_hosts()
        self.resume_jobs()
        self.test_all()
        self.clock = QTimer(self, interval=10 * 60 * 1000)  # keep "3 hours ago" right
        self.clock.timeout.connect(self.show_times)
        self.clock.start()

    def build(self):
        self.setWindowTitle(APP)
        self.resize(900, 580)
        self.sidebar = Sidebar(self.update_all, self.add_host)
        self.sidebar.selected.connect(self.show_selected)
        self.sidebar.menu.addAction("Check all systems", self.check_again)
        save_logs = self.sidebar.menu.addAction("Save logs")
        save_logs.setCheckable(True)
        save_logs.setChecked(self.settings["save_logs"])
        save_logs.toggled.connect(self.set_save_logs)
        self.sidebar.menu.addSeparator()
        self.sidebar.menu.addAction("About Upkeep", self.show_about)

        self.details = Details(self.update_selected, self.reboot_selected, self.add_host)
        self.details.menu.addAction("Check again", self.check_selected)
        self.details.menu.addAction("Edit", self.edit_host)
        self.details.menu.addAction("Remove", self.remove_host)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.sidebar)
        layout.addWidget(self.details, 1)
        self.sidebar.list.setFocus()
        self.apply_theme()

    def apply_theme(self):
        self.setStyleSheet(theme.stylesheet())

    def changeEvent(self, event):
        """Follow the desktop when it switches between light and dark."""
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and self.isVisible():
            self.apply_theme()
            self.show_hosts()

    # ----- messages -----
    def inform(self, text):
        QMessageBox.information(self, APP, text)

    def warn(self, text):
        QMessageBox.warning(self, APP, text)

    def confirm(self, question):
        answer = QMessageBox.question(self, APP, question)
        return answer == QMessageBox.StandardButton.Yes

    def show_about(self):
        AboutDialog(self, lambda: self.updater.check(manual=True)).exec()

    # ----- saving -----
    def save(self, save_function, data):
        try:
            save_function(data)
        except OSError as exc:  # full disk, wrong permissions
            if not self.save_failed:
                self.save_failed = True
                self.warn(f"Could not save settings:\n{exc}")

    def set_save_logs(self, on):
        self.settings["save_logs"] = on
        self.save(storage.save_settings, self.settings)
        files = [] if on else storage.saved_logs()
        if files and self.confirm("Also delete the logs already saved on this computer?"):
            for file in files:
                try:
                    file.unlink(missing_ok=True)
                except OSError as exc:
                    self.warn(f"Could not delete {file}:\n{exc}")

    # ----- showing systems -----
    def selected(self):
        row = self.sidebar.current_row()
        return self.hosts[row] if 0 <= row < len(self.hosts) else None

    def is_selected(self, name):
        host = self.selected()
        return host is not None and host.name == name

    def status_of(self, name):
        return self.statuses.get(name, statuses.CHECKING)

    def show_hosts(self, select=None):
        """Rebuild the sidebar, with row number `select` or the current one picked."""
        if select is None:
            select = max(self.sidebar.current_row(), 0)
        self.sidebar.fill(self.hosts, {h.name: self.status_of(h.name) for h in self.hosts}, select)
        self.show_times()

    def show_selected(self):
        host = self.selected()
        name = host.name if host else ""
        self.details.show_host(host, self.status_of(name), self.leftovers.get(name, []),
                               self.logs.get(name, ""))
        self.details.show_updated(self.updated_text(name))
        self.show_busy()

    def updated_text(self, name):
        """When a system was last updated, or "" if that isn't known."""
        when = self.updated.get(name)
        return f"Updated {statuses.ago(time.time() - when)}" if when else ""

    def show_times(self):
        for host in self.hosts:
            self.sidebar.show_updated(host.name, self.updated_text(host.name))
            if self.is_selected(host.name):
                self.details.show_updated(self.updated_text(host.name))

    def show_busy(self):
        """Turn off buttons that can't be used right now."""
        host = self.selected()
        self.details.set_busy(self.batch is not None or bool(host and host.name in self.running))
        self.sidebar.update_all.setEnabled(
            self.batch is None and any(h.name not in self.running for h in self.hosts))

    def set_status(self, name, status):
        self.statuses[name] = status
        self.sidebar.show_status(name, status)
        if self.is_selected(name):
            self.details.show_status(status)

    def set_leftovers(self, name, leftovers):
        self.leftovers[name] = leftovers
        if self.is_selected(name):
            self.details.show_leftovers(leftovers)

    def set_updated(self, name, when):
        self.updated[name] = when
        self.save(storage.save_updated, self.updated)
        self.show_times()

    def add_log(self, name, text):
        text = CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
        self.logs[name] = self.logs.get(name, "") + text
        if self.settings["save_logs"] and not self.log_failed:
            try:
                storage.write_log(name, text)
            except OSError as exc:
                self.log_failed = True
                self.add_log(name, f"[app] Could not save logs on this computer: {exc}\n")
        if self.is_selected(name):
            self.details.log.add_text(text)

    def forget_last_job(self, name):
        """Clear what the last job left on screen, before a new one starts."""
        self.logs[name] = ""
        self.leftovers.pop(name, None)
        if self.is_selected(name):
            self.show_selected()

    def offer_sign_in(self, name, url):
        self.set_status(name, statuses.SIGN_IN)
        if url in self.links_opened:
            return
        self.links_opened.add(url)
        self.add_log(name, f"[app] Sign in to continue: {url}\n")
        box = QMessageBox(QMessageBox.Icon.Question, APP,
                          f"{name} is asking you to sign in to Tailscale.\n\n{url}\n\n"
                          "Open it in your browser? Only approve a sign-in you expect, "
                          "never a request to add a new device.",
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        box.setTextFormat(Qt.TextFormat.PlainText)  # the name and link aren't trusted
        if box.exec() == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl(url))

    # ----- checking systems -----
    def test_all(self):
        for host in self.hosts:
            self.test_connection(host)

    def check_again(self):
        self.resume_jobs()
        self.test_all()

    def check_selected(self):
        host = self.selected()
        if host:
            self.resume_jobs()
            self.test_connection(host)

    def test_connection(self, host):
        """Try to log in, then count the updates waiting, in the background.

        Ends in connection_tested and updates_counted.
        """
        name = host.name
        if name in self.running or name in self.pending or name in self.testing:
            return
        self.checks += 1
        number = self.counting[name] = self.checks
        if host.is_local:
            self.show_connected(name)
        else:
            self.testing.add(name)
            if self.status_of(name).from_check:
                self.set_status(name, statuses.CHECKING)

        def work():
            if not host.is_local and not log_in():
                return
            try:
                found = waiting.check(host, lambda url: self.signals.auth.emit(name, url))
            except Exception as exc:
                found = str(exc)
            self.signals.counted.emit(name, number, found)

        def log_in():
            try:
                code, _, err = connection.run_script(
                    host, "true", on_url=lambda url: self.signals.auth.emit(name, url))
            except Exception as exc:  # e.g. ssh is not installed
                code, err = 1, str(exc)
            self.signals.checked.emit(name, host.target, code == 0, err.strip())
            return code == 0

        threading.Thread(target=work, daemon=True).start()

    def connection_tested(self, name, target, connected, error):
        self.testing.discard(name)
        host = next((h for h in self.hosts if h.name == name), None)
        if host and host.target != target:  # edited while being tested
            self.test_connection(host)
            return
        if host and name not in self.running:
            if not connected:
                self.counting.pop(name, None)
                self.show_connection_error(host, error)
            else:
                self.show_connected(name)
        if self.batch and name in self.batch.waiting:
            self.batch.waiting.discard(name)
            if not connected:
                self.batch.failed.add(name)
            if not self.batch.waiting:
                self.start_batch()

    def updates_counted(self, name, number, found):
        """`found` is a Waiting, or the reason there isn't one."""
        if self.counting.get(name) != number:  # a job or a newer check has started since
            return
        del self.counting[name]
        counted = isinstance(found, waiting.Waiting)
        if not counted:
            self.add_log(name, f"[app] Couldn't look for updates: {found}\n")
        status = self.status_of(name)
        # Newer updates may replace a good result. Anything else a job said is worth keeping.
        if status.from_check:
            self.set_status(name, statuses.waiting(found) if counted else statuses.NOT_COUNTED)
        elif status.kind == statuses.GOOD and counted and found.total:
            self.set_status(name, statuses.waiting(found))

    def show_connected(self, name):
        """Only replaces a connection problem. The result of a job is worth keeping."""
        status = self.status_of(name)
        if status.from_check or status.retry:
            self.set_status(name, statuses.CONNECTED)

    def show_connection_error(self, host, error):
        self.set_status(host.name, statuses.NOT_CONNECTED)
        self.add_log(host.name, f"[app] Cannot connect: {error or 'timed out'}\n")
        if "Host key verification failed" in error:
            self.add_log(host.name,
                         f"[app] Run 'ssh {host.target}' in a terminal, check the key "
                         "and accept it, then press Try again.\n")

    # ----- jobs -----
    def start_job(self, kind, host, **options):
        job = kind(host, self.signals, self.settings, **options)
        self.running[host.name] = job
        self.counting.pop(host.name, None)  # its answer would be out of date
        self.show_busy()
        job.start()
        return job

    def remember_job(self, name, job_id):
        self.pending[name] = job_id
        self.save(storage.save_jobs, self.pending)

    def job_finished(self, name, over):
        self.running.pop(name, None)
        self.show_busy()
        # A failed launch or a confirmed result is done with; UNKNOWN is kept.
        if over and self.pending.pop(name, None):
            self.save(storage.save_jobs, self.pending)
        self.just_finished.append(name)
        if not self.running:
            self.notify_finished()

    def notify_finished(self):
        """Tell the user everything is done, unless they're looking at the window."""
        names, self.just_finished = self.just_finished, []
        if not self.isActiveWindow():
            notify.show("Upkeep has finished", "\n".join(
                f"{name}: {self.status_of(name).title}" for name in names))

    def resume_jobs(self):
        """Go back to watching jobs whose result was never confirmed."""
        for host in self.hosts:
            job_id = self.pending.get(host.name)
            if not job_id or host.name in self.running:
                continue
            self.forget_last_job(host.name)
            if job_id.startswith("reboot:"):
                self.start_job(RebootJob, host, job_id=job_id.removeprefix("reboot:"))
            else:
                self.start_job(UpdateJob, host, job_id=job_id)

    def is_busy(self, host):
        return host.name in self.running or host.name in self.pending

    def warn_if_busy(self, host):
        if self.is_busy(host):
            self.inform("That system has an unfinished update or restart.")
        return self.is_busy(host)

    # ----- updating -----
    def update_all(self):
        self.begin_update(self.hosts)

    def update_selected(self):
        """Update the selected system, or try again to reach it."""
        host = self.selected()
        if host and self.status_of(host.name).retry:
            self.check_selected()
        elif host:
            self.begin_update([host])

    def begin_update(self, hosts):
        """Test the connections first. start_batch does the rest."""
        if self.batch:  # already testing connections for an update
            return
        self.resume_jobs()  # never start over an unconfirmed job
        hosts = [host for host in hosts if host.name not in self.running]
        if not hosts:
            return
        remote = [host for host in hosts if not host.is_local]
        self.batch = Batch(hosts, waiting={host.name for host in remote})
        self.show_busy()
        for host in remote:
            self.test_connection(host)
        if not remote:
            self.start_batch()

    def start_batch(self):
        """Ask for passwords and start the updates. This computer goes last."""
        batch, self.batch = self.batch, None
        self.show_busy()
        hosts = [host for host in batch.hosts if host in self.hosts
                 and host.name not in batch.failed and host.name not in self.running]
        if batch.failed:
            self.warn("Not connected, so these will be skipped:\n"
                      + "\n".join(sorted(batch.failed)))
        if not hosts:
            return
        passwords = PasswordDialog(self, hosts).ask()
        if passwords is None:
            return
        # Something may have started while the dialog was open.
        hosts = [host for host in hosts if host in self.hosts and not self.is_busy(host)]
        remote_jobs = []
        for host in sorted(hosts, key=lambda host: host.is_local):
            self.forget_last_job(host.name)
            job = self.start_job(UpdateJob, host, password=passwords[host.name],
                                 after=remote_jobs if host.is_local else ())
            if not host.is_local:
                remote_jobs.append(job)

    # ----- rebooting -----
    def reboot_selected(self):
        host = self.selected()
        if not host:
            return
        if host.is_local:
            self.inform("Restart this computer from its own menu.")
            return
        if self.warn_if_busy(host):
            return
        if not self.confirm(f"Restart {host.name}? Anyone on its servers will be disconnected."):
            return
        passwords = PasswordDialog(self, [host]).ask()
        if passwords is None or self.warn_if_busy(host):
            return
        self.forget_last_job(host.name)
        self.start_job(RebootJob, host, password=passwords[host.name])

    # ----- editing the list -----
    def is_valid(self, new, old=None):
        """Check what was typed for a system. `old` is the one being edited."""
        taken = {host.name for host in self.hosts if host != old}
        if new.name and new.name not in taken and storage.valid_target(new.target):
            return True
        self.warn("Use a unique name and a target like user@host.")
        return False

    def hosts_changed(self, *changed_names, select=None):
        """Save and show the list, dropping what was known about changed systems."""
        for name in changed_names:
            self.statuses.pop(name, None)
            self.logs.pop(name, None)
            self.leftovers.pop(name, None)
            self.counting.pop(name, None)
        self.save(storage.save_hosts, self.hosts)
        self.show_hosts(select)

    def add_host(self):
        dialog = HostDialog(self, self.is_valid)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            host = dialog.value()
            self.hosts.append(host)
            self.hosts_changed(host.name, select=len(self.hosts) - 1)
            self.test_connection(host)

    def edit_host(self):
        old = self.selected()
        if not old or self.warn_if_busy(old):
            return
        dialog = HostDialog(self, lambda new: self.is_valid(new, old), old)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new = dialog.value()
            self.hosts[self.hosts.index(old)] = new
            when = self.updated.pop(old.name, None)
            if when and new.target == old.target:  # only the name changed
                self.updated[new.name] = when
            self.save(storage.save_updated, self.updated)
            self.hosts_changed(old.name, new.name)
            self.test_connection(new)

    def remove_host(self):
        host = self.selected()
        if not host:
            return
        if host.name in self.running:
            self.warn_if_busy(host)
            return
        question = f"Remove {host.name}?"
        if host.name in self.pending:
            question += " Its last update was never confirmed."
        if self.confirm(question):
            if self.pending.pop(host.name, None):
                self.save(storage.save_jobs, self.pending)
            if self.updated.pop(host.name, None):
                self.save(storage.save_updated, self.updated)
            self.hosts.remove(host)
            self.hosts_changed(host.name)

    # ----- closing -----
    def closeEvent(self, event):
        if self.running and not self.confirm(
                "Updates and restarts already started will continue, and this app will reconnect "
                "next time. Any still waiting to start will be cancelled. Close?"):
            event.ignore()
        else:
            event.accept()
